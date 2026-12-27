# How to test the app by hand
Upload a small file from `tests/files/` (5 rows or fewer), and compare the result with this page. The data in the files is invented.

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

**How to upload and sync.** Every step below gives you a loans file, an installments file, or both. On http://localhost:8000:
1. Choose Retail or Commercial at the top.
2. For a loans file (its name ends in `_credit.csv`): choose *Loans (credit)* and *Replace all rows*, pick the file, and click **Upload**.
3. For an installments file (its name ends in `_payment_plan.csv`): choose *Installments (payment plan)* and *Replace all rows*, pick the file, and click **Upload**.
4. When everything is uploaded, click **Sync now**.

**Before you start:** if `auto_sync` is running in a terminal, stop it with Ctrl+C. It normally runs next to the server and syncs new files by itself. Here, it could sync your files before you click **Sync now**, and the results could differ from this page. You will start it yourself in section 4.

## 2. The four scenarios

Do these in order.

**Step 1. Give BANK001 retail loans.** Log in as `bank001` and choose Retail.
- Upload `bank001_retail_credit.csv` as loans and `bank001_retail_payment_plan.csv` as installments, then sync.
- You should see "Success: 2 loans and 2 installments."

**Step 2. Give BANK002 retail loans.** Log out, log in as `bank002` and choose Retail.
- Upload `bank002_retail_credit.csv` as loans and `bank002_retail_payment_plan.csv` as installments, then sync.
- You should see "Success: 5 loans and 5 installments." The table has **only loans starting with `B2_`**, none from BANK001.

**Step 3. Give BANK001 commercial loans.** Log in as `bank001` again and choose Commercial.
- Upload `bank001_commercial_credit.csv` as loans and `bank001_commercial_payment_plan.csv` as installments, then sync.
- You should see "Success: 3 loans and 3 installments."

**Step 4. Check that BANK001's retail loans didn't change.** Stay logged in as `bank001` and switch to Retail. Don't upload anything.
- The table **still has 2 loans**, both starting with `B1_RETAIL`.

**Step 5. Replace BANK001's retail loans.** Stay in Retail.
- Upload `bank001_retail_new_credit.csv` as loans and `bank001_retail_new_payment_plan.csv` as installments, then sync.
- You should see "Success: 4 loans and 4 installments." The table has **4 loans, not 6**: the 2 old ones are gone.

**Step 6. Send a broken file.** Stay in Retail.
- Upload `broken_date_credit.csv` as loans, then sync. There is no installments file in this step.
- You should see "Failed: validation failed. The old data was kept." The table **still has the 4 loans** from step 5.

What this shows:
- Banks are separate: steps 2 and 4
- Retail and commercial are separate: steps 3 and 4
- New data replaces old data: step 5
- Invalid data keeps the old data: step 6

## 3. Validation

Continue as `bank001` in Retail. Each broken file has exactly one mistake, so you should see one error.

| Upload, then sync | The mistake | The error |
|---|---|---|
| `broken_date_credit.csv` as Loans | Row 3 has the date `20251345` | `loan_start_date`: this day does not exist |
| `missing_amount_credit.csv` as Loans | Row 3 has no amount | `original_loan_amount`: required value is missing |
| `bank001_retail_new_credit.csv` as Loans, **and** `unknown_loan_payment_plan.csv` as Installments | Row 3 belongs to `B1_UNKNOWN` | `loan_account_number`: no such loan in the credit file |

## 4. The other rules

**Normalization (R5).** Open `bank002_retail_credit.csv`: the five loans have the same values, written in different ways. On the website, as `bank002`, all five look the same:

| Column | In the file | On the website |
|---|---|---|
| `loan_start_date` | `20250115`, `2025-01-15`, `15.01.2025`, `15/01/2025` | `2025-01-15` |
| `original_loan_amount` | `6000`, `6000.00`, `6.000,00`, `6,000.00`, `6000,00` | `6000` |
| `nominal_interest_rate` | `45`, `45%`, `%45`, `0.45`, `4500 bps` | `0.45` |
| `loan_status_code` | `K`, `Kapalı`, `KAPALI`, `Paid`, `Closed` | `CLOSED` |

**Bank update (R1).** An update keeps the rows that are already at the bank. The file has 2 rows: a new amount for `B2_RETAIL_1`, and a new loan `B2_RETAIL_6`. Log in as `bank002` and choose Retail.
1. Next to *Loans (credit)*, choose *Update or add rows* instead of *Replace all rows*.
2. Pick `bank002_retail_update_credit.csv` and click **Upload**. You should see "The bank now has 6 rows".
3. Look at the table: it still shows 5 loans, because only a sync changes the warehouse (R6).
4. Click **Sync now**. Now there are 6 loans, and `B2_RETAIL_1` has the amount 99999.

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
