# Financial Data Integration Adapter

Pulls loan portfolios from a simulated bank, normalizes and validates them, and
stores the latest version per tenant and loan type. Work in progress.

## Layout

- `external_bank/`: simulated bank web service
- `adapter/`: fetch, normalize, validate, store
- `api/`: REST API
- `rust_core/`: Rust module for the per-row work, called from Python
- `tests/`: tests

## Setup

Requirements: Python 3.12, a Rust toolchain, and PostgreSQL with a database
`teamsec` owned by user `teamsec` (password `teamsec`). The user needs `CREATEDB`
to run the tests.

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install ./rust_core      # rerun after changing Rust code
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

# virtual env:
```bash
source .venv/bin/activate
```

# new models:
```bash
.venv/bin/python manage.py makemigrations
.venv/bin/python manage.py migrate
```

# tests
```bash
.venv/bin/pytest
.venv/bin/pytest        # all tests
.venv/bin/pytest -v     # show each test name
.venv/bin/pytest tests/test_setup.py::test_health_reaches_database_and_rust   # just one
```

Check it at http://localhost:8000/api/health.

Environment variables: `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`,
`DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (`1` or `0`), `DJANGO_ALLOWED_HOSTS` (comma-separated).

## Tests

