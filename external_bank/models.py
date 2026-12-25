from django.db import models


class BankDataset(models.Model):
    """One dataset at the bank: (bank, loan type, file kind).

    `version` goes up by one on every upload or update, so the adapter can
    tell that new data has arrived.
    """

    tenant_id = models.CharField(max_length=16)  # BANK001, BANK002, BANK003
    loan_type = models.CharField(max_length=16)  # RETAIL | COMMERCIAL
    file_kind = models.CharField(max_length=16)  # credit | payment_plan
    columns = models.JSONField(default=list)  # CSV header, in file order
    version = models.PositiveIntegerField(default=0)
    row_count = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant_id", "loan_type", "file_kind"], name="unique_bank_dataset")
        ]


class BankRecord(models.Model):
    """One CSV row, stored as uploaded: raw strings, dirty values included.

    Cleaning the data is the adapter's job, not the bank's.
    """

    dataset = models.ForeignKey(BankDataset, on_delete=models.CASCADE, related_name="records", db_index=False)
    row_key = models.CharField(max_length=128)  # loan number (+ "#installment number" for payment plans)
    data = models.JSONField()  # {"column name": "raw value", ...}

    class Meta:
        indexes = [
            models.Index(fields=["dataset", "row_key"]),  # finding rows to update
            models.Index(fields=["dataset", "id"]),  # reading page by page
        ]
