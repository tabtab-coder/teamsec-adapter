import threading

import requests
import rust_core
from django.conf import settings
from django.db import connection
from django.utils import timezone
from requests_toolbelt import MultipartEncoder
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from adapter.charts import get_charts
from adapter.models import Installment, Loan, LoanType, SyncRun
from adapter.profiling import profile
from adapter.sync import GIVE_UP_AFTER, get_api_key, sync

from .models import TenantUser
from .tenants import check_tenant

PAGE_SIZE = 100
ISSUES_SHOWN = 200


class HealthView(APIView):
    """GET /api/health: public check that the database and Rust module work."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return Response({"status": "ok", "rust_core": rust_core.version()})


class MeView(APIView):
    """GET /api/me: who is logged in, and which bank they belong to."""

    def get(self, request):
        tenant_user = TenantUser.objects.filter(user=request.user).first()
        tenant_id = tenant_user.tenant_id if tenant_user else None
        return Response({"username": request.user.username, "tenant_id": tenant_id})


class DataView(APIView):
    """GET /api/data?tenant_id=BANK001&loan_type=RETAIL

    Returns the bank's loans from the warehouse, 100 at a time. For the next page,
    send `after` = the `next` value of this page. `next` is null on the last page.
    With file_kind=payment_plan it returns the installments instead.
    """

    def get(self, request):
        tenant_id = request.query_params.get("tenant_id")
        loan_type = request.query_params.get("loan_type")
        file_kind = request.query_params.get("file_kind", "credit")
        after = request.query_params.get("after", "0")

        check_tenant(request, tenant_id)
        if loan_type not in LoanType.values:
            return Response({"detail": "loan_type must be RETAIL or COMMERCIAL"}, status=400)
        if file_kind not in ("credit", "payment_plan"):
            return Response({"detail": "file_kind must be credit or payment_plan"}, status=400)
        if not after.isdecimal():
            return Response({"detail": "after must be a number"}, status=400)

        model = Loan if file_kind == "credit" else Installment
        rows = model.objects.filter(tenant_id=tenant_id, loan_type=loan_type, id__gt=int(after))
        records = list(rows.order_by("id").values()[:PAGE_SIZE])
        next_after = records[-1]["id"] if len(records) == PAGE_SIZE else None
        return Response({"next": next_after, "records": records})


class SyncView(APIView):
    def post(self, request):
        """POST /api/sync {tenant_id, loan_type}: starts a sync and answers right away."""
        tenant_id = request.data.get("tenant_id")
        loan_type = request.data.get("loan_type")
        check_tenant(request, tenant_id)
        if loan_type not in LoanType.values:
            return Response({"detail": "loan_type must be RETAIL or COMMERCIAL"}, status=400)

        run = SyncRun.objects.create(tenant_id=tenant_id, loan_type=loan_type)
        threading.Thread(target=sync_in_background, args=[run]).start()
        return Response({"id": run.id, "status": run.status}, status=202)

    def get(self, request):
        """GET /api/sync?tenant_id=BANK001&loan_type=RETAIL: the latest sync and its issues."""
        tenant_id = request.query_params.get("tenant_id")
        loan_type = request.query_params.get("loan_type")
        check_tenant(request, tenant_id)

        run = SyncRun.objects.filter(tenant_id=tenant_id, loan_type=loan_type).order_by("-id").first()
        if run is None:
            return Response({"detail": "never synced"}, status=404)

        # If the server stopped during a sync, nobody changed its status.
        if run.status == SyncRun.Status.RUNNING and run.started_at < timezone.now() - GIVE_UP_AFTER:
            run.status = SyncRun.Status.FAILED
            run.message = "the sync was interrupted"

        # Errors first: "ERROR" comes before "WARNING" in the alphabet.
        issues = run.issues.order_by("severity", "id")[:ISSUES_SHOWN]
        return Response(
            {
                "id": run.id,
                "status": run.status,
                "message": run.message,
                "started_at": run.started_at,
                "finished_at": run.finished_at,
                "loan_count": run.loan_count,
                "installment_count": run.installment_count,
                "error_count": run.error_count,
                "warning_count": run.warning_count,
                "issues": issues.values(
                    "severity", "file_kind", "row_number", "record_key", "column", "value", "reason"
                ),
            }
        )


def sync_in_background(run):
    try:
        sync(run)
    finally:
        connection.close()  # each thread opens its own database connection


class ProfilingView(APIView):
    """GET /api/profiling?tenant_id=BANK001&loan_type=RETAIL

    Statistics for every column of the bank's loans, or of its installments
    with file_kind=payment_plan.
    """

    def get(self, request):
        tenant_id = request.query_params.get("tenant_id")
        loan_type = request.query_params.get("loan_type")
        file_kind = request.query_params.get("file_kind", "credit")

        check_tenant(request, tenant_id)
        if loan_type not in LoanType.values:
            return Response({"detail": "loan_type must be RETAIL or COMMERCIAL"}, status=400)
        if file_kind not in ("credit", "payment_plan"):
            return Response({"detail": "file_kind must be credit or payment_plan"}, status=400)

        return Response(profile(tenant_id, loan_type, file_kind))


class UploadView(APIView):
    """POST /api/upload   form fields: tenant_id, loan_type, file_kind, file, mode

    mode is "upload" (the file replaces all rows) or "update" (it changes or adds rows).

    Passes the file on to the bank, so that the browser never sees the bank's API key.
    """

    def post(self, request):
        tenant_id = request.data.get("tenant_id")
        check_tenant(request, tenant_id)
        file = request.FILES.get("file")
        if file is None:
            return Response({"detail": "no file sent"}, status=400)
        mode = request.data.get("mode", "upload")
        if mode not in ("upload", "update"):
            return Response({"detail": "mode must be upload or update"}, status=400)

        # MultipartEncoder sends the file in small pieces instead of loading it into memory.
        form = MultipartEncoder(
            {
                "loan_type": request.data.get("loan_type", ""),
                "file_kind": request.data.get("file_kind", ""),
                "file": ("data.csv", file.file, "text/csv"),
            }
        )
        headers = {"X-API-Key": get_api_key(tenant_id), "Content-Type": form.content_type}
        try:
            answer = requests.post(f"{settings.BANK_URL}/{mode}", data=form, headers=headers, timeout=600)
            return Response(answer.json(), status=answer.status_code)
        except requests.RequestException:
            return Response({"detail": "the bank can't be reached"}, status=502)


class ChartsView(APIView):
    """GET /api/charts?tenant_id=BANK001&loan_type=RETAIL: totals per month"""

    def get(self, request):
        tenant_id = request.query_params.get("tenant_id")
        loan_type = request.query_params.get("loan_type")
        check_tenant(request, tenant_id)
        if loan_type not in LoanType.values:
            return Response({"detail": "loan_type must be RETAIL or COMMERCIAL"}, status=400)

        return Response(get_charts(tenant_id, loan_type))
