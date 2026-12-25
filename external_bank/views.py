"""Bank endpoints. Each request must send the bank's key in the X-API-Key header.

The key alone decides which bank the caller is, so a bank can only read or
change its own data.
"""

from django.conf import settings
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import BankDataset
from .services import UploadError, save_file

PAGE_SIZE = 1000


def get_bank(request):
    """Returns the bank of the API key (such as BANK001), or None if the key is wrong."""
    return settings.BANK_API_KEYS.get(request.headers.get("X-API-Key"))


def dataset_info(dataset):
    return {
        "tenant_id": dataset.tenant_id,
        "loan_type": dataset.loan_type,
        "file_kind": dataset.file_kind,
        "version": dataset.version,
        "row_count": dataset.row_count,
        "updated_at": dataset.updated_at,
    }


class BankView(APIView):
    # The bank uses its own API keys, not our platform's login.
    authentication_classes = []
    permission_classes = []


class UploadView(BankView):
    """POST /bank/upload   form fields: loan_type, file_kind, file"""

    is_update = False

    def post(self, request):
        bank = get_bank(request)
        if bank is None:
            return Response({"detail": "missing or invalid X-API-Key"}, status=401)
        file = request.FILES.get("file")
        if file is None:
            return Response({"detail": "no file sent"}, status=400)

        try:
            dataset = save_file(
                bank, request.data.get("loan_type"), request.data.get("file_kind"), file, self.is_update
            )
        except UploadError as error:
            return Response({"detail": str(error)}, status=400)
        return Response(dataset_info(dataset))


class UpdateView(UploadView):
    """POST /bank/update   same fields as upload"""

    is_update = True


class DataView(BankView):
    """GET /bank/data?loan_type=RETAIL&file_kind=credit&after=0

    Returns 1000 rows at a time. For the next page, send `after` = the `next`
    value of this page. `next` is null on the last page.
    """

    def get(self, request):
        bank = get_bank(request)
        if bank is None:
            return Response({"detail": "missing or invalid X-API-Key"}, status=401)
        after = request.query_params.get("after", "0")
        if not after.isdecimal():
            return Response({"detail": "after must be a number"}, status=400)

        dataset = BankDataset.objects.filter(
            tenant_id=bank,
            loan_type=request.query_params.get("loan_type"),
            file_kind=request.query_params.get("file_kind"),
        ).first()
        if dataset is None:
            return Response({"detail": "no data for this loan_type and file_kind"}, status=404)

        records = list(dataset.records.filter(id__gt=int(after)).order_by("id")[:PAGE_SIZE])

        # If an upload finished while we were reading, these rows may not match the version.
        version = dataset.version
        dataset.refresh_from_db()
        if dataset.version != version:
            return Response({"detail": "data changed, start again from the first page"}, status=409)

        response = dataset_info(dataset)
        response["next"] = records[-1].id if len(records) == PAGE_SIZE else None
        response["records"] = [record.data for record in records]
        return Response(response)
