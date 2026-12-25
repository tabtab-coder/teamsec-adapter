"""Business logic of the bank: reads an uploaded CSV and saves its rows."""

import csv
import io
from itertools import batched

from django.db import reset_queries, transaction

from .models import BankDataset, BankRecord

LOAN_TYPES = ["RETAIL", "COMMERCIAL"]
BATCH_SIZE = 5000

# The columns that identify a row in each kind of file.
KEY_COLUMNS = {
    "credit": ["loan_account_number"],
    "payment_plan": ["loan_account_number", "installment_number"],
}


class UploadError(Exception):
    """The file can't be accepted (shown to the caller as HTTP 400)."""


def make_key(row, file_kind):
    """credit: "LOAN_1"   payment_plan: "LOAN_1#2" (loan number # installment number)"""
    if file_kind == "credit":
        return row["loan_account_number"]
    return row["loan_account_number"] + "#" + row["installment_number"]


def save_file(tenant_id, loan_type, file_kind, file, is_update):
    """Upload: the file replaces all rows of the dataset.
    Update: rows with an existing key are replaced, the others are added."""
    if loan_type not in LOAN_TYPES:
        raise UploadError("loan_type must be RETAIL or COMMERCIAL")
    if file_kind not in KEY_COLUMNS:
        raise UploadError("file_kind must be credit or payment_plan")

    # Reads the file row by row, so a large file never fills up the memory.
    text = io.TextIOWrapper(file, encoding="utf-8-sig", newline="")
    reader = csv.DictReader(text, delimiter=";", restkey="_extra", restval="")
    columns = reader.fieldnames or []
    for column in KEY_COLUMNS[file_kind]:
        if column not in columns:
            raise UploadError(f"column {column} not found (the file must be separated by ;)")

    with transaction.atomic():  # all or nothing: if anything fails, the old data stays
        # 1. Find the dataset. select_for_update makes a second upload to it wait.
        dataset, _ = BankDataset.objects.select_for_update().get_or_create(
            tenant_id=tenant_id, loan_type=loan_type, file_kind=file_kind
        )

        # 2. An upload empties the dataset. An update checks that it can continue.
        if not is_update:
            dataset.records.all().delete()
            dataset.columns = columns
        elif dataset.version == 0:
            raise UploadError("nothing to update yet, upload the full file first")
        elif columns != dataset.columns:
            raise UploadError("the columns don't match the uploaded file")

        # 3. Save the rows, one batch at a time.
        for rows in batched(reader, BATCH_SIZE):
            if is_update:
                rows = remove_old_versions(dataset, rows)

            records = []
            for row in rows:
                records.append(BankRecord(dataset=dataset, row_key=make_key(row, file_kind), data=row))
            BankRecord.objects.bulk_create(records)
            reset_queries()  # with DEBUG on, Django keeps every query in memory

        # 4. The new version tells the adapter that something changed.
        dataset.version += 1
        dataset.row_count = dataset.records.count()
        dataset.save()

    return dataset


def remove_old_versions(dataset, rows):
    """Deletes the stored rows that these rows replace, and returns the rows to save.
    If a key is repeated in the file, the last row wins."""
    new_rows = {}
    for row in rows:
        new_rows[make_key(row, dataset.file_kind)] = row
    dataset.records.filter(row_key__in=new_rows.keys()).delete()
    return new_rows.values()
