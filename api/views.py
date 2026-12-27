import rust_core
from django.db import connection
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from adapter.models import Installment, Loan, LoanType

from .models import TenantUser
from .tenants import check_tenant

PAGE_SIZE = 100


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
