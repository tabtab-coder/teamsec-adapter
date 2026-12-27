"""The warehouse: clean, typed data, ready for analysis.

Every loan and installment stores its tenant (bank) and loan type, so each
bank's retail and commercial data can be read or replaced on its own.
"""

from django.db import models


class LoanType(models.TextChoices):
    RETAIL = "RETAIL"
    COMMERCIAL = "COMMERCIAL"


class Tenant(models.Model):
    """A bank that uses our platform."""

    id = models.CharField(primary_key=True, max_length=16)  # BANK001
    name = models.CharField(max_length=100)

    def __str__(self):
        return self.id


class Loan(models.Model):
    """One row of a credit file. Rates are fractions: 55.47% is stored as 0.554700."""

    # db_index=False: the unique constraint below already gives an index that starts with tenant.
    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, db_index=False)
    loan_type = models.CharField(max_length=16, choices=LoanType.choices)

    # Who and what
    loan_account_number = models.CharField(max_length=64)
    customer_id = models.CharField(max_length=64)
    customer_type = models.CharField(max_length=16, null=True)
    loan_status_code = models.CharField(max_length=16)
    days_past_due = models.PositiveIntegerField(null=True)

    # Installment counts
    total_installment_count = models.PositiveIntegerField()
    outstanding_installment_count = models.PositiveIntegerField(null=True)
    paid_installment_count = models.PositiveIntegerField(null=True)
    grace_period_months = models.PositiveIntegerField(null=True)
    installment_frequency = models.PositiveIntegerField(null=True)

    # Amounts
    original_loan_amount = models.DecimalField(max_digits=18, decimal_places=2)
    outstanding_principal_balance = models.DecimalField(max_digits=18, decimal_places=2)
    total_interest_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    kkdf_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    bsmv_amount = models.DecimalField(max_digits=18, decimal_places=2, null=True)

    # Rates
    nominal_interest_rate = models.DecimalField(max_digits=10, decimal_places=6)
    kkdf_rate = models.DecimalField(max_digits=10, decimal_places=6, null=True)
    bsmv_rate = models.DecimalField(max_digits=10, decimal_places=6, null=True)

    # Dates
    loan_start_date = models.DateField()
    first_payment_date = models.DateField(null=True)
    final_maturity_date = models.DateField()
    loan_closing_date = models.DateField(null=True)  # empty while the loan is open

    # Ratings (missing for some loans)
    internal_rating = models.IntegerField(null=True)
    external_rating = models.IntegerField(null=True)

    # Retail only
    insurance_included = models.BooleanField(null=True)
    customer_district_code = models.CharField(max_length=32, null=True)
    customer_province_code = models.CharField(max_length=32, null=True)

    # Commercial only
    customer_region_code = models.CharField(max_length=32, null=True)
    loan_product_type = models.CharField(max_length=16, null=True)
    loan_status_flag = models.CharField(max_length=16, null=True)
    sector_code = models.CharField(max_length=16, null=True)
    risk_class = models.CharField(max_length=16, null=True)
    customer_segment = models.CharField(max_length=16, null=True)
    internal_credit_rating = models.IntegerField(null=True)
    default_probability = models.DecimalField(max_digits=10, decimal_places=6, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tenant", "loan_type", "loan_account_number"], name="unique_loan")
        ]
        indexes = [models.Index(fields=["tenant", "loan_type", "id"])]  # reading page by page


class Installment(models.Model):
    """One row of a payment plan file.

    It belongs to the loan with the same tenant, loan_type and loan_account_number.
    """

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT, db_index=False)
    loan_type = models.CharField(max_length=16, choices=LoanType.choices)
    loan_account_number = models.CharField(max_length=64)
    installment_number = models.PositiveIntegerField()

    scheduled_payment_date = models.DateField()
    actual_payment_date = models.DateField(null=True)  # empty until it is paid
    installment_status = models.CharField(max_length=16)

    # Amounts
    installment_amount = models.DecimalField(max_digits=18, decimal_places=2)
    principal_component = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    interest_component = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    kkdf_component = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    bsmv_component = models.DecimalField(max_digits=18, decimal_places=2, null=True)

    # Still to be paid
    remaining_principal = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    remaining_interest = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    remaining_kkdf = models.DecimalField(max_digits=18, decimal_places=2, null=True)
    remaining_bsmv = models.DecimalField(max_digits=18, decimal_places=2, null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "loan_type", "loan_account_number", "installment_number"],
                name="unique_installment",
            )
        ]
        indexes = [models.Index(fields=["tenant", "loan_type", "id"])]  # reading page by page


class SyncRun(models.Model):
    """One attempt to copy a bank's data into the warehouse."""

    class Status(models.TextChoices):
        RUNNING = "RUNNING"
        SUCCESS = "SUCCESS"
        FAILED = "FAILED"

    tenant = models.ForeignKey(Tenant, on_delete=models.PROTECT)
    loan_type = models.CharField(max_length=16, choices=LoanType.choices)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.RUNNING)
    message = models.TextField(blank=True)  # why it failed
    started_at = models.DateTimeField(auto_now_add=True)
    finished_at = models.DateTimeField(null=True)

    # The bank's versions of the data, to know later if there is something new.
    credit_version = models.PositiveIntegerField(null=True)
    payment_plan_version = models.PositiveIntegerField(null=True)

    loan_count = models.PositiveIntegerField(default=0)
    installment_count = models.PositiveIntegerField(default=0)
    error_count = models.PositiveIntegerField(default=0)
    warning_count = models.PositiveIntegerField(default=0)


class ValidationIssue(models.Model):
    """One problem found in the bank's data during a sync."""

    class Severity(models.TextChoices):
        ERROR = "ERROR"  # the sync is rejected
        WARNING = "WARNING"  # the data is loaded, but something looks wrong

    sync_run = models.ForeignKey(SyncRun, on_delete=models.CASCADE, related_name="issues")
    severity = models.CharField(max_length=16, choices=Severity.choices)
    file_kind = models.CharField(max_length=16)  # credit | payment_plan
    row_number = models.PositiveIntegerField(null=True)  # position in the bank's data, from 1
    record_key = models.CharField(max_length=128, blank=True)  # LOAN_1 or LOAN_1#2
    column = models.CharField(max_length=64, blank=True)
    value = models.CharField(max_length=200, blank=True)
    reason = models.CharField(max_length=200)
