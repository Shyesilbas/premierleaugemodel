# Premier League Model App

Çok ligli bir futbol analiz platformu. Python 3.12 ile yazılmış bir veri, özellik ve model hattı ile bir FastAPI servisi var; arayüz React 19, Vite ve Tailwind ile yazıldı.

- **Premier League:** maç öncesi tahmin modelleri, model denetim sayfası ve ileriye dönük tahmin kaydı (paper trading).
- **Bundesliga, La Liga, Serie A, Ligue 1:** maç öncesi 1X2, gol ve sayım modelleri (PL ile aynı protokol ve kapılar; ayrıntı: [docs/reports/models/national_league_models.md](docs/reports/models/national_league_models.md)). Fikstür, puan durumu, maç detayı, takım ve oyuncu profilleri, teknik direktör geçmişi, taktik profil, transferler ve Transfermarkt piyasa değerleri PL ile aynı ortak kodla sunulur.
- **Ligue 1:** yalnızca veri (model henüz yok): fikstür, puan durumu, maç detayı (LFP Opta sayımları, 2024/25'ten xG), takım ve oyuncu profilleri ve Transfermarkt piyasa değerleri diğer liglerle aynı ortak kodla sunulur.
- **Şampiyonlar Ligi ve Avrupa Ligi:** yalnızca veri, model yok.

**Canlı demo:** [shyesilbas.github.io/premierleaugemodel](https://shyesilbas.github.io/premierleaugemodel/). Bu, API'nin statik bir kopyasıdır ve GitHub Actions ile güncellenir (bkz. [Canlı demo](#canlı-demo-github-pages)).

Güncel veri sayıları, model metrikleri ve bilinen sınırlar tek yerde tutulur: [docs/project_status.md](docs/project_status.md).

---

## İçindekiler

1. [Kapsam](#kapsam)
2. [Kurulum](#kurulum)
3. [Çalıştırma](#çalıştırma)
4. [Veri ve senkronizasyon](#veri-ve-senkronizasyon)
5. [Modeller (yalnızca Premier League)](#modeller-yalnızca-premier-league)
6. [İleriye dönük ölçüm (paper trading)](#ileriye-dönük-ölçüm-paper-trading)
7. [Değerlendirme ilkeleri](#değerlendirme-ilkeleri)
8. [Canlı demo (GitHub Pages)](#canlı-demo-github-pages)
9. [Test ve doğrulama](#test-ve-doğrulama)
10. [Proje yapısı ve dokümantasyon](#proje-yapısı-ve-dokümantasyon)

---

## Kapsam

Bütün turnuvalar tek bir yapılandırma dosyasında tanımlıdır: [config/competitions.yaml](config/competitions.yaml). Puan tablosu bölgeleri (Şampiyonlar Ligi, küme düşme vb.) de buradan okunur.

| Turnuva | Anahtar | `competition_id` | Sezonlar | Model | Ana kaynaklar |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Premier League | `premier_league` | 39 | 2019/20–2026/27 | Var | PulseLive (Opta), TheStatsAPI (xG, oran), Transfermarkt |
| Bundesliga | `bundesliga` | 78 | 2019/20–2026/27 | Yok | DFL açık akışı, ESPN, Transfermarkt |
| La Liga | `la_liga` | 140 | 2019/20–2026/27 | Yok | laliga.com, ESPN, Transfermarkt |
| Serie A | `serie_a` | 135 | 2019/20–2026/27 | Yok | Lega Serie A API, ESPN, Transfermarkt |
| Ligue 1 | `ligue_1` | 61 | 2019/20–2026/27 | Var | LFP API (ligue1.com), ESPN, Transfermarkt |
| Şampiyonlar Ligi | `champions_league` | 2 | 2022/23–2026/27 | Yok | UEFA açık API, TheStatsAPI |
| Avrupa Ligi | `europa_league` | 3 | 2022/23–2026/27 | Yok | UEFA açık API, TheStatsAPI |

Kaynakların ayrıntısı: [docs/data_sources.md](docs/data_sources.md).

**Sadece Premier League'de olan özellikler:**

- Tahmin ve model denetim sayfaları. Diğer turnuvalarda `/api/predict` 404 döner.
- Takım profilindeki skor durumu sekmesi. Bu sekme dakika dakika şut ve korner olaylarına ihtiyaç duyar; diğer liglerin kayıtlı akışlarında bu olaylar yok.

Arayüz bu farkları turnuva yetenek bayraklarıyla (`hasModel`, `hasAudit`, `hasTeamProfile`, `hasScoreStates`) yönetir; ayrıntı için [frontend/src/context/README.md](frontend/src/context/README.md).

---

## Kurulum

### Gereksinimler

- Python 3.12
- Node.js `^20.19.0` veya `>=22.12.0` (Vite 8 bu sürümleri ister)
- macOS, Linux veya WSL
- İsteğe bağlı: veri paketini indirmek için `gh` (GitHub CLI)

### 1. Depoyu klonlayın

```bash
git clone https://github.com/Shyesilbas/premierleaugemodel.git
```

```bash
cd premierleaugemodel
```

### 2. Python ortamını kurun

```bash
python3 -m venv .venv && source .venv/bin/activate
```

```bash
pip install -r requirements.txt -r requirements-dev.txt
```

### 3. Frontend bağımlılıklarını kurun

```bash
cd frontend && npm install && cd ..
```

### 4. Veriyi indirin

Veri dosyaları git'te tutulmaz: `data/football.db`, Parquet dosyaları ve ham maç önbelleği yeniden üretilebilir oldukları için `.gitignore`'dadır. Git'te yalnızca üretim modelleri (`models/production/premier_league/`), donmuş tahmin kaydı (`1x2_forecast_log.jsonl`) ve `manager_changes.json` vardır.

En hızlı yol, canlı demonun kullandığı veri paketini `demo-data` sürümünden indirmektir. Paket `data/football.db` ve `data/competitions/` klasörlerini içerir:

```bash
gh release download demo-data -p data-lake.tar.gz && tar -xzf data-lake.tar.gz && rm data-lake.tar.gz
```

Paketteki kopyalar eski olabilir. Git'te tutulan iki dosyanın güncel halini geri almak için:

```bash
git checkout -- data/competitions/premier_league/processed/1x2_forecast_log.jsonl data/competitions/premier_league/processed/manager_changes.json
```

Veriyi sıfırdan çekmek de mümkün; komutlar [Veri ve senkronizasyon](#veri-ve-senkronizasyon) bölümünde.

### 5. Ortam değişkenleri (isteğe bağlı)

Arayüzü yerelde açmak için hiçbiri gerekmez. Yalnızca ilgili işi yapacaksanız tanımlayın:

| Değişken | Ne için |
| :--- | :--- |
| `THESTATSAPI_API_KEY` | PL, UCL ve UEL için xG, oran ve oyuncu verisi |
| `API_FOOTBALL_KEY`, `RAPIDAPI_KEY` | Yedek kaynaklar |
| `PLM_ADMIN_TOKEN` | API'deki yönetici uçları (senkron tetikleme) |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | Senkron bildirimleri |
| `PLM_DATA_DIR`, `PLM_MODELS_DIR`, `PLM_MODELS_ROOT`, `PLM_REPORTS_DIR` | Deneyleri üretim dosyalarından ayrı bir klasörde çalıştırmak |
| `PLM_SEASON` | Varsayılan sezonu değiştirmek |
| `PLM_CORS_ORIGINS` | API'ye izin verilen ek arayüz adresleri |

Anahtarları hiçbir zaman depoya yazmayın.

---

## Çalıştırma

Backend ve frontend'i birlikte başlatmak için:

```bash
python3 start.py
```

`./start.sh` aynı işi yapar. Başlatıcı şunları yapar:

- Bu projenin 8000 ve 5173 portlarında kalmış eski süreçlerini kapatır. Başka bir programın tuttuğu portu yalnızca `--force` ile kapatır.
- `git pull --ff-only` ile güncellemeleri çeker ve oynanmayı bekleyen maçları arka planda yeniler. `--no-sync` ikisini de atlar.
- `--dev` ile canlı yenileme açılır (`uvicorn --reload` ve `vite dev`).
- `Ctrl+C` iki servisi birlikte kapatır.

Erişim adresleri:

- Arayüz: http://localhost:5173
- API: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs

Servisleri ayrı terminallerde çalıştırmak için:

```bash
uvicorn src.api.server:app --reload --host 127.0.0.1 --port 8000
```

```bash
cd frontend && npm run dev
```

API uçlarının listesi: [src/api/README.md](src/api/README.md).

---

## Veri ve senkronizasyon

Bütün turnuvalar aynı SQLite veritabanını paylaşır: `data/football.db`. Her satır kendi turnuvasının `competition_id` değerini taşır. Turnuvaya özel ham ve işlenmiş dosyalar `data/competitions/<anahtar>/` altında durur.

Sık kullanılan komutlar:

| İş | Komut |
| :--- | :--- |
| PL sezonunu senkronla | `python3 -m src.ingest.sync_season_data --season-name 2026_27 --season-id <id>` |
| PL maç öncesi kadrolar | `python3 -m src.ingest.sync_prematch_lineups --season 2026_27 --hours-ahead 2` |
| UCL veya UEL | `python3 -m src.ingest.sync_competition --competition champions_league --season 2026_27` |
| Bundesliga | `python3 -m src.ingest.sync_bundesliga_match_data --workers 4` |
| La Liga | `python3 -m src.ingest.sync_laliga_match_data --workers 4` |
| Serie A | `python3 -m src.ingest.sync_seriea_match_data --workers 4` |
| Ligue 1 | `python3 -m src.ingest.sync_ligue1_match_data --workers 4` |
| Lig piyasa değerleri | `python3 -m src.ingest.fetch_transfermarkt_league --competition <anahtar> --skip-history` |
| Lig piyasa değeri geçmişleri | `python3 -m src.ingest.fetch_transfermarkt_league --competition <anahtar> --history-workers 10` |
| Türetilmiş PL tablolarını yeniden kur | `python3 -m src.pipeline.rebuild` |

Bütün araçların listesi `python3 -m src.ingest` komutuyla görülür; her aracın `--help` çıktısı vardır. Tam referans: [docs/scripts_reference.md](docs/scripts_reference.md).

Uyarılar:

- Ham dosyalar bir kez indirildikten sonra tekrar indirilmez; senkronlar yalnızca eksikleri çeker.
- Bütün Transfermarkt verisi (PL ve lig değerleri, değer geçmişleri, transferler) doğrudan transfermarkt.com'dan çekilir; geçmişler sitenin `ceapi` ucundan (`fetch_transfermarkt_league --history-workers 10`: 10 paralel istekte 429 görülmedi).
- Veritabanına dosya olarak bakmayın; `sqlite3 data/football.db "SELECT ... LIMIT 5;"` kullanın.

---

## Modeller (yalnızca Premier League)

Üretim modelleri `models/production/premier_league/` klasöründedir. Model mimarileri ve güncel metrikler [docs/project_status.md](docs/project_status.md) dosyasında ve model raporlarında tutulur; buradaki tablo yalnızca özet içindir.

| Model | Kısa tanım | Rapor |
| :--- | :--- | :--- |
| Gol (skor matrisi) | Bağımsız Poisson ve Dixon-Coles ile 13x13 skor matrisi, 60 özellik. 1X2 olasılıklarına hizalanır; 1,5, 2,5 ve 3,5 üst ile karşılıklı gol olasılıkları kalibre edilir. | [goals_model.md](docs/reports/models/goals_model.md) |
| 1X2 maç sonucu | 74 özellikli çok terimli lojistik regresyon ve OOF sıcaklık/bias kalibrasyonu | [outcome_1x2_model.md](docs/reports/models/outcome_1x2_model.md) |
| Sayım modelleri | Ofsayt, kart ve şut özellikli modellerle çalışır (taç modeli yok). Korner ve kurtarış eğitim ortalamasını (`training_mean`) kullanır. | [docs/reports/models/](docs/reports/models/) |

Bir sayım modeli, hem çapraz doğrulama kapısını hem de kronolojik dış sezon kapısını geçerse özellikli modele alınır. Geçemezse eğitim ortalaması kullanılır ve API `model_skill: "baseline"` döner.

Modelleri yeniden eğitmek için:

```bash
python3 run_full_pipeline.py
```

- Hat yerel önbellekten çalışır ve dışarıdan veri çekmez.
- Aşamaları sırasıyla `rebuild`, `audits`, `counts`, `outcome` ve `goals`'tur.
- Eğitimden sonra yeni modellerin yüklenmesi için API'yi yeniden başlatın.
- Deneylerde `models/production/` klasörünün üzerine yazmayın; `PLM_*` değişkenleriyle ayrı bir klasörde çalışın.

---

## İleriye dönük ölçüm (paper trading)

Kilitli 2026/27 sezonunda modelin piyasaya karşı başarısı ileriye dönük olarak ölçülür.

Önümüzdeki 14 günün tahminlerini dondurmak için:

```bash
python3 -m src.analytics.prospective_1x2_benchmark snapshot --horizon-days 14
```

Sonuçlanan maçları puanlamak için:

```bash
python3 -m src.analytics.prospective_1x2_benchmark score
```

Tahminler `data/competitions/premier_league/processed/1x2_forecast_log.jsonl` dosyasına yalnızca eklenerek yazılır; eski kayıtlar değiştirilmez. Puan kartı `reports/prospective_1x2_scorecard.json` dosyasındadır. Kurallar: [docs/paper_trading_protocol_2026_27.md](docs/paper_trading_protocol_2026_27.md).

---

## Değerlendirme ilkeleri

Kuralların tamamı ana raporun 8. bölümündedir: [Metodolojik Anayasa](docs/reports/premier_league_models_comprehensive_report.md#bölüm-8-metodolojik-anayasa--sıfır-sızıntı-zero-leakage).

1. **Sızıntı yok:** Maç öncesi bütün metrikler `shift(1)` ile yalnızca daha önce oynanmış maçlardan hesaplanır. Aynı saatte başlayan maçlar birbirini görmez. Eğitim ve canlı tahmin aynı özellik kodunu kullanır.
2. **Kilitli sezon:** 2026/27 eğitimde, hiperparametre seçiminde ve kapı kararlarında kullanılmaz; yalnızca ileriye dönük raporlanır.
3. **İç içe değerlendirme:** Model kararları yalnızca eğitim sezonlarındaki genişleyen pencere katlarıyla verilir.
4. **Sadelik kapısı:** Karmaşık bir model, basit referansı kronolojik dış testte anlamlı biçimde geçmedikçe reddedilir.
5. **Belirsizlik:** Alt grup analizlerinde bootstrap güven aralıkları (%95) ve BH-FDR düzeltmesi kullanılır.

---

## Canlı demo (GitHub Pages)

Demo, FastAPI uygulamasının statik JSON kopyasıyla çalışır; arka planda sunucu yoktur. Bu kopyayı [scripts/ops/build_static_site.py](scripts/ops/build_static_site.py) üretir.

- **İş akışı:** [.github/workflows/pages.yml](.github/workflows/pages.yml).
- **Ne zaman çalışır:** 30 dakikalık zamanlayıcı yalnızca bir maç bittiğinde veya bir PL maçı yaklaştığında devam eder. Bu kontrol bir kapı adımında yapılır.
- **Ne yapar:**
  1. `demo-data` sürümünden veri paketini ve önceki export'u indirir.
  2. Güncel sezonu senkronlar.
  3. Yalnızca güncel sezonu yeniden export eder.
  4. Sonucu sürüme geri yükleyip yayınlar.
- **Kapanmış sezonlar:** Her biri bir kez yazılır ve `_export_state.json` dosyasına kaydedilir. Modeli olan ulusal liglerde (Bundesliga, La Liga, Serie A, Ligue 1) kapanmış sezonların her bitmiş maçının maç öncesi tahmini de yazılır; model dosyaları değişince yeniden yazılır.
- **Ulusal lig tahmin kaydı ve Telegram:** Her çalışmada 24 saat içinde başlayacak lig maçlarının tahmini kaydedilir, puanlanır ve Telegram'a PL'deki gibi maç öncesi, sonuç ve haftalık özet olarak gönderilir.
- **Yeni bir lig veya büyük bir veri eklerken:** Ağır işi yerelde yapın:
  1. Senkronları ve önbellekleri doldurun.
  2. İlk export'u yerelde çalıştırın.
  3. Veri paketini `scripts/ops/publish_pages_data.sh` ile yükleyin.
  4. Kodu bundan sonra gönderin.
- **Harici istek yok:** Export, dosya başına harici API çağırmaz. Örneğin Transfermarkt geçmişleri ve transferleri yalnızca veritabanında kayıtlıysa yazılır.

Ayrıntı: [docs/scripts_reference.md](docs/scripts_reference.md).

---

## Test ve doğrulama

| Kontrol | Komut |
| :--- | :--- |
| Python testleri | `pytest -q` |
| Python lint | `ruff check .` |
| Frontend tasarım kuralları | `cd frontend && npm run lint:design` |
| Frontend lint | `cd frontend && npm run lint` |
| Frontend derleme | `cd frontend && npm run build` |
| Hepsi birden | `./scripts/verify.sh` |

`verify.sh` sırayla şunları çalıştırır:

- emoji, doküman ve API ucu kontrolleri (`check_no_emoji.py`, `check_docs.py`, `check_api_endpoints.py`)
- temel pytest kontrolleri
- frontend tasarım kuralları, lint ve derleme

Güncel test sayısı [docs/project_status.md](docs/project_status.md) dosyasındadır.

---

## Proje yapısı ve dokümantasyon

```
config/competitions.yaml        Turnuva kayıtları, kaynaklar ve puan tablosu bölgeleri
src/
  ingest/                       Veri çekme araçları (python3 -m src.ingest listeler)
  processing/, features/        Maç tabloları ve maç öncesi özellikler
  pipeline/                     Türetilmiş tabloları sırayla yeniden kurar
  models/                       Eğitim ve kapı kodu
  analytics/                    Benchmark, paper trading ve takım analizleri
  api/                          FastAPI uygulaması ve rotalar
  db/, competitions/            SQLite şeması ve turnuva yardımcıları
frontend/                       React 19 + Vite + Tailwind arayüzü
data/                           Yeniden üretilebilir veri (git'te yok, demo-data sürümünden indirilir)
models/production/<anahtar>/    Üretim modelleri
scripts/                        Kontroller ve operasyon betikleri (ops/)
docs/                           Modüller arası rehberler, kayıt defterleri ve model raporları
reports/                        Üretilmiş raporlar ve donmuş denetimler
tests/                          pytest paketi
```

Her modülün kuralları kendi `README.md` dosyasındadır (`src/<modül>/README.md`, `frontend/src/<modül>/README.md`). Yapay zeka ajanları için kurallar [AGENTS.md](AGENTS.md) dosyasındadır.

| Konu | Belge |
| :--- | :--- |
| Bütün dokümanların haritası | [docs/README.md](docs/README.md) |
| Güncel durum, sayılar ve sınırlar | [docs/project_status.md](docs/project_status.md) |
| Veri kaynakları | [docs/data_sources.md](docs/data_sources.md) |
| Veri şeması ve arayüz gösterimleri | [docs/data_and_ui_catalog.md](docs/data_and_ui_catalog.md) |
| Model çıktısından API'ye ve arayüze | [docs/model_api_integration.md](docs/model_api_integration.md) |
| Veri ve model artefaktları | [docs/artifact_registry.md](docs/artifact_registry.md) |
| Bütün betikler | [docs/scripts_reference.md](docs/scripts_reference.md) |
| Model raporları | [docs/reports/models/](docs/reports/models/) |
| Kapsamlı sistem raporu | [Ana rapor](docs/reports/premier_league_models_comprehensive_report.md) |
| Benchmark ve veri kalitesi | [reports/model_benchmarks.md](reports/model_benchmarks.md), [reports/data_quality.md](reports/data_quality.md) |
| Paper trading protokolü | [docs/paper_trading_protocol_2026_27.md](docs/paper_trading_protocol_2026_27.md) |
| Üretilmiş raporlar ve denetimler | [reports/README.md](reports/README.md) |
