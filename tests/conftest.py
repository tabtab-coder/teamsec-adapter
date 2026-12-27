"""Helpers shared by all tests. pytest finds this file by its name."""

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from adapter.models import SyncRun
from adapter.sync import sync
from api.models import TenantUser


def make_loans(count, prefix="LOAN"):
    """Raw loans as the bank sends them: all values are text."""
    loans = []
    for number in range(1, count + 1):
        loans.append(
            {
                "loan_account_number": f"{prefix}_{number}",
                "customer_id": f"CUST_{number}",
                "loan_status_code": "A",
                "original_loan_amount": "1000",
                "outstanding_principal_balance": "800",
                "nominal_interest_rate": "55.47",
                "total_installment_count": "12",
                "loan_start_date": "20250101",
                "final_maturity_date": "20260101",
            }
        )
    return loans


def make_installments(loans):
    """One raw installment for each loan."""
    installments = []
    for loan in loans:
        installments.append(
            {
                "loan_account_number": loan["loan_account_number"],
                "installment_number": "1",
                "scheduled_payment_date": "2025-02-01",
                "installment_amount": "100",
                "installment_status": "A",
            }
        )
    return installments


class FakeBank:
    """Replaces the bank's web service, so the tests don't need a running server."""

    def __init__(self):
        self.files = {}

    def send(self, tenant_id, loan_type, loans):
        self.files[tenant_id, loan_type, "credit"] = loans
        self.files[tenant_id, loan_type, "payment_plan"] = make_installments(loans)

    def fetch_pages(self, tenant_id, loan_type, file_kind):
        yield {"version": 1, "records": self.files[tenant_id, loan_type, file_kind]}


@pytest.fixture
def bank(db, monkeypatch):
    """A test with the parameter `bank` gets a FakeBank, which sync() then reads from."""
    fake_bank = FakeBank()
    monkeypatch.setattr("adapter.sync.fetch_pages", fake_bank.fetch_pages)
    return fake_bank


def run_sync(tenant_id, loan_type):
    run = SyncRun.objects.create(tenant_id=tenant_id, loan_type=loan_type)
    sync(run)
    return run


def log_in(tenant_id):
    """Returns an API client that is logged in as a user of this bank."""
    user = User.objects.create_user(username=f"user-{tenant_id}")
    TenantUser.objects.create(user=user, tenant_id=tenant_id)
    client = APIClient()
    client.force_authenticate(user)
    return client
