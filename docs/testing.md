# How to test the app by hand

Upload a small file from `tests/files/` (5 rows or fewer), and compare the result with this page. The data in the files is invented.

**Note:** an upload replaces the data that is there: here, BANK001's retail and commercial data and BANK002's retail data. To get the full samples back, upload the four sample files again.

## 1. Setup

Start the server, from the project folder:
```bash
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Create an admin in a second terminal (skip this if you have one):
```bash
.venv/bin/python manage.py createsuperuser
```

Then, at http://localhost:8000/admin/:
1. Under **Users**, add `bank001` and `bank002`, each with a password.
2. Under **Tenant users**, link `bank001` to BANK001, and `bank002` to BANK002.

**"Load X"** below means, on http://localhost:8000: upload `X_credit.csv` as *Loans (credit)* and `X_payment_plan.csv` as *Installments (payment plan)*, then click **Sync now**.

Keep `auto_sync` off until section 4.

## 2. The four scenarios

Do these in order.

| # | Log in as | Loan type | Do this | You should see |
|---|---|---|---|---|
| 1 | `bank001` | Retail | Load `bank001_retail` | Success: 2 loans and 2 installments |
| 2 | `bank002` | Retail | Load `bank002_retail` | Success: 5 loans and 5 installments. **Only `B2_` loans in the table** |
| 3 | `bank001` | Commercial | Load `bank001_commercial` | Success: 3 loans and 3 installments |
| 4 | `bank001` | Retail | Only look | **Still 2 rows**, all starting with `B1_RETAIL` |
| 5 | `bank001` | Retail | Load `bank001_retail_new` | **4 rows, not 6** |
| 6 | `bank001` | Retail | Upload `broken_date_credit.csv` as Loans, then sync | **Failed. The old data was kept**, still 4 rows |

- Banks are separate: steps 2 and 4
- Retail and commercial are separate: steps 3 and 4
- New data replaces old data: step 5
- Invalid data keeps the old data: step 6

## 3. Validation

Continue as `bank001` in Retail. Each broken file has exactly one mistake, so you should see one error. Row 3 is line 4 of the file, because line 1 holds the column names. After every step, there are still 4 rows.

| Upload, then sync | The mistake | The error |
|---|---|---|
| `broken_date_credit.csv` as Loans (step 6 above) | Row 3 has the date `20251345` | `loan_start_date`: this day does not exist |
| `missing_amount_credit.csv` as Loans | Row 3 has no amount | `original_loan_amount`: required value is missing |
| `bank001_retail_new_credit.csv` as Loans, **and** `unknown_loan_payment_plan.csv` as Installments | Row 3 belongs to `B1_UNKNOWN` | `loan_account_number`: no such loan in the credit file |
| `bank001_retail_new_payment_plan.csv` as Installments | None | Success: 4 loans and 4 installments |

## 4. The other rules

**Normalization (R5).** Open `bank002_retail_credit.csv`: the five loans have the same values, written in different ways. On the website, as `bank002`, all five look the same:

| Column | In the file | On the website |
|---|---|---|
| `loan_start_date` | `20250115`, `2025-01-15`, `15.01.2025`, `15/01/2025` | `2025-01-15` |
| `original_loan_amount` | `6000`, `6000.00`, `6.000,00`, `6,000.00`, `6000,00` | `6000` |
| `nominal_interest_rate` | `45`, `45%`, `%45`, `0.45`, `4500 bps` | `0.45` |
| `loan_status_code` | `K`, `Kapalı`, `KAPALI`, `Paid`, `Closed` | `CLOSED` |

**Bank update (R1).** This changes the amount of `B2_RETAIL_1` to 99999 and adds `B2_RETAIL_6`:
```bash
curl -H "X-API-Key: bank002-secret" -F loan_type=RETAIL -F file_kind=credit -F "file=@tests/files/bank002_retail_update_credit.csv" http://localhost:8000/bank/update
```
The answer says `"row_count":6`. The website still shows 5 loans, because only a sync changes the warehouse (R6). As `bank002`, click **Sync now**: now there are 6 loans.

**Login (R9).** Without a token, the answer ends with `401`:
```bash
curl -w ' %{http_code}\n' "http://localhost:8000/api/data?tenant_id=BANK001&loan_type=RETAIL"
```
With `bank001`'s token (put in the password), asking for BANK002 ends with `403`:
```bash
TOKEN=$(curl -s -d username=bank001 --data-urlencode "password=YOUR_PASSWORD" http://localhost:8000/api/login | sed 's/.*"access":"\([^"]*\)".*/\1/')
curl -w ' %{http_code}\n' -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/data?tenant_id=BANK002&loan_type=RETAIL"
```

**Statistics (R10).** As `bank001` in Retail, `original_loan_amount` has min 6,000, max 24,000 and average 15,000.

**Automatic sync.** Run this in its own terminal, and wait until it is quiet:
```bash
.venv/bin/python manage.py auto_sync
```
Upload `bank001_retail_credit.csv` and `bank001_retail_payment_plan.csv` as `bank001`, but don't click Sync now. Within about a minute, the terminal shows `BANK001 RETAIL: SUCCESS`. If it checks between your two uploads, it first shows `FAILED`. That is normal: the two files don't match yet. Stop it with Ctrl+C.

**Large files (R7).** See "Large files" in `README.md`.

## 5. Common problems

- **"Please log in." or "Token is expired":** a login lasts one hour. Log in again.
- **"No data yet.":** check the loan type at the top, upload both files, and click Sync now.
- **"That port is already in use.":** the server is already running in another terminal.
