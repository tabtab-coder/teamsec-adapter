"""The numbers behind the website's charts: totals per month, calculated by PostgreSQL."""

from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncMonth

from .models import Installment, Loan


def get_charts(tenant_id, loan_type):
    installments = Installment.objects.filter(tenant_id=tenant_id, loan_type=loan_type)
    loans = Loan.objects.filter(tenant_id=tenant_id, loan_type=loan_type)

    # TruncMonth turns 2025-03-17 into 2025-03-01, so all days of a month form one group.
    due_per_month = (
        installments.annotate(month=TruncMonth("scheduled_payment_date"))
        .values("month")
        .annotate(
            paid=Sum("installment_amount", filter=Q(installment_status="PAID"), default=0),
            open=Sum("installment_amount", filter=Q(installment_status="OPEN"), default=0),
        )
        .order_by("month")
    )
    loans_per_month = (
        loans.annotate(month=TruncMonth("loan_start_date"))
        .values("month")
        .annotate(loans=Count("id"))
        .order_by("month")
    )
    return {"due_per_month": list(due_per_month), "loans_per_month": list(loans_per_month)}
