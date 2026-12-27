# Financial Data Integration Adapter
## Layout

- `external_bank/`: simulated bank web service
- `adapter/`: fetch, normalize, validate, store
- `api/`: REST API
- `rust_core/`: Rust module for the per-row work, called from Python
- `tests/`: tests
- `tests/files/`: small CSV files for testing manually, see `docs/testing.md`

## Multi-tenant design

`Loan` (`credit` için) ve `Installment` (`payment_plan` için) olmak üzere iki farklı tablo bulunuyor ve tüm bankalar bu tabloları paylaşıyor.

Her satırda `tenant_id` (`BANK001`, `BANK002`, `BANK003`) ve `loan_type` (`COMMERCIAL`, `RETAIL`) sütunları var. Bu şekilde banka başına yeni bir tablo açılmasına gerek kalmıyor.
Her banka için ayrı tablo, schema veya veritabanı daha güçlü bir ayrım sağlardı, ama tablolardaki her değişikliği her banka için tekrarlamak gerekirdi.

Her kullanıcı tek bir bankaya ait. Başka bir bankanın verisini isterse, API `403` döndürüyor. Testler bunu, banka verisi kullanan her endpoint için kontrol ediyor.

## Kurulum

Gereksinimler: Python 3.12, Rust toolchain ve PostgreSQL.

Önce veritabanını ve kullanıcısını oluşturun (kullanıcı adı, şifre ve veritabanı adı: `teamsec`):

```bash
psql -d postgres -c "CREATE USER teamsec WITH PASSWORD 'teamsec' CREATEDB" -c "CREATE DATABASE teamsec OWNER teamsec"
```

`CREATEDB` izni testler için gerekli: `pytest` her çalıştığında geçici bir veritabanı oluşturup siliyor.

Sonra projeyi kurup server'ı başlatın:

```bash
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/pip install ./rust_core      # rerun after changing Rust code
.venv/bin/python manage.py migrate
.venv/bin/python manage.py runserver
```

Check it at http://localhost:8000/api/health.

Yeni veriyi her dakika kontrol edip otomatik sync yapmak için, ayrı bir terminalde:

```bash
.venv/bin/python manage.py auto_sync
```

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

PostgreSQL has to be running.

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

## API kullanım örnekleri

Komutlar proje klasöründen, server çalışırken denenebilir. `loan_type`: `RETAIL` veya `COMMERCIAL`, `file_kind`: `credit` veya `payment_plan`.

### 1. Banka: CSV yükleme

Banka `X-API-Key` ile tanınıyor (`bank001-secret`, `bank002-secret`, `bank003-secret`). Sync için iki dosya da gerekli.

```bash
curl -H "X-API-Key: bank001-secret" -F loan_type=RETAIL -F file_kind=credit \
     -F "file=@tests/files/bank001_retail_credit.csv" http://localhost:8000/bank/upload

curl -H "X-API-Key: bank001-secret" -F loan_type=RETAIL -F file_kind=payment_plan \
     -F "file=@tests/files/bank001_retail_payment_plan.csv" http://localhost:8000/bank/upload
```

`/bank/upload` eski veriyi tamamen değiştiriyor. `/bank/update` aynı alanlarla çalışıyor, ama sadece dosyadaki satırları güncelliyor veya ekliyor.

Bankadaki ham veri, JSON olarak:

```bash
curl -H "X-API-Key: bank001-secret" "http://localhost:8000/bank/data?loan_type=RETAIL&file_kind=credit"
```

### 2. Login

Önce bir kullanıcı gerekli: `.venv/bin/python manage.py createsuperuser` ile admin oluşturun, http://localhost:8000/admin/ adresinde **Users** altında `bank001` kullanıcısını ekleyin ve **Tenant users** altında `BANK001`'e bağlayın.

```bash
curl -d username=bank001 -d "password=<password>" http://localhost:8000/api/login
```

Cevaptaki `access` değeri token, 1 saat geçerli. Aşağıdaki komutlar için:

```bash
TOKEN="<access>"
```

### 3. Sync başlatma: `POST /api/sync`

```bash
curl -H "Authorization: Bearer $TOKEN" -d tenant_id=BANK001 -d loan_type=RETAIL http://localhost:8000/api/sync
```

Sync arka planda çalışıyor, cevap hemen geliyor (`202`). Sonucu görmek için:

```bash
curl -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/sync?tenant_id=BANK001&loan_type=RETAIL"
```

`status`: `RUNNING`, `SUCCESS` veya `FAILED`. Validation hataları `issues` içinde.

### 4. Veriyi okuma: `GET /api/data`

```bash
curl -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/data?tenant_id=BANK001&loan_type=RETAIL"
```

Her sayfada 100 satır var. Sonraki sayfa için `&after=<next>`, taksitler için `&file_kind=payment_plan` ekleyin.

### 5. İstatistikler: `GET /api/profiling`

```bash
curl -H "Authorization: Bearer $TOKEN" "http://localhost:8000/api/profiling?tenant_id=BANK001&loan_type=RETAIL"
```
