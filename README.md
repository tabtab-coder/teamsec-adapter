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

## Simulated bank

Each bank sends its own key in the `X-API-Key` header, and the key decides whose
data is read or changed. Demo keys: `bank001-secret`, `bank002-secret`, `bank003-secret`.

| Endpoint | What it does |
|---|---|
| `POST /bank/upload` | Replaces a dataset with a CSV file |
| `POST /bank/update` | Adds rows, or replaces rows with the same key |
| `GET /bank/data` | Returns the current data as JSON, page by page |

`loan_type` is `RETAIL` or `COMMERCIAL`; `file_kind` is `credit` or `payment_plan`.
Files must be UTF-8 and semicolon-separated.

```bash
curl -H "X-API-Key: bank001-secret" -F loan_type=RETAIL -F file_kind=credit \
     -F "file=@../retail_credit_masked.csv" http://localhost:8000/bank/upload

curl -H "X-API-Key: bank001-secret" \
     "http://localhost:8000/bank/data?loan_type=RETAIL&file_kind=credit"
```

Data comes 1,000 rows at a time. For the next page, send `after` with the `next` value of the previous page; `next` is `null` on the last page. If `version` differs between pages, or the answer is `409`, the data changed: start again from the first page.

The task doesn't define the update format. `/bank/update` accepts a CSV with the same columns as the upload. Rows with an existing key (loan number, plus installment number for payment plans) are replaced, and new ones are added.

## Sync

Copies one bank's data into the warehouse. The server must be running, because the data is read from the bank's web service (`BANK_URL`, default `http://localhost:8000/bank`).

```bash
.venv/bin/python manage.py sync BANK001 RETAIL
```

The new data replaces the old in one transaction. If anything fails, such as the validation, the old data stays and the reason is saved in `SyncRun` and `ValidationIssue`.
