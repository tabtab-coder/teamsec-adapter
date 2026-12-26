"""Validation (R4): checks the clean rows before they reach the warehouse.

ERROR:   the row can't be used. One error rejects the whole sync.
WARNING: the row can be used, but its numbers don't add up. It is only reported.
"""

from dataclasses import dataclass, field
from datetime import date

from .models import ValidationIssue

ERROR = "ERROR"
WARNING = "WARNING"
MAX_ISSUES_KEPT = 1000  # of each severity in each file; the rest are only counted

# These columns must have a value. The others may be empty.
REQUIRED = {
    "credit": [
        "loan_account_number",
        "customer_id",
        "loan_status_code",
        "original_loan_amount",
        "outstanding_principal_balance",
        "nominal_interest_rate",
        "total_installment_count",
        "loan_start_date",
        "final_maturity_date",
    ],
    "payment_plan": [
        "loan_account_number",
        "installment_number",
        "scheduled_payment_date",
        "installment_amount",
        "installment_status",
    ],
}

# These amounts and counts can't be negative.
NOT_NEGATIVE = {
    "credit": [
        "original_loan_amount",
        "outstanding_principal_balance",
        "total_interest_amount",
        "kkdf_amount",
        "bsmv_amount",
        "days_past_due",
        "total_installment_count",
        "outstanding_installment_count",
        "paid_installment_count",
        "grace_period_months",
        "installment_frequency",
    ],
    "payment_plan": [
        "installment_amount",
        "principal_component",
        "interest_component",
        "kkdf_component",
        "bsmv_component",
        "remaining_principal",
        "remaining_interest",
        "remaining_kkdf",
        "remaining_bsmv",
    ],
}

# These must be between 0 and 1 (0% to 100%).
RATES = {
    "credit": ["nominal_interest_rate", "kkdf_rate", "bsmv_rate", "default_probability"],
    "payment_plan": [],
}


@dataclass(slots=True)  # slots: uses less memory, there is one of these per loan
class LoanInfo:
    """What the cross-file check needs to know about a loan."""

    total_installments: int | None
    final_date: date | None
    installments_seen: list = field(default_factory=list)


class Validator:
    """Checks the data of one bank and loan type, batch by batch.

    First check_loans for all loans, then check_installments for all
    installments. `normalized_rows` and `problematic_rows` are the result of normalize_rows.
    """

    def __init__(self):
        self.issues = []  # ValidationIssue objects, not saved yet
        self.counts = {ERROR: 0, WARNING: 0}
        self.kept = {}  # (severity, file_kind) -> how many are in `issues`
        self.rows_checked = {"credit": 0, "payment_plan": 0}

        # Loan number -> LoanInfo. Only this is kept in memory, never the full rows.
        self.loans = {}

    @property
    def is_valid(self):
        # Without loans, the sync would replace good data with nothing.
        has_loans = self.rows_checked["credit"] > 0
        return has_loans and self.counts[ERROR] == 0

    def check_loans(self, normalized_rows, problematic_rows):
        first_row = self._check_fields("credit", normalized_rows, problematic_rows)

        for row_number, row in enumerate(normalized_rows, start=first_row):
            loan = row["loan_account_number"]
            if loan in self.loans:
                self.add_issue(ERROR, "credit", row_number, row, "loan_account_number", "this loan is repeated")
            elif loan is not None:
                self.loans[loan] = LoanInfo(row["total_installment_count"], row["final_maturity_date"])

            start, end = row["loan_start_date"], row["final_maturity_date"]
            if None not in (start, end) and end < start:
                reason = f"before the loan starts ({start})"
                self.add_issue(ERROR, "credit", row_number, row, "final_maturity_date", reason)

            # Numbers that don't add up
            paid, outstanding = row["paid_installment_count"], row["outstanding_installment_count"]
            total = row["total_installment_count"]
            if None not in (paid, outstanding, total) and paid + outstanding != total:
                reason = f"paid ({paid}) + outstanding ({outstanding}) is not the total"
                self.add_issue(WARNING, "credit", row_number, row, "total_installment_count", reason)

            balance, original = row["outstanding_principal_balance"], row["original_loan_amount"]
            if None not in (balance, original) and balance > original:
                reason = f"higher than the original amount ({original})"
                self.add_issue(WARNING, "credit", row_number, row, "outstanding_principal_balance", reason)

    def check_installments(self, normalized_rows, problematic_rows):
        first_row = self._check_fields("payment_plan", normalized_rows, problematic_rows)

        for row_number, row in enumerate(normalized_rows, start=first_row):
            installment_number = row["installment_number"]
            if installment_number is not None and installment_number < 1:
                self.add_issue(ERROR, "payment_plan", row_number, row, "installment_number", "must be 1 or more")
            self._check_against_loan(row_number, row)

    def _check_against_loan(self, row_number, row):
        """The cross-file check: compares one installment with its loan."""

        def report(severity, column, reason):
            self.add_issue(severity, "payment_plan", row_number, row, column, reason)

        installment_number = row["installment_number"]
        if row["loan_account_number"] is None or installment_number is None:
            return  # already reported as missing

        # 1. The loan must exist.
        loan = self.loans.get(row["loan_account_number"])
        if loan is None:
            report(ERROR, "loan_account_number", "no such loan in the credit file")
            return

        # 2. The same installment can't come twice.
        if installment_number in loan.installments_seen:
            report(ERROR, "installment_number", "this installment is repeated")
            return
        loan.installments_seen.append(installment_number)

        # 3. The number should fit in the loan's total.
        if loan.total_installments is not None and installment_number > loan.total_installments:
            report(WARNING, "installment_number", f"above the loan's total of {loan.total_installments} installments")

        # 4. The payment should not be after the loan's final date.
        if row["actual_payment_date"] is not None:
            column = "actual_payment_date"
        else:
            column = "scheduled_payment_date"  # not paid yet: use the due date
        payment_date = row[column]
        if None not in (payment_date, loan.final_date) and payment_date > loan.final_date:
            report(WARNING, column, f"after the loan's final date ({loan.final_date})")

    def _check_fields(self, file_kind, normalized_rows, problematic_rows):
        """Checks every value on its own. Returns the row number of the batch's first row."""
        first_row = self.rows_checked[file_kind] + 1
        self.rows_checked[file_kind] += len(normalized_rows)

        # 1. Values of the wrong type: normalization found them, here they become errors.
        wrong_type = set()
        for problem in problematic_rows:
            position, column = problem["row"], problem["column"]
            wrong_type.add((position, column))
            self.add_issue(
                ERROR, file_kind, first_row + position, normalized_rows[position], column, problem["reason"], problem["value"]
            )

        for position, row in enumerate(normalized_rows):
            row_number = first_row + position

            # 2. Missing values. A wrong type is None too, but was already reported.
            for column in REQUIRED[file_kind]:
                if row[column] is None and (position, column) not in wrong_type:
                    self.add_issue(ERROR, file_kind, row_number, row, column, "required value is missing")

            # 3. Ranges
            for column in NOT_NEGATIVE[file_kind]:
                if row[column] is not None and row[column] < 0:
                    self.add_issue(ERROR, file_kind, row_number, row, column, "can't be negative")
            for column in RATES[file_kind]:
                if row[column] is not None and not 0 <= row[column] <= 1:
                    self.add_issue(ERROR, file_kind, row_number, row, column, "must be between 0% and 100%")

        return first_row

    def add_issue(self, severity, file_kind, row_number, row, column, reason, value=None):
        self.counts[severity] += 1
        kept = self.kept.get((severity, file_kind), 0)
        if kept >= MAX_ISSUES_KEPT:
            return
        self.kept[severity, file_kind] = kept + 1

        record_key = row["loan_account_number"] or ""
        if file_kind == "payment_plan":
            record_key += f"#{row['installment_number']}"
        if value is None:
            value = row.get(column)

        self.issues.append(
            ValidationIssue(
                severity=severity,
                file_kind=file_kind,
                row_number=row_number,
                record_key=record_key[:128],
                column=column,
                value="" if value is None else str(value)[:200],
                reason=reason,
            )
        )
