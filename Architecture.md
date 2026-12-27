# Sistem Dizaynı

```mermaid
flowchart TD
    web["Website<br/>frontend/"] <-->|"JWT token"| api["REST API<br/>api/"]
    api -->|"CSV yükle"| bank["Simüle banka<br/>external_bank/<br/>ham veri"]
    api -->|"sync başlat"| adapter
    auto(["auto_sync<br/>her dakika kontrol"]) -->|"yeni veri varsa"| adapter
    bank -->|"HTTP ile ham veri"| adapter["Adapter (adapter/)<br/>1. Veriyi çek<br/>2. Normalize et (Rust)<br/>3. Doğrula (Python)"]
    adapter --> check{"Hata var mı?"}
    check -->|"hayır"| wh[("Warehouse<br/>yeni veri eskisinin yerine geçer")]
    check -->|"evet"| old["Eski veri kalır,<br/>hatalar kaydedilir"]
```

API, website'te gösterilen verileri, istatistikleri ve hataları warehouse veritabanından okur.

## Parçalar

| Parça | Görevi |
|---|---|
| `external_bank/` | Bankanın kendi sistemi. CSV'yi yüklendiği gibi, ham haliyle saklar |
| `adapter/` | Veriyi bankadan HTTP ile çeker, temizler, doğrular ve warehouse'a yazar |
| `rust_core/` | Tarih, tutar, oran ve kategorileri tek bir formata çevirir |
| `api/` | Login, sync, veri ve istatistik endpoint'leri |
| `frontend/` | CSV yükleme, sync başlatma, tablolar, grafikler ve hatalar |

Hepsi tek bir PostgreSQL veritabanı kullanır.

## Kararlar

- **Ortak tablolar:** Tüm bankalar aynı tabloları paylaşır, her satırda `tenant_id` ve `loan_type` vardır. API her istekte kullanıcının kendi bankasını istediğini kontrol eder.
- **Rust sadece normalizasyonda:** Her değer için tekrarlanan, veritabanı gerektirmeyen bir iş. Doğrulama kuralları daha sık değişebileceği için Python'da.
- **Bir hata tüm sync'i durdurur:** Hatalı satırları atlamak toplamları fark edilmeden yanlış yapardı. Şüpheli ama kullanılabilir değerler sadece uyarı verir.
- **Tek transaction:** Eski veriyi silme ve yenisini yazma birlikte olur. Bir şey ters giderse eski veri aynen kalır.
- **Büyük dosyalar parça parça işlenir:** 204MB'lık bir dosyada yükleme yaklaşık 210MB, sync yaklaşık 180MB bellek kullandı.
