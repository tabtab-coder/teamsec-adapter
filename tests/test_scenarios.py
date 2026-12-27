"""The four scenarios from the task."""

from adapter.models import Installment, Loan

from .conftest import log_in, make_loans, run_sync


def get_loan_numbers(client, tenant_id, loan_type):
    response = client.get("/api/data", {"tenant_id": tenant_id, "loan_type": loan_type})
    assert response.status_code == 200
    return [loan["loan_account_number"] for loan in response.json()["records"]]


def test_bank_never_gets_another_banks_data(bank):
    bank.send("BANK001", "RETAIL", make_loans(2, prefix="FIRST"))
    bank.send("BANK002", "RETAIL", make_loans(3, prefix="SECOND"))
    assert run_sync("BANK001", "RETAIL").status == "SUCCESS"
    assert run_sync("BANK002", "RETAIL").status == "SUCCESS"

    client = log_in("BANK001")
    assert get_loan_numbers(client, "BANK001", "RETAIL") == ["FIRST_1", "FIRST_2"]

    response = client.get("/api/data", {"tenant_id": "BANK002", "loan_type": "RETAIL"})
    assert response.status_code == 403


def test_retail_and_commercial_are_separate(bank):
    bank.send("BANK001", "RETAIL", make_loans(2, prefix="RETAIL"))
    bank.send("BANK001", "COMMERCIAL", make_loans(1, prefix="COMMERCIAL"))
    assert run_sync("BANK001", "RETAIL").status == "SUCCESS"
    assert run_sync("BANK001", "COMMERCIAL").status == "SUCCESS"

    client = log_in("BANK001")
    assert get_loan_numbers(client, "BANK001", "RETAIL") == ["RETAIL_1", "RETAIL_2"]
    assert get_loan_numbers(client, "BANK001", "COMMERCIAL") == ["COMMERCIAL_1"]


def test_new_data_replaces_old_data(bank):
    bank.send("BANK001", "RETAIL", make_loans(1000, prefix="OLD"))
    assert run_sync("BANK001", "RETAIL").status == "SUCCESS"
    assert Loan.objects.count() == 1000

    bank.send("BANK001", "RETAIL", make_loans(2000, prefix="NEW"))
    assert run_sync("BANK001", "RETAIL").status == "SUCCESS"
    assert Loan.objects.count() == 2000  # not 3000
    assert Installment.objects.count() == 2000


def test_invalid_data_keeps_old_data(bank):
    bank.send("BANK001", "RETAIL", make_loans(10))
    assert run_sync("BANK001", "RETAIL").status == "SUCCESS"
    old_loans = list(Loan.objects.order_by("id").values())
    old_installments = list(Installment.objects.order_by("id").values())

    broken_loans = make_loans(20)
    broken_loans[5]["loan_start_date"] = "20251345"  # there is no month 13
    bank.send("BANK001", "RETAIL", broken_loans)
    run = run_sync("BANK001", "RETAIL")

    assert run.status == "FAILED"
    assert run.issues.filter(severity="ERROR", column="loan_start_date").exists()
    assert list(Loan.objects.order_by("id").values()) == old_loans
    assert list(Installment.objects.order_by("id").values()) == old_installments
