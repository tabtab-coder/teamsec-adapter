import pytest
from django.db import connection
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_database_is_postgres():
    assert connection.vendor == "postgresql"


@pytest.mark.django_db
def test_health_reaches_database_and_rust():
    response = APIClient().get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "rust_core": "0.1.0"}
