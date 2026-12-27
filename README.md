# Financial Data Integration Adapter

Pulls loan portfolios from a simulated bank, normalizes and validates them, and
stores the latest version per tenant and loan type. Work in progress.

## Layout

- `external_bank/`: simulated bank web service
- `adapter/`: fetch, normalize, validate, store
- `api/`: REST API
- `rust_core/`: Rust module for the per-row work, called from Python
- `tests/`: tests
- `tests/files/`: small CSV files for testing manually, see `docs/testing.md`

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

Check it at http://localhost:8000/api/health.

Environment variables: `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT`,
`DJANGO_SECRET_KEY`, `DJANGO_DEBUG` (`1` or `0`), `DJANGO_ALLOWED_HOSTS` (comma-separated).

# virtual env:
```bash
source .venv/bin/activate
```

# new models:
```bash
.venv/bin/python manage.py makemigrations
.venv/bin/python manage.py migrate
```

## Tests

get PostgreSQL running 

```bash
.venv/bin/pytest                           # all tests
.venv/bin/pytest -v                        # show each test name

.venv/bin/pytest tests/test_setup.py
.venv/bin/pytest tests/test_api.py
.venv/bin/pytest tests/test_scenarios.py
```

- `tests/test_setup.py`: the database and the Rust module work
- `tests/test_scenarios.py`: the four scenarios from the task (banks are separate, loan types are separate, new data replaces old data, invalid data keeps the old data)
- `tests/test_api.py`: login, and no access to another bank's data on any endpoint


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

## Large files

Files are never loaded into memory as a whole: the CSV is read row by row and saved in
batches of 5,000, and the sync fetches, checks and saves 1,000 rows at a time.

Measured with a 204MB payment plan (2.4 million rows) and its 35MB credit file, on a
laptop in debug mode:

| Step | Time | Peak memory |
|---|---|---|
| Upload to the bank (payment plan) | about 2 minutes | about 210MB |
| Sync to the warehouse (both files) | about 4.5 minutes | about 180MB |

To make the test files, copy the samples 9 times. Each copy gets its own loan numbers:

```bash
.venv/bin/python scripts/make_large_csv.py ../retail_credit_masked.csv large_credit.csv 9
.venv/bin/python scripts/make_large_csv.py ../retail_payment_plan_masked.csv large_payment_plan.csv 9
```

## Login

The API uses JWT. Every request needs a token, except the login itself and `/api/health`.
Each user belongs to one bank (`TenantUser`).

To create a user:
1. Run `.venv/bin/python manage.py createsuperuser` once, and log in at http://localhost:8000/admin/.
2. Under **Users**, add a user, such as `bank001`.
3. Under **Tenant users**, choose that user and their bank.

```bash
curl -d "username=bank001" -d "password=<password>" http://localhost:8000/api/login
curl -H "Authorization: Bearer <access>" http://localhost:8000/api/me
```

The login answers with a token called `access`, which is valid for one hour.

## Reading the data

Returns a bank's loans from the warehouse, 100 at a time. `tenant_id` must be the
user's own bank, otherwise the answer is `403`.

```bash
curl -H "Authorization: Bearer <access>" \
     "http://localhost:8000/api/data?tenant_id=BANK001&loan_type=RETAIL"
```

Add `file_kind=payment_plan` for the installments, and `after=<next>` for the next page.

## Syncing through the API

The sync runs in the background, so the answer comes right away (`202`). `GET` shows how
the latest sync is going: `RUNNING`, `SUCCESS` or `FAILED`, with the first 200 validation issues.

```bash
curl -H "Authorization: Bearer <access>" -d tenant_id=BANK001 -d loan_type=RETAIL \
     http://localhost:8000/api/sync

curl -H "Authorization: Bearer <access>" \
     "http://localhost:8000/api/sync?tenant_id=BANK001&loan_type=RETAIL"
```

## Automatic sync

Checks every minute whether a bank has new data, by comparing the bank's version numbers
with those of the latest sync, and syncs only if they differ. Run it next to the server,
in its own terminal:

```bash
.venv/bin/python manage.py auto_sync
```

## Profiling

Statistics for every column in the warehouse: min, max, average and standard deviation for
numbers, unique values and the most frequent one for categories, and the percentage of
missing values for all. Add `file_kind=payment_plan` for the installments.

```bash
curl -H "Authorization: Bearer <access>" \
     "http://localhost:8000/api/profiling?tenant_id=BANK001&loan_type=RETAIL"
```

## Website

Open http://localhost:8000 and log in with a user that belongs to a bank. The page uploads
CSV files, starts a sync and shows its validation issues, two charts, the data and the statistics.
The charts use `GET /api/charts?tenant_id=BANK001&loan_type=RETAIL`.

Uploads go through `POST /api/upload`, which passes the file on to the bank. This way the
bank's API key stays on the server.
