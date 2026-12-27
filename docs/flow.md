# How the app works

Part 1 shows the big picture. Part 2 shows which function does the work for each rule of the task.

Four words used below:

- **Bank**: `external_bank/`. It plays the bank's own system and keeps the raw CSV rows.
- **Adapter**: `adapter/`. It fetches the bank's data, cleans it, checks it and stores it.
- **Warehouse**: the `Loan` and `Installment` tables. They hold clean data only.
- **Run**: one row in the `SyncRun` table. It is one attempt to sync, with its status and result.

# Part 1: the big picture

## 1.1 Overview

Users start on the website. A sync can start in three ways, and all three call the same function, `sync(run)`.

```mermaid
flowchart TD
    user(["User opens the website and logs in"]) --> page["Website<br/>frontend/index.html"]
    page -->|"requests with a JWT token"| api["Our REST API<br/>api/views.py"]
    api -->|"upload: passes the CSV on"| bank["Simulated bank<br/>external_bank/"]
    bank <--> raw[("Bank's tables<br/>raw rows")]

    api -->|"1. POST /api/sync"| sync["sync(run)<br/>adapter/sync.py"]
    cmd(["2. manage.py sync"]) --> sync
    auto(["3. manage.py auto_sync"]) -->|"if the bank has new data"| sync

    sync <-->|"HTTP with X-API-Key"| bank
    sync --> clean["Normalize in Rust,<br/>then validate"]
    clean --> wh[("Warehouse<br/>loans and installments")]
    wh -->|"data, statistics, charts"| api
```

The bank and our API run in the same Django server here, but the adapter still talks to the bank only over HTTP. It never reads the bank's tables directly. All tables are in one PostgreSQL database.

## 1.2 One full visit, step by step

This is what happens when a user logs in, uploads a file and syncs it. The sync runs in a background thread, so the page gets its answer right away and then asks for the status every 2 seconds.

```mermaid
sequenceDiagram
    actor Page as Website
    participant API as Our API
    participant Sync as sync(run)<br/>in a thread
    participant Bank as Simulated bank
    participant DB as Database

    Page->>API: POST /api/login (username, password)
    API-->>Page: access token, valid for 1 hour
    Page->>API: GET /api/me
    API-->>Page: the user's bank, such as BANK001

    Page->>API: POST /api/upload (CSV file)
    API->>Bank: POST /bank/upload or /bank/update with X-API-Key
    Bank-->>API: new version and row count
    API-->>Page: the same answer
    Note over Page,Bank: Done twice: credit file and payment plan file

    Page->>API: POST /api/sync
    API->>DB: create SyncRun (RUNNING)
    API->>Sync: start the thread
    API-->>Page: 202, RUNNING

    par In the background
        loop Every page of 1,000 rows, credit first
            Sync->>Bank: GET /bank/data with X-API-Key
            Bank-->>Sync: raw rows as JSON
            Sync->>DB: normalize, validate, save
        end
        Sync->>DB: commit, then save SUCCESS
    and On the page
        loop Every 2 seconds while RUNNING
            Page->>API: GET /api/sync
            API-->>Page: status and issues
        end
    end

    Page->>API: GET data, profiling, charts
    API->>DB: read this bank's rows
    API-->>Page: tables, statistics, charts
```

If the sync fails, the steps are the same, but the run ends as `FAILED` and the page shows the old data. Diagram 2.1 shows that branch.

# Part 2: the rules and their functions

The numbers R1 to R11 are the rules of the task. The table at the end lists them all.

## 2.1 Inside one sync

Everything between "start" and "commit" is one database transaction. So the old rows are deleted first, but they come back if anything goes wrong.

```mermaid
flowchart TD
    start(["sync(run) starts a transaction (R6)"]) --> del["Delete the old rows of this<br/>bank and loan type (R2, R3, R6)"]
    del --> fetch["fetch_pages()<br/>next 1,000 rows (R2, R7)"]
    fetch --> norm["normalize_rows() (R5)"]
    norm --> check["check_loans() or<br/>check_installments() (R4)"]
    check --> ok{"is_valid<br/>so far?"}
    ok -->|"yes"| save["save_rows() (R6)"]
    ok -->|"no: save nothing more,<br/>only keep checking"| more
    save --> more{"More pages?<br/>Credit file first,<br/>then payment plan"}
    more -->|"yes"| fetch
    more -->|"no"| final{"is_valid?"}
    final -->|"yes"| commit["Commit: new data is visible<br/>status = SUCCESS (R6)"]
    final -->|"no: raise SyncError"| rollback["Rollback: old data is kept<br/>status = FAILED (R4, R6)"]
    fetch -.->|"bank error, or version changed"| rollback
    commit --> issues["Save the ValidationIssue rows (R4, R8)"]
    rollback --> issues
    issues --> done(["run.save(): status, counts, versions"])
```

- Any other error, such as a database error, also leads to the rollback.
- The issues are saved **after** the transaction. That is why they are kept even when the data is not.
- Only an `ERROR` rejects the sync. A `WARNING` is saved and shown, but the data is still loaded.
- An empty credit file also fails. Otherwise good data would be replaced with nothing.

The next diagram zooms in on one page of rows. It shows which function calls which.

```mermaid
flowchart LR
    sync["sync(run)"] --> fetch["fetch_pages()<br/>R7"]
    sync --> norm["normalize_rows()<br/>R5"]
    sync --> loans["check_loans()<br/>R4"]
    sync --> inst["check_installments()<br/>R4"]
    sync --> save["save_rows()<br/>R6"]

    fetch --> key["get_api_key()<br/>R2"]
    fetch -->|"HTTP"| view["Bank's DataView<br/>R1, R2"]
    norm --> rust["Rust: normalize_rows(),<br/>normalize()<br/>R5"]
    loans --> fields["_check_fields()<br/>R4, one value at a time"]
    inst --> fields
    inst --> cross["_check_against_loan()<br/>R4, cross-file"]
    fields --> issue["add_issue()<br/>R4"]
    cross --> issue
```

`check_loans()` and `check_installments()` also call `add_issue()` themselves, for example when a loan is repeated. Those arrows are left out to keep the diagram small.

## 2.2 The bank's upload and update (R1)

Both endpoints use the same function, `save_file()`. The only difference is `is_update`: an upload replaces everything, an update replaces or adds single rows.

```mermaid
flowchart TD
    up(["POST /bank/upload<br/>UploadView"]) --> key["get_bank(): X-API-Key<br/>decides the bank (R2)"]
    upd(["POST /bank/update<br/>UpdateView"]) --> key
    key -->|"wrong key"| e401["401"]
    key --> save["save_file(): check the fields<br/>and the header (R1, R3)"]
    save -->|"UploadError"| e400["400, old data stays"]
    save --> kind{"is_update?"}
    kind -->|"no"| del["Delete all rows<br/>of this dataset"]
    kind -->|"yes"| old["remove_old_versions():<br/>delete rows with the same key"]
    del --> ins["bulk_create(),<br/>5,000 rows at a time (R7)"]
    old --> ins
    ins --> ver["version + 1"]
    ver --> ok(["200 with version and row count"])
```

An update works batch by batch: it removes the old versions of 5,000 rows, saves those rows, then takes the next batch. It is refused with a 400 if nothing was uploaded yet, or if the columns differ. The website only offers the upload. The update is called directly, for example with curl.

## 2.3 A request to our API (R9)

Every request is checked twice: first who you are (the token), then which bank you belong to. `GET /api/data` is the example here.

```mermaid
flowchart TD
    req(["GET /api/data?tenant_id=BANK001"]) --> jwt{"JWTAuthentication:<br/>valid token?"}
    jwt -->|"no"| e401["401"]
    jwt -->|"yes"| tenant{"check_tenant():<br/>is it the user's own bank?"}
    tenant -->|"no"| e403["403"]
    tenant -->|"yes"| params{"Other values<br/>correct?"}
    params -->|"no"| e400["400"]
    params -->|"yes"| query["Query filtered by<br/>tenant_id and loan_type (R2, R3)"]
    query --> ok(["200 with up to 100 rows"])
```

The token check is in `config/settings.py` and applies to every endpoint by default. Only `/api/login` and `/api/health` are open. `/api/me` needs a token but has no `tenant_id` to check: it only returns the user's own bank. The bank's endpoints under `/bank/` use the `X-API-Key` instead.

## 2.4 How auto_sync decides

Every 60 seconds, `auto_sync` looks at each bank and each loan type. It compares the bank's version numbers with those saved in the latest run.

```mermaid
flowchart TD
    tick(["Every 60 seconds, for each<br/>bank and loan type"]) --> ver["get_bank_version()<br/>credit and payment plan"]
    ver -->|"a file is missing, or<br/>the bank can't be reached"| skip["Do nothing,<br/>try again next time"]
    ver --> first{"Synced before?"}
    first -->|"no"| go["Create a SyncRun<br/>and call sync(run)"]
    first -->|"yes"| running{"Still RUNNING, started<br/>less than 10 minutes ago?"}
    running -->|"yes"| skip
    running -->|"no"| same{"Same versions as<br/>the latest run?"}
    same -->|"yes"| skip
    same -->|"no"| go
```

If the validation failed, the versions are still saved in the run. So bad data is not synced again until the bank sends something new. If the sync stopped before a file was read to its end, that version is empty, so `auto_sync` tries again.

## 2.5 All rules in one table

| Rule | What it asks | File | Functions and classes |
|---|---|---|---|
| **R1** Simulated bank | Upload a CSV, update data, return data as JSON | `external_bank/views.py`<br>`external_bank/services.py`<br>`external_bank/models.py` | `UploadView`, `UpdateView`, `DataView`<br>`save_file`, `remove_old_versions`, `make_key`<br>`BankDataset`, `BankRecord` |
| **R2** Multi-tenant | BANK001, BANK002 and BANK003 never see each other's data | Several places, see below | `get_bank`, `get_api_key`, `check_tenant`, `Tenant`, `TenantUser` |
| **R3** Two loan types | RETAIL and COMMERCIAL, kept apart | Several places, see below | `LoanType`, `LOAN_TYPES`, `RETAIL_ONLY`, `COMMERCIAL_ONLY` |
| **R4** Validation | Field-level: required, types, ranges. Cross-file: payments belong to real loans | `adapter/validators.py`<br>`adapter/models.py` | `Validator`: `check_loans`, `check_installments`, `_check_fields`, `_check_against_loan`, `add_issue`, `is_valid`<br>`ValidationIssue` |
| **R5** Normalization | One format for dates, rates and categories | `rust_core/src/normalize.rs`<br>`rust_core/src/lib.rs`<br>`adapter/normalizers.py` | `normalize`, `parse_date`, `parse_rate`, `parse_amount`, `parse_loan_status`, `parse_installment_status`, `parse_customer_type`, `parse_yes_no`, `simplify`<br>`normalize_rows`<br>`normalize_rows` (calls Rust) |
| **R6** Warehouse | Latest data only, replace, atomic, old data kept on failure | `adapter/sync.py`<br>`adapter/models.py` | `sync` (with `transaction.atomic`), `save_rows`<br>`Loan`, `Installment`, `SyncRun` |
| **R7** Large files | Up to 200MB with little memory | Several places, see below | `save_file`, `MultipartEncoder`, `fetch_pages`, `save_rows`, `LoanInfo` |
| **R8** Website | Upload, start a sync, tables and charts, validation errors | `frontend/index.html`<br>`api/views.py`<br>`adapter/charts.py` | `uploadFile`, `startSync`, `showSync`, `showIssues`, `showData`, `showStatistics`, `showCharts`<br>`UploadView`, `ChartsView`<br>`get_charts` |
| **R9** Login | Every request authenticated, own bank only | `config/settings.py`<br>`api/urls.py`<br>`api/tenants.py`<br>`api/models.py` | `JWTAuthentication`, `IsAuthenticated`<br>`TokenObtainPairView`<br>`check_tenant`<br>`TenantUser` |
| **R10** Profiling | min, max, avg, stddev, unique, most frequent, missing % | `adapter/profiling.py`<br>`api/views.py`<br>`frontend/index.html` | `profile`, `profile_column`<br>`ProfilingView`<br>`showStatistics` |
| **R11** REST API | `POST /api/sync`, `GET /api/data`, `GET /api/profiling` | `api/urls.py`<br>`api/views.py` | `urlpatterns`<br>`SyncView`, `DataView`, `ProfilingView` |
| **No number** Automatic check | Check regularly for new data and sync it | `adapter/management/commands/auto_sync.py` | `Command`: `sync_if_new`; `has_new_data`, `get_bank_version` |

`UploadView` and `DataView` exist twice. The ones in `external_bank/views.py` belong to the bank, the ones in `api/views.py` to our API.

### Rules that live in several places

**R2, multi-tenant**

- At the bank: `get_bank` reads the API key, and the key alone decides whose data is used.
- In the adapter: `get_api_key` picks the key of the bank being synced. `sync` deletes and saves only that bank's rows.
- In our API: `check_tenant` compares the requested bank with the user's bank. The queries then filter by `tenant_id`.
- In the database: every loan, installment and run has a `tenant_id` column. A migration adds the three banks.

**R3, loan types**

- At the bank: each `BankDataset` belongs to one loan type. `save_file` refuses other values.
- In the adapter: `Loan` and `Installment` have a `loan_type` column. `sync` replaces only one loan type.
- In Rust: `CREDIT_COLUMNS` lists the columns of both types. Columns missing from a file become empty.
- In the statistics: `RETAIL_ONLY` and `COMMERCIAL_ONLY` hide columns that the other type doesn't have.

**R7, large files**

- Passing the file on: `MultipartEncoder` in `UploadView` sends the file in small pieces.
- Reading the CSV: `save_file` reads row by row and saves 5,000 rows at a time.
- Syncing: the bank's `DataView` returns 1,000 rows at a time, and `fetch_pages` holds one page at a time.
- Validating: `Validator` keeps only a small `LoanInfo` per loan, never the full rows. It stores at most 1,000 issues per severity and file, and only counts the rest.
- Reading back: our `DataView` returns 100 rows at a time. PostgreSQL calculates the statistics and charts.
- `reset_queries` clears the list of queries that Django keeps in debug mode.
