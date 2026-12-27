"""Sync (R6): copies one bank's data into the warehouse.

fetch from the bank -> normalize (R5) -> validate (R4) -> replace the old data
"""

import logging
from datetime import timedelta

import requests
from django.conf import settings
from django.db import reset_queries, transaction
from django.utils import timezone

from .models import Installment, Loan, SyncRun, ValidationIssue
from .normalizers import normalize_rows
from .validators import Validator


logger = logging.getLogger(__name__)

GIVE_UP_AFTER = timedelta(minutes=10)  # a sync that runs longer has probably died with the server


class SyncError(Exception):
    """The sync can't continue. The old data stays."""


def sync(run):
    """Replaces the bank's loans and installments. `run` is a new SyncRun; the result is saved in it."""
    tenant_id, loan_type = run.tenant_id, run.loan_type
    validator = Validator()

    try:
        with transaction.atomic():
            Loan.objects.filter(tenant_id=tenant_id, loan_type=loan_type).delete()
            Installment.objects.filter(tenant_id=tenant_id, loan_type=loan_type).delete()

            # Loans first: the installments are checked against them.
            for page in fetch_pages(tenant_id, loan_type, "credit"):
                normalized_rows, problematic_rows = normalize_rows(page["records"], "credit")
                validator.check_loans(normalized_rows, problematic_rows)
                if validator.is_valid:  # after an error, only keep checking
                    save_rows(Loan, tenant_id, loan_type, normalized_rows)
            run.credit_version = page["version"]  # only once the whole file was read

            for page in fetch_pages(tenant_id, loan_type, "payment_plan"):
                normalized_rows, problematic_rows = normalize_rows(page["records"], "payment_plan")
                validator.check_installments(normalized_rows, problematic_rows)
                if validator.is_valid:
                    save_rows(Installment, tenant_id, loan_type, normalized_rows)
            run.payment_plan_version = page["version"]

            if not validator.is_valid:
                raise SyncError("validation failed")
        run.status = SyncRun.Status.SUCCESS
    except Exception as error:  # catch everything, or the run would stay RUNNING
        if not isinstance(error, SyncError):
            logger.exception("sync of %s %s failed", tenant_id, loan_type)
        run.status = SyncRun.Status.FAILED
        run.message = str(error)

    # Saved after the transaction, so the issues are kept when the data is not.
    for issue in validator.issues:
        issue.sync_run = run
    ValidationIssue.objects.bulk_create(validator.issues)

    # The status is saved last: once it says SUCCESS or FAILED, everything else is there.
    run.loan_count = validator.rows_checked["credit"]
    run.installment_count = validator.rows_checked["payment_plan"]
    run.error_count = validator.counts["ERROR"]
    run.warning_count = validator.counts["WARNING"]
    run.finished_at = timezone.now()
    run.save()


def fetch_pages(tenant_id, loan_type, file_kind):
    """Reads the bank's data page by page, so only one page is in memory at a time."""
    headers = {"X-API-Key": get_api_key(tenant_id)}
    version = None
    after = 0
    while after is not None:
        response = requests.get(
            f"{settings.BANK_URL}/data",
            params={"loan_type": loan_type, "file_kind": file_kind, "after": after},
            headers=headers,
            timeout=30,
        )
        if response.status_code != 200:
            raise SyncError(f"the bank answered {response.status_code} for {file_kind}: {response.text[:200]}")
        page = response.json()

        # Never mix old and new rows.
        if version is not None and page["version"] != version:
            raise SyncError(f"the bank's {file_kind} data changed during the sync")
        version = page["version"]

        yield page
        after = page["next"]


def get_api_key(tenant_id):
    for api_key, bank in settings.BANK_API_KEYS.items():
        if bank == tenant_id:
            return api_key
    raise SyncError(f"no API key for {tenant_id}")


def save_rows(model, tenant_id, loan_type, normalized_rows):
    """model is Loan or Installment."""
    objects = []
    for row in normalized_rows:
        objects.append(model(tenant_id=tenant_id, loan_type=loan_type, **row))
    model.objects.bulk_create(objects)
    reset_queries()  # with DEBUG on, Django keeps every query in memory
