"""Login and tenant isolation (R9): who may call the API, and for which bank."""

import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from api.models import TenantUser

from .conftest import log_in

# Every endpoint that handles a bank's data. Add new ones here.
ENDPOINTS = [
    ("GET", "/api/data"),
    ("GET", "/api/sync"),
    ("POST", "/api/sync"),
    ("POST", "/api/upload"),
    ("GET", "/api/profiling"),
    ("GET", "/api/charts"),
]


def call(client, method, url, tenant_id):
    params = {"tenant_id": tenant_id, "loan_type": "RETAIL"}
    if method == "GET":
        return client.get(url, params)
    return client.post(url, params)


@pytest.mark.django_db
@pytest.mark.parametrize("method, url", ENDPOINTS)
def test_no_token_is_refused(method, url):
    response = call(APIClient(), method, url, "BANK001")
    assert response.status_code == 401


@pytest.mark.django_db
@pytest.mark.parametrize("method, url", ENDPOINTS)
def test_another_bank_is_refused(method, url):
    client = log_in("BANK001")
    response = call(client, method, url, "BANK002")
    assert response.status_code == 403


@pytest.mark.django_db
def test_login_gives_a_token_that_works():
    user = User.objects.create_user(username="anna", password="right-password")
    TenantUser.objects.create(user=user, tenant_id="BANK001")
    client = APIClient()

    response = client.post("/api/login", {"username": "anna", "password": "wrong-password"})
    assert response.status_code == 401

    response = client.post("/api/login", {"username": "anna", "password": "right-password"})
    assert response.status_code == 200
    token = response.json()["access"]

    response = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert response.json() == {"username": "anna", "tenant_id": "BANK001"}
