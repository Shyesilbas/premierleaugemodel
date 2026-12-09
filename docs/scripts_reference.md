# Script Referansı

Projedeki tüm çalıştırılabilir script ve modüllerin ne işe yaradığı. Kaynak: her dosyanın docstring'i ve fonksiyon listesi. Hangi dosyaların listelendiği `tests/test_docs.py` ile denetlenir (yeni dosya eklenip burada geçmezse test kırılır); açıklamaların içeriği satır satır doğrulanmadı. `node_modules`, `frontend/src` (React bileşenleri) ve `graphify-out` kapsam dışı.

Tipik veri akışı: **ingest** (ham JSON indir) → **processing** (Parquet/SQLite) → **features** (sızıntısız özellikler) → **models** (eğitim) → **api** (servis) → **frontend**.

Turnuva başına veri kaynakları: [data_sources.md](data_sources.md). Tüm veri çekme araçlarının listesi: `python3 -m src.ingest --help`.

## 0. Yapılandırma ve ortam değişkenleri

`src/config.py` projedeki tüm yolların ve sezon politikasının tek kaynağıdır (`ROOT`, `DATA_DIR`, `COMPETITIONS_DIR`, `DB_PATH`, `MODELS_ROOT`, `REPORTS_DIR`, `LOCKED_SEASONS`, `EXCLUDED_1X2_TRAINING_SEASONS`). Bir turnuvanın klasörlerine `competition_paths("<anahtar>")` ile ulaşılır; `RAW_DIR`, `MATCHES_RAW_DIR`, `PROCESSED_DIR`, `FEATURES_PATH`, `MATCHES_SUMMARY_PATH`, `MODELS_DIR` sabitleri Premier League'in yollarıdır.

### Dizin düzeni (turnuva bazlı)

```
data/football.db                          ortak SQLite (ayrıştırılmış satırlar); her maç satırı competition_id taşır (39 PL, 2 UCL, 3 UEL)
data/competitions/<anahtar>/raw/          sağlayıcıdan inen ham dosyalar. Premier League: fixtures_<sezon>.json, matches/<id>_*.json (PulseLive).
                                          Avrupa kupaları: <sağlayıcı>/fixtures_<sezon>.json, standings_<sezon>.json, matches/<id>_<tür>.json, competition/<sezon>_<tür>.json (uefa, thestatsapi)
data/competitions/<anahtar>/processed/    parquet tabloları, özellikler, değerlendirme JSON'ları, tahmin günlüğü
models/production/<anahtar>/              o turnuvanın eğitilmiş .joblib dosyaları
models/backup/<anahtar>/                  eski sürüm yedekleri
```

Bir turnuvanın eğitimi yalnızca kendi klasörlerini okur ve yazar. `train_match_outcome` ve `train_goals` `--competition` ile çalışır ve tanı JSON'larını o turnuvanın `processed/` klasörüne yazar.

| Değişken | Etkisi |
|---|---|
| `PLM_DATA_DIR` | Veri dizinini (`competitions/`, SQLite) değiştirir; pipeline'ı izole bir veri kopyasında çalıştırmak için. Varsayılan `<repo>/data`. |
| `PLM_SEASON` | Betiklerin varsayılan sezonu. Verilmezse `data/competitions/premier_league/raw/fixtures_*.json` içindeki en yeni sezon (`config.DEFAULT_SEASON`); tüm önbellek sezonları `config.SEASONS`. |
| `PLM_ADMIN_TOKEN` | Tanımlıysa `/api/admin/*` uçları (senkron başlat/durum, model yenile) `X-Admin-Token` başlığında bu değeri ister (ASCII, örn. `openssl rand -hex 24`); tanımsızsa uçlar açık kalır ve bir kez uyarı loglanır. **Sunucuda `/opt/plm/.env` içine ekleyin.** Arayüz jetonu `localStorage.setItem('plm_admin_token', '<jeton>')` ile okur. |
| `PLM_CORS_ORIGINS` | API'yi tarayıcıdan çağırabilecek kökenler (virgülle). Varsayılan yerel geliştirme sunucuları (`localhost:5173`, `localhost:8080`); `*` artık varsayılan değil. Aynı kökenden gelen trafik (Vite proxy, Caddy) CORS gerektirmez. |
| `PLM_REPORTS_DIR` | Üretilen raporların (`data_quality.md`, `prospective_1x2_scorecard.json` ...) yazıldığı dizin. Varsayılan `reports`. İzole denemelerde gerçek raporları ezmemek için. |
| `PLM_MODELS_ROOT` | Tüm turnuvaların model kökünü değiştirir. Varsayılan `<repo>/models/production`. |
| `PLM_MODELS_DIR` | Yalnızca Premier League'in model klasörünü değiştirir. Varsayılan `<repo>/models/production/premier_league`. |

Örnek: `PLM_DATA_DIR=/tmp/veri python3 -m src.processing.process_season_data --season-name all`.

## 1. Kök dizin

| Dosya | Ne yapar |
|---|---|
| `start.py` | Backend (uvicorn, `:8000`, `--reload`) ve frontend'i (Vite, `:5173`) birlikte başlatır, Ctrl+C ile ikisini kapatır. Başlamadan önce portlarda **bu projenin** eski sürecini kapatır; başka bir uygulama varsa dokunmadan durur (`--force` ile kapatır). |
| `start.sh` | `start.py`'yi çağıran ince sarmalayıcı (`exec python3 start.py "$@"`). |
| `run_full_pipeline.py` | Ana pipeline, **aşamalı**: `rebuild` (işleme → oyuncu dizini → özellikler → veritabanı), `audits`, `counts` (köşe, atış, kurtarış, kart, ofsayt), `outcome` (1X2), `goals` (değerlendirme + eğitim). `--only goals`, `--skip rebuild,audits`; geçersiz aşama çıkış 2, hatada çıkış 1. Sağlayıcıya bağlanmaz. |

## 1c. Çoklu turnuva altyapısı

`config/competitions.yaml` turnuvaları (Premier League, Champions League, Europa League, Bundesliga, La Liga, Serie A, Ligue 1) ve sağlayıcılarını tanımlar. Bundesliga verisi DFL ve ESPN açık akışlarından `python3 -m src.ingest.sync_bundesliga_match_data`, La Liga verisi laliga.com sayfaları ve ESPN'den `python3 -m src.ingest.sync_laliga_match_data`, Serie A verisi Lega Serie A API'si, ESPN ve Transfermarkt hafta sayfalarından (hakem) `python3 -m src.ingest.sync_seriea_match_data`, Ligue 1 verisi LFP API'si (`ma-api.ligue1.fr`) ve ESPN'den `python3 -m src.ingest.sync_ligue1_match_data` ile gelir. UCL/UEL fikstür ve sonuçları UEFA'nın herkese açık, anahtarsız maç API'sinden gelir; `python3 -m src.ingest.sync_competition_data --competition champions_league` (veya `europa_league`) `matches` tablosuna yalnızca o turnuvanın satırlarını yazar. Veri yoksa arayüz boş durum gösterir. Maç istatistikleri, kadro, oyuncu ve olay verisi `python3 -m src.ingest.sync_uefa_match_stats` ile eşitlenir; tahmin modeli bu turnuvalar için yoktur (denendi, sızıntısız sınamada ülke öncüllü Elo'dan ayırt edilemedi ve piyasadan kötüydü).

| Dosya | Ne yapar |
|---|---|
| `src/competitions/registry.py` | `config/competitions.yaml` ve `priors.yaml` dosyalarını okuyup turnuva kayıt defterini sunar. |
| `src/competitions/normalizer.py` | Turnuvalar arası istatistik normalizasyonu. |
| `src/ingest/base_provider.py` | Veri sağlayıcıları için soyut taban sınıf. |
| `src/ingest/provider_factory.py` | Turnuvaya uygun sağlayıcı istemcisini (PulseLive veya API-Football) üretir. |
| `src/ingest/providers/pulselive.py` | Premier League için PulseLive sağlayıcısı. |
| `src/ingest/providers/uefa.py` | UCL/UEL için UEFA maç API'si sağlayıcısı: lig aşaması ve eleme turlarını, hakem, stadyum ve takım logo URL'lerini getirir; ön eleme turlarını atlar. |
| `src/api/competition_squads.py` | UCL/UEL kulüpleri için saklanan TheStatsAPI verisinden kadro, takım piyasa değeri, oyuncu sezon toplamları, oyuncu dizini/profili ve teknik direktörleri üretir; eşleşmeyen kulüp için boş döner, tahmin üretmez. |
| `src/api/competition_stats.py` | UCL/UEL istatistikler sekmesini saklanan TheStatsAPI verisinden kurar (golcüler, oyuncu notları, hücum/savunma, kaleciler, hakemler); ortak `build_league_stats` üreticisine PL biçiminde veri çevirir. |
| `src/api/european_fixtures.py` | Premier Lig kulübünün takım profili fikstürüne UCL/UEL maçlarını ekler: kulüpleri UEFA ID'leriyle isimden eşler (veri yeniden çekilmez), maçı kulüp açısından çevirir, turnuva/tur etiketi ve kick-off zamanı ekler. Lig rekoru yalnızca PL maçlarından hesaplanır. Aynı modül PL hakemlerinin Avrupa maçlarını (isimden eşleşir, kart/faul yalnızca istatistiği olan maçlardan) ve PL oyuncularının Avrupa maç kayıtlarını (kulüp içinde isimle eşleşir) verir. |
| `tests/test_cli_help.py` | Veri araçlarının `--help` çıktısının çalıştığını, kullanım/girdi/çıktı/gereksinim anlattığını, `python3 -m src.ingest` dizininin tüm araçları listelediğini ve `docs/data_sources.md`'nin hepsinden bahsettiğini doğrular. |
| `tests/test_thestatsapi_league.py` | Kimlik aralıkları, fikstür satırı, kısaltmalar, kayıt defteri girdisi ve zaman akışı (gol, kendi kalesine, penaltı, değişiklik eşleme) testleri. |
| `tests/test_transfermarkt_league.py` | Transfermarkt lig hattı: para dizgileri, lig ve kadro sayfası ayrıştırma, kulüp-takım eşleme (önce tam, sonra kalan takımlarda tekil alt küme), tarihli değer geçmişi, ortak tablolara yükleme (başka turnuvanın oyuncu satırı ezilmez) ve eski tablolara `competition_id` eklenmesi. |
| `tests/test_raw_store.py` | Ham dosya yollarının turnuva ve sağlayıcı bazlı ayrımı, atomik yazma ve turnuvalar arası maç kimliği çakışma koruması. |
| `tests/test_european_fixtures.py` | Bu birleştirmenin çevrimdışı ve API testleri. |
| `src/api/knockout.py` | UCL/UEL eleme turlarında maçları eşleşmelere (tie) toplar: iki ayağın toplam skoru, turu geçen takım ve nedeni (toplam skor/uzatma/penaltı), maç kartları için özet ve turnuva ağacı yerleşimi (`/api/fixtures/bracket`). |
| `tests/test_knockout.py` | Eleme eşleşmesi toplama ve ağaç sıralamasının çevrimdışı testleri. |
| `src/api/uefa_match_details.py` | UCL/UEL maç detayı: UEFA kadro ve olay akışından kadro, gol/kart/değişiklik zaman akışı ve olay sayımına dayalı takım istatistikleri (şut, korner, faul, ofsayt, kurtarış, kart) üretir; xG, pas ve topa sahip olma bu akışta yoktur. |
| `tests/test_uefa_match_details.py` | UEFA maç detayı üreticisinin çevrimdışı testleri. |
| `tests/test_bundesliga_ingest.py` | Bundesliga çevrimdışı testleri: DFL kimlik ve sezon dönüşümü, planlanan başlama saati, ESPN eşleme (saat, skor, ad; masa başında değişen sonuç için yalnızca adla eşleme), DFL/ESPN toplamları, Amerikan oranından ondalığa çeviri, kendi kalesine golün skora doğru yazılması, hakem adından `Dr.` unvanının atılması, türetilmiş oyuncu (dakika, fotoğraf, teknik direktör) ve takım (0/0 xG atlanır) kayıtları, Transfermarkt'ın Alman kulüp adı biçimleri, her turnuva için maç listesi etiketi. |
| `tests/test_laliga_ingest.py` | La Liga çevrimdışı testleri: kimlik aralıkları, hafta sayfasından fikstür satırı (hakem rol 5, stadyum, Londra saati, saati belli olmayan maç), hafta önbelleği kuralları (biten hafta bir kez, 10 gün, 24 saat, ertelenmiş maç), maç sayfası kişileri (fotoğraf, kaptan, teknik direktör), türetilmiş oyuncu ve takım kayıtları, Opta/ESPN toplamları, xG'siz maç sayfası (diziliş "352" -> "3-5-2"), saatsiz maçın gün içinde eşlenmesi, sonraki tura ertelenmiş maçın güncel haftayı tutmaması, Transfermarkt kısa kulüp adları ("R. Racing Club"). |
| `tests/test_seriea_ingest.py` | Serie A çevrimdışı testleri: onaltılık Lega kimliklerinin kararlı tamsayı aralıklarına katlanması, sezon listesinde yalnızca lig aşaması (2022/23 küme düşme play-off'u atılır) ve hafta numarası, fikstür satırı (Londra saati, logo, saati belli olmayan maç), Lega `statsId` -> Opta anahtarları (taç 2023/24'ten, xG 2024/25'ten, eski sezonlarda 0-0 "toplanmamış" sayılır), Lega'nın toplamadığı alanın ESPN'den doldurulması (takım kaydı ve `matches` toplamları), kadro rolü/kaptan/uyruk/teknik direktör ile türetilmiş oyuncu kaydı, Lega xG satırlı ve yalnızca toplanan satırlı maç sayfası, Transfermarkt hafta sayfasından hakem ayrıştırma ve kulüp adıyla eşleme. |
| `tests/test_ligue1_ingest.py` | Ligue 1 çevrimdışı testleri: LFP kimliklerinin kendi tamsayı aralığına çevrilmesi, `shortId` yoksa kulüp numarasının `clubId` sonundan okunması, `unknownMatch` işaretinin yok sayılması, iki kez listelenen yeniden oynanmış maçın tek kalması, fikstür satırı (tek kulüp yazımı, Paris gece yarısındaki saati belli olmayan maç), maç belgesinin kırpılması, oyuncu Opta sayımlarının takım toplamına çevrilmesi, xG'nin 2024/25'ten alınması, rol/uyruk/teknik direktör ve Opta sayımlı oyuncu kaydı, hakem ve stadyum yazımı, LFP xG satırlı maç sayfası, sondan sayılan küme düşme bölgeleri ve ertelenen maçın ESPN'in onayladığı tarihi. |
| `tests/test_opta_player_stats.py` | Opta oyuncu istatistikleri: katılımcı listesi, maç başına çekme (bir oyuncu hata verirse maç bütünüyle yeniden denenir), çekme zamanlaması (başlangıç tarihi, 4 saatlik yerleşme), maç sayfasında olay sayımlarının yerini alması, pozisyon ortalamasına göre merkezlenmiş puan bileşeni, sahadayken yenen golle gol yememe bonusu biten maç sayfasının yeniden dışa aktarım imzası, maç performanslarının (penaltı golü, asist, kullanılmayan yedek) tek yerden hesaplanması, kayıtlı maç puanının profil ve karşılaştırmada öncelikli kullanılması ve karşılaştırma sayfası Opta metriklerinin 90 dakikaya oranlanıp 45 dakika altında gizlenmesi. |
| `tests/test_head_to_head.py` | Aralarındaki son maçlar uç noktası: maçtan önceki en fazla 5 karşılaşma (iki saha da, en yeniden eskiye; sonraki maçlar, başka rakipler ve başka turnuvalar hariç), 5'ten az ve hiç olmayan durum, ev sahibi açısından özet ve bilinmeyen maçta 404. |
| `tests/test_match_detail_events.py` | PL maç detayı olay ayrıştırma testleri: asist gol olayının `assistId` alanından, penaltı golü (`P`) gol olarak, ikinci sarıdan kırmızı (`YR`) kırmızı kart olarak sayılır; gol+asist yapan orta saha oyuncusunun maç puanı asisti içerir; kilit paslar olay akışından sayılır ve puana eklenir (harici akışlarda asistler kilit pastan düşülür); oyuncu indeksi penaltı gollerini oyuncuya yazar.; PulseLive kendi kalesine golü (`O`) lehine olan takıma yazar ve maç sayfası onu yeniden çevirmez (golcünün kadrosu olmayan takıma sayılır) |
| `src/ingest/sync_uefa_match_stats.py` | UCL/UEL oynanmış maçları için UEFA maç istatistikleri, kadro, oyuncu istatistikleri ve olay verisini eşitler ve `external_match_payloads` / `matches` tablolarını günceller. |
| `src/ingest/sync_bundesliga_match_data.py` | Bundesliga sezonlarını günceller: DFL fikstür ve sonuçları, ardından bitmiş maçlar için DFL `stats`/`lineup` ve ESPN `summary` dosyalarını 4 paralel istekle indirir (diskte olanı atlar), ESPN maçlarını saat ve skorla eşler, `external_match_payloads`, `matches` toplamları ve `external_match_odds` (DraftKings) tablolarını yazar; DFL maç günü akışından hakem ve stadyumu (bitmiş maç günü bir kez, `raw/dfl/matchdays/`), `bundesliga_payloads.py` ile türetilmiş `BUNDESLIGA` `player_stats`/`team_stats` kayıtlarını yazar (`--rederive` hepsini diskten yeniden kurar). |
| `src/ingest/bundesliga_payloads.py` | Bundesliga maçının ESPN özeti ve DFL kadro/istatistiğinden UEFA biçiminde oyuncu (`player_stats`: oynayan/oynamayan herkes, dakika değişikliklerden, fotoğraf forma numarasından, teknik direktör) ve takım (`team_stats`: xG, sahip olma, pas, korner, şut, kurtarış, faul, kart, mesafe) kaydı kurar; kadro, oyuncu profili, karşılaştırma ve istatistik sekmesi bunları okur. |
| `src/ingest/providers/bundesliga.py` | Bundesliga sağlayıcısı: DFL sezon kimliği, kimlik aralıkları (`3_000_000_000 + maç`, `30_000_000 + kulüp`), DFL (fikstür, maç, maç günü) ve ESPN uç nokta adresleri, yeniden denemeli istek, fikstür satırına dönüştürme, hakem adı (`Dr.` unvanı atılır). |
| `src/ingest/sync_laliga_match_data.py` | La Liga sezonlarını günceller: hafta sayfalarından fikstür, sonuç, hakem ve stadyum (`sync_competition_data` üzerinden), ardından bitmiş maçların LaLiga maç sayfası (2023/24'ten; 404 dönenler `match_pages_missing.json` içinde hatırlanır) ve ESPN özeti 4 paralel istekle (diskte olanı atlar), ESPN eşleme, `LALIGA`/`ESPN` kayıtları, türetilmiş `player_stats`/`team_stats`, `matches` toplamları (Opta önce, yoksa ESPN) ve oranlar; `--rederive` türetilmiş kayıtları diskteki dosyalardan yeniden kurar. |
| `src/ingest/providers/laliga.py` | La Liga sağlayıcısı: kimlik aralıkları (`6_000_000_000 + maç`, `60_000_000 + kulüp`), hafta ve maç sayfası adresleri, `__NEXT_DATA__` okuma ve kırpma, hafta önbelleği (biten hafta bir kez; açık hafta 10 gün kala ya da 24 saatte bir), fikstür satırı (hakem, stadyum, rozet, Londra saati). |
| `src/ingest/sync_seriea_match_data.py` | Serie A sezonlarını günceller: Lega sezon listesinden fikstür, sonuç ve stadyum (`sync_competition_data` üzerinden), ardından bitmiş maçların Lega takım istatistiği ve kadrosu (iki istek, tek `match` dosyası; hiçbiri olmayan maç `match_data_missing.json` içinde hatırlanır) ve ESPN özeti 4 paralel istekle (diskte olanı atlar), ESPN eşleme, `LEGASERIEA`/`ESPN` kayıtları, türetilmiş `player_stats`/`team_stats`, `matches` toplamları (Lega önce, toplamadığı alan ESPN), oranlar ve ESPN'in vermediği hakemler (`transfermarkt_referees`); `--rederive` türetilmiş kayıtları diskteki dosyalardan yeniden kurar. |
| `src/ingest/sync_ligue1_match_data.py` | Ligue 1 sezonlarını günceller: LFP hafta listelerinden fikstür ve sonuç (`sync_competition_data` üzerinden), bitmiş maçların LFP maç belgesi (belgesi olmayan maç `match_data_missing.json` içinde hatırlanır) ve ESPN özeti 4 paralel istekle (diskte olanı atlar), ESPN eşleme; ESPN'in ilk tarihte bulamadığı ertelenmiş maç için belgenin `startDate` gününe ikinci bakış ve onaylanan tarihin `moved_kickoffs.json` dosyasına yazılması; `LFP`/`ESPN` kayıtları, türetilmiş `player_stats`/`team_stats`, `matches` toplamları, hakem ve stadyum (büyük harfli yazım düzeltilir), oranlar; `--rederive` türetilmiş kayıtları diskteki dosyalardan yeniden kurar. |
| `src/ingest/providers/legaseriea.py` | Serie A sağlayıcısı: Lega API adresleri, onaltılık kimliklerin katlanması (`7_000_000_000 + hex % 10**9` maç, `70_000_000 + hex % 10**7` kulüp), sezon kimliği listesi (`seasons_index.json`), sezon maç listesinin kırpılması ve önbelleği (biten sezon bir kez), takım istatistiği ve kadro kırpma (rol 1-4 -> G/D/M/F, teknik direktör rol 101), fikstür satırı (stadyum, logo, Londra saati). |
| `src/ingest/providers/lfp.py` | Ligue 1 sağlayıcısı: LFP API adresleri (takvim, hafta, maç belgesi), kimlikler (`8_000_000_000 +` maç numarası, `80_000_000 + shortId` kulüp), sezon listesinin haftalardan kurulması ve önbelleği (biten sezon bir kez, oynanmamış maçlar atılır, aynı kimlik bir kez), maç belgesi kırpma (oylar, videolar, logolar atılır), tek kulüp yazımı (`team_name`), ESPN'in onayladığı ertelenmiş maç tarihleri (`moved_kickoffs`), fikstür satırı (Londra saati, Paris gece yarısındaki maçın saati boş). |
| `src/ingest/transfermarkt_referees.py` | Transfermarkt hafta sayfasından (`/x/spieltag/wettbewerb/<kod>/saison_id/<yıl>/spieltag/<N>`) maç kutularını ve hakemi ayrıştırır, aynı haftanın yerel maçlarıyla kulüp adı benzerliğiyle eşler; sayfa diskte tutulur, içinde hakemsiz maç kaldıkça yeniden istenir. |
| `src/ingest/espn_soccer.py` | Bundesliga, La Liga, Serie A ve Ligue 1'in ortak ESPN kodu: scoreboard ve summary adresleri, özet kırpma (hakem dahil), paralel indirme, maç eşleme (`pair_events`, `pair_finished`, `raw/espn/event_map.json`), takım istatistiği çiftleri ve DraftKings oran satırları. |
| `src/ingest/public_feeds.py` | Açık akışlar için ortak HTTP istemcisi: tarayıcı kullanıcı aracısı, 429/5xx'te geri çekilip tekrar deneme, 404'te `None`; JSON ve metin. |
| `src/ingest/derived_payloads.py` | ESPN özetinden UEFA biçiminde oyuncu kaydı (`player_stats_from_espn`; ligin kendi akışı forma numarasıyla fotoğraf, konum, kaptan, teknik direktör ekler; yedeklerde adı geçmeyen konum `None`), LaLiga maç sayfası kişileri (`laliga_people`), Opta önce / ESPN sonra takım kaydı (`opta_flat_team_stats`, `team_stats_payload`), Serie A için Lega `statsId` -> Opta anahtarı çevirisi (`lega_opta_sides`, `lega_expected_goals`), Lega kadrosundan kişiler (`lega_people`: rol, kaptan, uyruk, teknik direktör, diziliş) ve takım kaydı (`seriea_team_stats_payload`); Ligue 1 için oyuncu Opta sayımlarının toplanmasıyla takım toplamı (`lfp_opta_sides`), LFP xG (`lfp_expected_goals`), LFP kişileri (`lfp_people`), Opta sayımlarıyla tamamlanan oyuncu kaydı (`player_stats_from_espn_and_lfp`) ve takım kaydı (`ligue1_team_stats_payload`). |
| `src/ingest/club_names.py` | Turnuvalar arası kulüp adı normalizasyonu ve eşleme yardımcıları. |
| `src/ingest/statsapi_store.py` | Harici maç/turnuva payload kayıt ve okuma katmanı (`external_match_payloads`, `external_competition_payloads`). |
| `tests/test_uefa_competition_data.py` | UEFA turnuva verisi, kadro, puan durumu ve maç detayı çevrimdışı testleri. |
| `src/ingest/providers/thestatsapi_league.py` | TheStatsAPI'yi ulusal liglerin fikstür kaynağı yapar: sağlayıcı kimliklerini yerel tamsayı aralıklarına kaydırır (`match_id` +100.000.000, `team_id` +10.000.000), Londra saatiyle etiket üretir, 3 harfli kısaltma ve rozet yolunu bulur. |
| `src/ingest/fetch_openfootball_schedule.py` | Ligin tam sezon takvimini openfootball'dan (kamu malı, anahtarsız) `raw/openfootball/` altına indirir. TheStatsAPI yalnızca yaklaşık 4 hafta ilerisini yayınladığı için, yayınlanmamış haftalar bu takvimden yer tutucu maç olarak eklenir; sağlayıcı o maçı yayınlayınca yer tutucu gerçeğiyle değişir (`schedule_source` alanı `competitions.yaml`'da). |
| `src/ingest/load_thestatsapi_league.py` | Yukarıdaki ham dosyaları ağ kullanmadan ortak veritabanına yükler: maç satırları, ham yanıt kayıtları, maç toplamları (korner, şut, kart, xG), oranlar, kadro/takım istatistikleri ve teknik direktörler. Tekrar çalıştırılabilir. |
| `src/ingest/sync_competition.py` | "Veri güncelle" düğmesinin Premier League dışındaki turnuvalar için çalıştırdığı boru hattı: TheStatsAPI ligi için eksik dosyaları indirir ve yükler; UEFA kupası için fikstür, sonuç ve resmi tabloyu UEFA'dan tazeler; `THESTATSAPI_API_KEY` varsa yeni oynanan maçların istatistik, kadro, oyuncu istatistiği, olay akışı ve şut haritasını çeker, yeni veri geldiyse kulüplerin sezon toplamlarını (`team_stats`) ve teknik direktörleri yeniler. Anahtar yoksa skorlar yine güncellenir ama oyuncu istatistikleri güncellenmez; bu durum `SYNC_RESULT` içindeki `warnings` ile bildirilir ve Fikstür sayfasında uyarı satırı olarak görünür. Anahtar varken hâlâ oyuncu istatistiği olmayan oynanmış maçlar da `warnings`'e yazılır. Turnuva başına kilit kullanır; son satırda `SYNC_RESULT` (`matches`, `failed_downloads`, `warnings`) yazar. |
| `src/ingest/fetch_team_badges.py` | Bir turnuvanın kulüp rozetlerini TheSportsDB'den `frontend/public/badges/<anahtar>/<takım id>.png` olarak indirir; eşleşmeyenleri tahmin etmez, listeler. |
| `src/ingest/fetch_transfermarkt_league.py` | Bir ulusal ligin (`transfermarkt_code`) veritabanındaki her sezonu için Transfermarkt lig sayfasından kulüp değerlerini, kulüp kadro sayfalarından oyuncu değerlerini ve her oyuncunun tarihli değer geçmişini `data/competitions/<anahtar>/raw/transfermarkt/` altına indirir ve `team_market_values`, `player_market_values` (`competition_id` ile) ve `player_market_value_history_cache` tablolarına yükler. Kulüpleri adla eşler (Alman biçimleri dahil: `1. FC` / `1.FC`, `Sport-Club` / `SC`, `München` / `Munich`; alt küme eşleştirmesi ilerleme kalmayana kadar tekrarlanır, böylece "Inter Milan" "AC Milan" Milan'ı aldıktan sonra Inter'e düşer), eşleşmeyende durur; var olan dosyayı (başka turnuvada inmiş oyuncu geçmişi dahil) tekrar çekmez; `--offline` yalnızca yükler, `--download-only` yalnızca dosyaları ve `squads.json` / `club_mapping.json` yazar; `--history-workers N` eksik değer geçmişlerini (`ceapi/marketValueDevelopment/graph`) N paralel istekle indirir (8 Aralık 2026: 10 paralelde 100 istek 1,5 sn, 429 yok; çıktıdaki `http_status` her yanıt kodunu sayar). Oyuncu sayfasının `/api/players/{id}/market-value-history` ucu da kayıtsız geçmişi aynı `ceapi` ucundan çeker. Geçmiş sezon sayfa değeri sezon sonu değerlemesidir, maç öncesi özellik tarihli geçmişten alınmalıdır. |
| `src/api/statsapi_match_details.py` | Yalnızca TheStatsAPI ile beslenen liglerde maç sayfası: kadro ve zaman akışından (gol, penaltı, kart, değişiklik çiftleri, uzatma) temel yapıyı kurar, istatistik/rating/şut/oran katmanını UEFA maçlarıyla ortak olarak ekler. |
| `src/api/bundesliga_match_details.py` | Bundesliga maç sayfası: ESPN özetinden kadro, zaman akışı (gol, asist, kart, değişiklik) ve oyuncu temel istatistiği; DFL kadrosundan diziliş, teknik direktör ve fotoğraf; takım istatistiklerinde DFL ölçümleri (xG, korner, mesafe, sprint, pas, sahip olma) ile ESPN sayımları (şut, kart, kurtarış, orta) birleşir. |
| `src/api/laliga_match_details.py` | La Liga maç sayfası: ESPN özetinden kadro, zaman akışı ve oyuncu temel istatistiği; LaLiga maç sayfasından diziliş, kaptan, teknik direktör ve fotoğraf; takım istatistikleri 2023/24'ten PL ile aynı Opta kategorileri (xG satırı yok), öncesi ESPN. |
| `src/api/seriea_match_details.py` | Serie A maç sayfası: ESPN özetinden kadro, zaman akışı ve oyuncu temel istatistiği; Lega kadrosundan diziliş, rol, kaptan, uyruk ve teknik direktör; takım istatistikleri Lega toplamlarından PL ile aynı Opta kategorileri (yalnızca Lega'nın topladığı satırlar, 2024/25'ten Lega xG satırı), Lega istatistiği olmayan maçta ESPN. |
| `src/api/ligue1_match_details.py` | Ligue 1 maç sayfası: ESPN özetinden kadro, zaman akışı ve oyuncu temel istatistiği; LFP belgesinden diziliş, rol, uyruk ve teknik direktör; takım istatistikleri oyuncu Opta sayımlarının toplamından PL ile aynı kategoriler (yalnızca toplanan satırlar, 2024/25'ten LFP xG satırı), LFP istatistiği olmayan maçta ESPN. |
| `src/api/opta_team_stats.py` | Opta takım toplamlarından maç sayfası istatistik kategorileri (şut, pas, duran top, savunma, disiplin); PL, La Liga, Serie A ve Ligue 1 ortak kullanır, xG satırı isteğe bağlı; `only_present` akışın toplamadığı satırları (`ROW_KEYS`) gizler. |
| `src/ingest/__main__.py` | `python3 -m src.ingest --help`: tüm veri çekme araçlarının tek satırlık dizini. |
| `src/features/build_league_features.py` | TheStatsAPI ulusal ligleri için maç öncesi özellikler: Elo, puan/averaj, xG, şut, büyük şans, sahip olma, pas, dokunuş kayan ve üstel ortalamaları; hepsi `shift(1)` ile sızıntısız, eğitim ve servis aynı fonksiyonu kullanır. |
| `src/analytics/league_feature_audit.py` | Ulusal lig modelleri için özellik ailesi önemi: 1X2 (her dış sezon) ve ofsayt sayım modeli (son %20) için ortak satır permütasyonu, 30 tekrar, tohum 42; `reports/models/<anahtar>_feature_audit.json` yazar (`--competition <anahtar>`). |
| `src/features/build_league_pl_features.py` | Ulusal ligler için PL özellik tanımları: TheStatsAPI istatistiklerini PL'nin ham sütun adlarına çevirip PL'nin kendi `build_team_match_history`, `compute_pre_match_features`, `merge_features_to_matches` ve `compute_referee_features` fonksiyonlarını çalıştırır; sayım modelleri bu tabloyla eğitilir ve servis edilir. |
| `src/models/evaluate_league_goal_models.py` | Ulusal lig gol pazarları için dış sezon değerlendirmesi: mevcut Poisson, PL gol modeli ve Dixon-Coles adayları, hizalı skor matrisleri, eğitim taban oranına karşı eşli bootstrap ve Benjamini-Hochberg; pazar bazlı kararı `reports/models/<anahtar>_goal_model_eval.json`'a yazar. |
| `src/models/train_league_goals.py` | Ulusal lig üretim gol modeli: PL gol modeli PL özellik tanımlarıyla, özellik kümesi ve ceza ileriye dönük katlarla seçilir; pazar bazlı kapı değerlendirme JSON'undan gelir; `models/production/<anahtar>/goals_models_v1.joblib` yazar. |
| `src/models/tune_league_elo.py` | Ulusal lig Elo sabitlerini (K, ev avantajı, sezon geri çekilmesi, yeni takım puanı, skor farkı ağırlığı) 720 konfigürasyonlu ızgarada ayarlar; her dış sezon için sabitler yalnızca ondan önceki sezonlarda seçilir, mevcut (PL) sabitlerle eşli bootstrap karşılaştırması ve önceden yazılmış benimseme kuralı uygulanır; rapor: `reports/models/<anahtar>_elo_tuning.json`. |
| `src/models/ablate_league_features.py` | Ulusal lig 1X2 modeli için ablasyon: üretim modeli ile bir veya birkaç varyant (`xi` ilk 11 özellikleri, `low_c` daha güçlü düzenlileştirme adayları, `core` 22 özellikli küme, `core_low_c`, `pl_parity` PL özellik tanımları) aynı walk-forward protokolde karşılaştırılır; eşli bootstrap, Benjamini-Hochberg ve önceden yazılmış benimseme kuralı uygulanır, rapor JSON'u yazar (`--competition <anahtar> --group low_c core`; üretim dosyasına dokunmaz). |
| `src/models/train_league_walk_forward.py` | Ulusal lig walk-forward modelleri: her sezon için yalnızca önceki kilitsiz sezonlarla 1X2, Elo referansı, gol ve sayım modellerini yeniden eğitir (üretim kapı kararlarıyla); bitmiş maçlar bunlarla sunulur. `models/production/<anahtar>/walk_forward_v1.joblib` yazar (`--competition <anahtar>`, `--no-save` yalnızca eğitip yazdırır). |
| `src/models/train_league_counts.py` | Ulusal lig için korner, ofsayt, kart ve kurtarış sayım modelleri: Premier League ile aynı seçim kodu, kapılar ve özellik tanımları (`train_count_model`, `build_league_pl_features`; `--features league` ligin kendi özelliklerini değerlendirir); özellik tablosunu, `*_model_v1.joblib` dosyalarını ve `reports/models/<anahtar>_count_models.json` raporunu yazar (`--competition <anahtar>`, `--no-save` yalnızca değerlendirir). |
| `src/models/train_league_model.py` | Ulusal lig için walk-forward 1X2 ve gol modeli eğitimi/denetimi: taban oran, Elo ve piyasa kıyası, bootstrap + FDR, kapı kararı, rapor JSON'u ve üretim dosyası (`--competition <anahtar>`). |
| `src/api/league_prediction.py` | TheStatsAPI ulusal lig maç tahmini (`/api/predict`): modeli ya da kapı kararına göre Elo referansını sunar, gol pazarlarını Dixon-Coles ile üretir, sayım pazarlarını `baseline` etiketler. |
| `tests/test_league_feed_adapter.py` | Resmi lig akışı `team_stats` kaydının model sütunlarına eşlenmesi, ESPN penaltı denemelerinden penaltısız xG, %95 kapsam altındaki istatistiğin ligden çıkarılması, akış oyuncu satırlarında taraf ve puansızlık. |
| `tests/test_league_model.py` | Ulusal lig özelliklerinin sızıntı testleri (kendi sonucu ve sonrası değiştirilince özellikler aynı kalır), kapı kararı, istatistik yardımcıları. |
| `tests/test_prospective_league.py` | Ligin ileriye dönük tahmin kaydı: kendi kayıt, puan kartı ve artifact yolları; puanlamanın yalnızca kickoff öncesi ve her maçın son tahminini sayması. |
| `tests/test_league_serving.py` | Modeli olan her ulusal lig (Bundesliga, La Liga, Serie A, Ligue 1) için tahmin yanıtının tutarlılığı, kapı kararıyla uyumu, kayıtsız sayım pazarının `null` dönmesi ve PL-yalnız denetim yanıtı (yerel veri yoksa model testleri atlanır). |
| `src/ingest/raw_store.py` | Ham sağlayıcı yanıtlarını `data/competitions/<anahtar>/raw/<sağlayıcı>/` altına atomik yazan yardımcılar ve yol kuralları. |
| `src/ingest/export_competition_raw.py` | Tek seferlik: veritabanındaki UCL/UEL TheStatsAPI kayıtlarını dosyalara döker, UEFA fikstür ve puan durumu yanıtlarını yeniden çekip kaydeder. Sonraki senkronizasyonlar dosyaları kendisi yazar. |
| `src/ingest/sync_competition_data.py` | Seçilen turnuva ve sezonun maçlarını sağlayıcıdan çekip `matches` tablosuna yazar (yalnızca o `competition_id`). |
| `src/ingest/providers/api_football.py` | UCL/UEL için API-Football sağlayıcısı (`API_FOOTBALL_KEY` gerekir). |
| `src/processing/process_competition_data.py` | Bir turnuvanın ham fikstürlerini işleyip `competition_id` ile SQLite'a yazar; ham veri yoksa boş döner. |
| `tests/test_competition_pipeline.py` | Turnuva izolasyonunu ve ham veri yokken DB'nin değişmediğini doğrular. |
| `tests/test_competitions.py` | Turnuva kayıt defteri testleri. |
| `tests/test_provider_clients.py` | Sağlayıcı istemci testleri. |

## 1b. `src/pipeline/`

| Dosya | Ne yapar |
|---|---|
| `rebuild.py` | **Tek yeniden-kur zinciri** (`python -m src.pipeline.rebuild [--skip adım,adım]` ile de çalışır): `process → player_index → features → database`, her adım ayrı süreçte. `sync_season_data` (cron, 30 dk) ve `run_full_pipeline` (haftalık) aynı `rebuild_derived_data()` fonksiyonunu çağırır; ilk hatada durur ve adı `RebuildError` içinde söyler. `PLM_DATA_DIR` alt süreçlere geçer. |

## 2. `src/ingest/` — veri çekme

| Dosya | Ne yapar |
|---|---|
| `files.py` | `atomic_write_json`: JSON'u geçici dosyaya yazıp yerine taşır (iki senkron scripti paylaşır). |
| `fetch_season_data.py` | PulseLive API'den bir sezonun fikstürünü, maç istatistiklerini, olay akışını (stream) ve maç detaylarını indirir. Diğer ingest scriptlerinin kullandığı ortak istemci fonksiyonları burada (`build_session`, `fetch_match_details` vb.). |
| `sync_season_data.py` | Artımlı senkronizasyon: fikstürü yeniler, **önümüzdeki 14 gün için hakem atamalarını** çeker, yeni biten veya eksik maçların verisini indirir, 5 Aralık 2026 ve sonrası biten maçlar için Opta oyuncu istatistiklerini (`<maç>_playerstats.json.gz`) çeker, sonra Parquet/özellik/SQLite'ı yeniden kurar. Tekrar çalıştırmak güvenlidir. |
| `sync_prematch_lineups.py` | Maç öncesi **resmi ilk 11'i** çeker, `data/competitions/premier_league/raw/matches/*_details.json` önbelleğini günceller, özellik tablosundaki ilk 11 reytinglerini yazar ve "son maç 11'i" ile "resmi 11" tahminlerini yan yana yazdırır. `--match-id`, `--team`, `--gameweek`, `--hours-ahead` seçenekleri var. |
| `fetch_team_staff.py` | Takımların kadro ve teknik ekip (görevli) bilgisini çeker, `data/competitions/premier_league/processed/team_staff.json`'a yazar. |
| `fetch_transfermarkt_market_values.py` | transfermarkt.com'dan (lig genel bakış sayfası ve her kulübün kadro sayfası, `fetch_transfermarkt_league` ayrıştırıcıları; takım değeri kadrodaki oyuncu değerlerinin toplamı, çünkü genel bakış milyarı yuvarlar) Premier League takım ve oyuncu piyasa değerlerini çeker, SQLite'a (`team_market_values`, `player_market_values`; ortak şema `src/db/database.py` `ensure_market_value_tables`) ve JSON'a yazar. Diğer ulusal ligler için `fetch_transfermarkt_league.py`. |

## 3. `src/processing/` — ham veriyi tabloya çevirme

| Dosya | Ne yapar |
|---|---|
| `process_season_data.py` | Ham JSON'ları sezon ve birleşik Parquet tablolarına çevirir: `matches_summary_*.parquet`, `shots_events_*.parquet`. |
| `build_player_index.py` | Tüm `*_details.json` dosyalarını okuyup oyuncu kayıt defterini (`players_registry.json`) ve maç geçmişini (`player_match_logs.json`) üretir: maç sayısı, dakika, gol, asist. |

## 4. `src/db/`

| Dosya | Ne yapar |
|---|---|
| `database.py` | SQLite katmanı (`data/football.db`): şema, kaynaklardan doldurma (`populate_db_from_sources`), hakem özetleri, gruplanmış fikstür sorguları, xG ekleme. API'nin çalışma anında ağır Parquet/JSON okumasını önler. |

## 5. `src/features/` — özellik mühendisliği

| Dosya | Ne yapar |
|---|---|
| `build_features.py` | Ana özellik hattı: yuvarlanan pencere ve EWMA istatistikleri, rakibe göre düzeltilmiş metrikler, dinlenme günleri, form, Elo, sezon puanı. Veri sızıntısı yasağı burada uygulanır (`shift(1)`). Ayrıca oyuncu reytinglerinden ilk 11 özetleri üretir. |
| `draw_features.py` | Beraberlik eğilimi özellikleri, tek artımlı geçmiş durumundan hesaplanır. |

## 6. `src/models/` — modeller

| Dosya | Ne yapar |
|---|---|
| `train_match_outcome.py` | 1X2 (ve O/U 2.5) modellerini eğitir: lojistik regresyon, kalibrasyon, ensemble; `outcome_models_v1.joblib`'ı üretir. |
| `train_goals.py` | Gol skor matrisi modelini (bağımsız Poisson + Dixon-Coles) eğitir, harman ızgarasını seçer; `goals_models_v1.joblib`. |
| `evaluate_goal_models.py` | Gol model adaylarını ileriye dönük sezon holdout'larında karşılaştırır. `train_goals`'tan önce çalıştırılır. |
| `goals_model.py` | Özellik tabanlı gol hızları (lambda) ve harmanlama (`blend_lambdas`). |
| `dixon_coles.py` | Dixon-Coles skor matrisi: 1X2, üst/alt, BTTS, takım üst/alt olasılıkları ve 1X2'ye hizalama. |
| `train_corners.py`, `train_cards.py`, `train_saves.py`, `train_offsides.py`, `train_shots.py` | Sayım modelleri: köşe, kart (hakem özetleriyle), kurtarış, ofsayt, toplam şut. Toplam sayıyı ve eşik üstü olasılıkları verir. Kapıyı geçemezse `training_mean`'e düşer. |
| `count_model.py` | Beş sayım eğiticisinin ortak parçaları: veri yükleme ve doğrulama (`load_count_dataset`), öne çıkan özellikler (`top_features_of`), eğitim hatası (`train_errors`), artifact yazma (`save_count_artifact`). Her eğitici adaylarını, eşiklerini ve API/rapor için metrik anahtarlarını kendi dosyasında tutar. |
| `model_utils.py` | Ortak yardımcılar: güvenli özellik tablosu, dağılım tahmini, sayım kuyruk olasılığı, kalibratör, beceri kapıları (`apply_skill_gate`, `apply_outer_season_gate`). |
| `eval_utils.py` | Log loss, eşleştirilmiş bootstrap, güvenilirlik tablosu, ECE. |

## 7. `src/analytics/` — analiz ve denetim

| Dosya | Ne yapar |
|---|---|
| `prospective_1x2_benchmark.py` | **İleriye dönük test:** `snapshot` maç öncesi 1X2 tahminini append-only `1x2_forecast_log.jsonl`'a kaydeder, `score` maçlar bitince puanlar. Paper trading protokolünün temeli. İsteğe bağlı `--competition <anahtar>` ile ulusal ligler kendi kayıt (`data/competitions/<anahtar>/processed/1x2_forecast_log.jsonl`) ve puan kartını (`reports/prospective_1x2_scorecard_<anahtar>.json`) kullanır. |
| `telegram_notifier.py` | **Telegram bildirimleri:** `prematch` yeni kaydedilen maç öncesi tahminleri (TSİ başlama, 1X2, gol pazarları), `results` biten maçları ve tahminin tutup tutmadığını, `weekly` haftalık skor kartı özetini, `test` bağlantı testini Telegram Bot API'ye gönderir (`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`; ayarlı değilse sessizce 0 ile çıkar). `--competition bundesliga|la_liga|serie_a` ligin kendi tahmin kaydını ve skor kartını okur; her maçın tahmini ve sonucu bir kez gönderilir (`reports/telegram_notified_league.json`), sonuç yalnızca maç öncesi tahmini olan maç için gider, haftalık özet salıdan itibaren haftada bir kez. |
| `model_audit.py` | Model çıktılarını gerçek sonuçlar ve kapanış oranlarıyla denetler: kalibrasyon, eşik, değer farkı. |
| `league_model_audit.py` | Bundesliga, La Liga, Serie A ve Ligue 1 model takibi: PL denetimiyle aynı yanıt; bitmiş maçlar dondurulmuş ya da walk-forward tahminle puanlanır (`run_league_model_audit`, bellekte veritabanı ve model durumuna göre önbellek). |
| `data_quality_report.py` | Veri envanteri ve ham metrik kapsamı raporu (`data_quality.md`). |
| `team_data_audit.py` | Ham takım istatistiklerinin eksiksizliğini denetler (eksik ile sıfırı ayırır). |
| `audit_team_scenarios.py` | Skor durumu ve köşe olayları doğrulama raporu. |
| `team_scenarios.py` | Olay akışından skor durumuna göre şut ve köşe oranları. |
| `team_tactics.py` | Ham maç istatistiklerinden takım taktik profili (API tarafından kullanılır). |
| `league_stats.py` | İstatistikler sayfasının hesapları: haftanın/sezonun kadrosu, hücum-defans, gol-asist krallığı, disiplin, kaleciler, form ve sıralama hareketi, ev-deplasman tabloları, gol dakikaları, hakem ve genç oyuncu sıralamaları. Saf fonksiyon (`build_league_stats`). |
| `team_attackers.py` | Takımın sezon hücum liderleri (oyuncu kayıtları ve şut olaylarından). |
| `player_ratings.py` | 0-10 oyuncu reytingi (genel, hücum, savunma, kart riski): son 5 maç EWMA %70 + sezon tabanı %30. Tahmini ve resmi ilk 11 toplulaştırması. |
| `match_player_stats.py` | Biten PL maçında her oyuncunun istatistiği ve puanı: ayrıntı olayları (gol `G`/`P`, `assistId` asist, kart, değişiklik), akış olayları (kilit pas, şut, faul) ve varsa Opta oyuncu istatistiği. Maç sayfası ve oyuncu dizini aynı fonksiyonu (`compute_match_player_performances`) kullanır; profil, karşılaştırma ve kadro puanı bu yüzden aynıdır. |
| `pipeline_health.py` | **Sağlık kontrolü** (yalnızca okur): sezon başına xG ve oran kapsamı, eksik ham dosyalar, özellik/veritabanı uyumsuzluğu, bayat model dosyaları. `python3 -m src.analytics.pipeline_health [--strict] [--json]`; FAIL varsa çıkış kodu 1. |

## 8. `src/api/`

| Dosya | Ne yapar |
|---|---|
| `server.py` | İnce giriş noktası (~50 satır): `FastAPI` uygulaması, CORS, veri değişince yeniden yükleme ara katmanı, yönlendiricileri bağlar, `/` ve `__main__`. |
| `state.py` | Yüklü veri çerçeveleri, model artifact'ları, önbellekler ve yeniden yükleme (`reload_runtime_datasets`). **İçe aktarılınca her şeyi yükler (~30 sn).** Veri yeniden yüklemede değişkenler yeniden bağlanır; diğer modüller bunları yalnızca `state.<ad>` olarak okur (`from src.api.state import <değişken>` yapmayın). |
| `prediction_service.py` | Ortak tahmin servisi: 1X2 (kalibrasyon ve kapılı ensemble), 1X2'ye hizalı skor matrisi ve O/U/KG kalibratörleri, 5 sayım modeli (`fill_value=np.nan`), ev/deplasman pay hesabı. `/api/predict`, `/api/fixtures/grouped`, `sync_prematch_lineups` ve `model_audit` tek bir tahmin akışını paylaşır. |
| `security.py` | Yönetim ucu jetonu (`require_admin_token`) ve CORS kökenleri (`cors_origins`). |
| `etag.py` | Salt okunur `GET /api/*` yanıtları için içerik-özeti ETag ve `304 Not Modified` koşullu GET ara katmanı (`ETagMiddleware`; `/api/admin/*` ve `/api/data-version` hariç). |
| `match_refresh.py` | İsteğe bağlı tekil PL maçı ve bekleyen toplu maç yenileme servisi (PulseLive akışını çeker, SQLite/önbellek günceller ve türetilmiş veri yeniden kurulumunu sıraya alır). |
| `routes/meta.py` | `/api/data-version`, `/api/admin/*` (model yenileme, sezon senkronu; `PLM_ADMIN_TOKEN` ile korunur). |
| `routes/teams.py` | `/api/teams*`: kadro/teknik ekip, teknik direktör, profil, transfer, taktik, hücum liderleri, senaryolar. |
| `routes/fixtures.py` | `/api/fixtures*`, `/api/standings`, `/api/referees*`, `/api/match/{id}/recent-form`, `/api/match/{id}/head-to-head`. |
| `routes/players.py` | `/api/players*`: arama, profil ve piyasa değeri geçmişi. |
| `routes/matches.py` | `/api/match/{id}/details` ve `/odds`. |
| `routes/stats.py` | `/api/stats`: hafta veya sezon kapsamında lig istatistikleri (`league_stats.py` çıktısı, veri sürümüne göre önbellekli). |
| `routes/predict.py` | `/api/predict`, `/api/model-audit`, `/api/benchmarks`. `predict_match` doğrudan çağrılabilir (`prospective_1x2_benchmark` bunu kullanır; FastAPI uygulaması gerekmez). |

## 9. `tests/` — `pytest`

| Dosya | Ne test eder |
|---|---|
| `test_data_leakage.py` | Hedef kolonun özelliklere sızmadığı; bir maçın sonucunun kendi maç öncesi özelliklerini değiştirmediği. |
| `test_feature_engineering.py` | Özellik hesaplarının temel doğruluğu. |
| `test_draw_features.py` | Beraberlik özelliklerinde sızıntı yok; canlı durum çevrimdışı hesapla aynı. |
| `test_goal_matrix.py` | Skor matrisi normalleşmesi, üst/alt monotonluğu, 1X2 hizalaması. |
| `test_goal_selection.py` | Harman ızgarası seçimi ve ileriye dönük kalibrasyon. |
| `test_match_outcome_splits.py` | Eğitim/holdout bölmeleri, aynı kickoff'un bölünmemesi, beraberlik kapısı. |
| `test_skill_gate.py` | Sayım modeli CV ve dış sezon kapıları. |
| `test_eval_utils.py` | Bootstrap. |
| `test_inference_logic.py` | Çıkarım mantığı ve ev/deplasman payı. |
| `test_league_stats.py` | İstatistikler hesapları (dört takımlık sentetik lig üzerinde). |
| `test_model_audit.py` | Zenginleştirilmiş model denetim metrikleri: güven bandı kalibrasyonu, kayan doğruluk, Elo/taban/piyasa bootstrap kıyaslamaları ve eksik rapor dayanıklılığı. |
| `test_team_tactics.py` | Takım taktik özetleri. |
| `test_pipeline_health.py` | Sağlık kontrolü (xG boşluğu, eksik ham dosya) ve `fetch_season_data` çıkış kodu. |
| `test_config.py`, `test_rebuild.py` | Yapılandırma (`PLM_DATA_DIR`, `PLM_SEASON`) ve tek yeniden-kur zinciri, aşama seçimi. |
| `test_database.py` | `populate_db_from_sources`: maç/yaklaşan fikstür/hakem özetleri, ikinci çalıştırmada değişmeme, xG tablosunun korunması. |
| `test_sync_helpers.py` | `sync_season_data` saf yardımcıları: tamamlanma, skor, takım adı eşleme, hakem. |
| `test_evaluate_goal_models.py` | Gol kapıları (sabit Poisson, KG, piyasa) sentetik veriyle, piyasa marjı temizleme. |
| `test_api_routes.py` | API rota duman testleri, tahmin tutarlılığı, yeniden yüklemede durumun yeniden bağlanması, yönetim ucu ve CORS (`needs_data`). |
| `test_api_fixtures.py` | `GET /api/fixtures`: NaN/NaT serileştirme (regresyon) ve sezon/arama/limit filtreleri. |
| `test_backend_audit_fixes.py` | Stage 2 regresyon testleri: regex/NaN arama koruması, turnuva bazlı form izolasyonu, Transfermarkt tam ad önceliği, `utcnow` temizliği ve SQLite bağlantı kapama. |
| `test_api_security.py` | Yönetim jetonu (`PLM_ADMIN_TOKEN`) ve CORS kökenleri; mini uygulamayla, veri gerektirmez. |
| `test_count_models.py` | Beş sayım eğiticisinin ortak yardımcıları ve her eğiticinin sentetik veriyle uçtan uca çalışması. |
| `test_ingest_files.py` | `atomic_write_json`. |
| `test_compact_storage.py` | Şeffaf `.json`/`.json.gz` ham maç okuyucuları ve SQLite `zlib` payload kodlama/çözme uyumluluk testleri. |
| `test_start.py` | `start.py` port mantığı, süreç grubu kapanışı, başlangıç git senkronu ve backend açılış eksik-maç kontrolü. |
| `test_telegram_notifier.py` | `telegram_notifier.py` mesaj biçimlendirme (TSİ, HTML kaçış, bölme), haftalık özet, kimlik bilgisi koruma ve ulusal lig bildirimlerinin maç başına bir kez gitmesi, sonucun tahmin gerektirmesi, haftalık özetin haftada bir kez gitmesi testleri. |
| `test_train_serve_parity.py` | Eğitim ve çıkarım özelliklerinin (ilk 11 hücum/savunma farkları dahil) birebir eşleşmesi, koşullu NB2 dispersiyonu ve dış sezon kapı izolasyonu. |
| `test_static_site.py` | GitHub Pages export: `static_file()` URL-to-file mapping in `scripts/ops/build_static_site.py` and the same mapping in `frontend/src/utils/staticData.js`. |
| `test_docs.py` | Bu belgenin gerçeğe uyması: her `src/` ve `tests/` dosyası burada geçer, burada geçen her dosya vardır. |
| `conftest.py` | `needs_data` işareti: yerel veri ve model yoksa o testler atlanır. |

Çalıştırma: `pip install -r requirements-dev.txt && pytest` (`pytest.ini` yalnızca `tests/` toplar; `research/` hariç). Lint: `ruff check .` (`pyproject.toml`: sözdizimi, tanımsız ad, kullanılmayan içe aktarma, çıplak `except`; CI'da çalışır, yerelde `pre-commit install` ile commit öncesi de). Yerel veri ve modelleri okuyan testler `needs_data` işaretlidir ve veri yoksa (temiz klon, CI) otomatik atlanır. CI: `.github/workflows/ci.yml` (backend `pytest`, frontend `npm run build`).

## 10. `research/audit/` — tek seferlik adli denetimler

Doğrulama amaçlı scriptler; pipeline'a bağlı değil, elle çalıştırılır. Ayrıntı ve uyarılar: [`research/README.md`](../research/README.md).

| Dosya | Konu |
|---|---|
| `investigation_1.py` | Yuvarlanan özelliklerde takım izolasyonu, shift gecikmesi, aynı anda başlayan maçlar. |
| `investigation_2.py` | Veritabanı sayıları, bölmeler ve holdout yeniden kurulumu. |
| `investigation_3.py` | Üretim modellerinin kayıtlı metriklerini yeniden hesaplama. |
| `investigation_4.py` | Çıkarım yolu: lojistik, Dixon-Coles ve harman karşılaştırması. |
| `investigation_5.py` | Olasılık aksiyomları, monotonluk, BTTS ve skor matrisi tutarlılığı. |
| `investigation_6.py` | Kalibrasyon ve hafta bloklu bootstrap belirsizliği. |
| `draw_calibration.py`, `draw_recalibration.py`, `tune_blend.py` | Beraberlik kalibrasyonu ve harman ağırlığı denemeleri (birkaç somut maç üzerinde). |

## 11. `research/scratch/` — araştırma ve deney scriptleri

Tek seferlik analizler; üretim pipeline'ında kullanılmaz. Çoğu 1.200 maçlık holdout üzerinde bootstrap ile çalışır.

| Dosya | Konu |
|---|---|
| `audit_multiple_testing_and_permutation_importance.py` | Çoklu test düzeltmesi (Bonferroni, BH) ve permütasyon önemi. |
| `deep_dive_p0_investigation.py`, `execute_p0_final_tasks.py`, `execute_p0_final_closure.py` | P0 gol modeli doğrulaması: Platt/izotonik kalibrasyon, aritmetik/geometrik harman, BTTS kalibrasyonu, piyasa karşılaştırması. |
| `execute_deep_dive_audit_p0_p1.py` | Dixon-Coles rho, harman ağırlığı taraması, kuyruk riski. |
| `execute_p1_final_verifications.py` | 58'e 57 özellik ablasyonu ve edge eşiği taraması. |
| `rigorous_p1c_evaluation.py` | Shrinkage bootstrap ve yan etkileri. |
| `run_p1a_auc_segmentation.py` | AUC ve kalibrasyon segmentasyonu (Top 6 maçları vb.), güç analizi. |
| `diagnose_segment10_and_test_xgboost.py` | Segment 10 teşhisi ve 3 XGBoost mimarisi. |
| `segment10_distribution_and_features.py` | Poisson/Negatif Binom uyumu ve dağılım testleri. |
| `key_passes_impact.py` | Key pass özelliklerinin gol modellerine etkisi (A/B). |
| `tactical_pace_and_mv.py` | Piyasa değeri ağırlığı düşürme, tempo ve savunma hattı özellikleri (A/B). |
| `extract_all_goal_metrics.py` | `goals_models_v1.joblib` için tüm metrikleri toplu çıkarır. |
| `box_features_ablation.py` | PL 1X2 modelinde sağlayıcıya özgü ceza sahası giriş ve dokunuş özelliklerinin dış sezon ablasyonu; sonuç `reports/experiments/` altına yazılır, üretim dosyalarına dokunmaz. |
| `lineup_feature_pilot.py` | İlk 11 sürekliliği özelliği 1X2'ye sinyal katıyor mu, üretimi değiştirmeden dener (`research/` altında). |

## 12. `deploy/` — sunucu dosyaları (yeni)

`setup.sh` (Ubuntu kurulumu), `job.sh` (kilitli iş sarmalayıcı), `crontab`, `plm-api.service`, `Caddyfile`. Ayrıntı için sunucuya kurulum notlarına bakın.

## 13. Frontend yapılandırması

`frontend/vite.config.js` (dev sunucu `:5173`, `/api` isteklerini `:8000`'e yönlendirir), `tailwind.config.js`, `postcss.config.js`, `frontend/scripts/lint-design.mjs` (tasarım standartları denetimi).

## 14. `scripts/` — doğrulama araçları

| Dosya | Ne yapar |
|---|---|
| `scripts/verify.sh` | Sıfır emoji, doküman/link tutarlılığı, API parity, temel testler ve frontend denetimini tek komutta çalıştırır (`--no-lint`). |
| `scripts/check_no_emoji.py` | Kod, doküman ve yapılandırma dosyalarında sıfır emoji kuralını denetler. |
| `scripts/check_docs.py` | `docs/README.md` kapsamını, kırık linkleri, sembol eşleşmesini, kelime bütçelerini ve eski yolları denetler. |
| `scripts/check_api_endpoints.py` | `src/api/` FastAPI rotaları ile `frontend/src/` çağrılarının birebir eşleşmesini doğrular. |
| `scripts/compact_data_storage.py` | Ham maç JSON arşivlerini `.json.gz` yapar, SQLite `external_match_payloads` satırlarını `zlib` ile sıkıştırıp `VACUUM` çalıştırır (`--dry-run` destekli). |

## Zamanlama için notlar

- Sürekli çalışması gerekenler: `sync_season_data` (hakem + biten maç), `sync_prematch_lineups` (kadro).
- Bundesliga PL gibi 30 dakikada bir güncellenir: `deploy/crontab` her saat :15 ve :45'te `sync_competition --competition bundesliga` çalıştırır (yalnızca yeni biten maçlar indirilir); geçmiş ilk kurulumda bir kez `sync_bundesliga_match_data --seasons 2019_20 ... 2026_27` ile doldurulur. Piyasa değerleri PL gibi elle çekilir (`fetch_transfermarkt_league --competition bundesliga --skip-history`); Pages iş akışı veri gölünde Bundesliga değeri yoksa bunu bir kez kendisi çalıştırır. GitHub Pages iş akışı (`pages.yml`) DFL fikstüründeki biten maç sayısı değişince (`bl_completed`) çalışır ve tüm sezonları `sync_bundesliga_match_data` ile günceller; veri gölündeki dosyalar tekrar çekilmez.
- La Liga da 30 dakikada bir güncellenir: `deploy/crontab` her saat :20 ve :50'de `sync_competition --competition la_liga` çalıştırır. Biten hafta sayfası ve maç dosyaları bir kez indirilir, açık hafta 10 gün kala ya da 24 saatte bir yeniden okunur; geçmiş ilk kurulumda bir kez `sync_laliga_match_data --seasons 2019_20 ... 2026_27` ile doldurulur. Piyasa değeri: `fetch_transfermarkt_league --competition la_liga --skip-history`.
- Serie A da 30 dakikada bir güncellenir: `deploy/crontab` her saat :25 ve :55'te `sync_competition --competition serie_a` çalıştırır. Bitmiş sezonun maç listesi ve maç dosyaları bir kez indirilir, açık sezonun listesi her çalışmada tek istekle yenilenir; ESPN'in hakem vermediği bitmiş maçlar için Transfermarkt hafta sayfası okunur. Geçmiş ilk kurulumda bir kez `sync_seriea_match_data --seasons 2019_20 ... 2026_27` ile doldurulur. Piyasa değeri: `fetch_transfermarkt_league --competition serie_a --skip-history`.
- Ligue 1 de 30 dakikada bir güncellenir: `deploy/crontab` her saat :10 ve :40'ta `sync_competition --competition ligue_1` çalıştırır. Bitmiş sezonun hafta listeleri ve maç belgeleri bir kez indirilir; açık sezonun takvimi ve haftaları her çalışmada yenilenir. Geçmiş ilk kurulumda bir kez `sync_ligue1_match_data --seasons 2019_20 ... 2026_27` ile doldurulur. Piyasa değeri, fotoğraf ve değer geçmişi: `fetch_transfermarkt_league --competition ligue_1 --history-workers 10`.
- `prospective_1x2_benchmark.py snapshot` periyodik çalışmalı, aksi halde ileriye dönük test kaydı boş kalır. `deploy/crontab`'a eklendi: `snapshot` 06:30 UTC, `score` 23:15 UTC. Script bir maç için günde yalnızca 1 tahmin kaydeder, bu yüzden kayıt maç günü sabahki (resmi kadro öncesi) tahmin olur.
- `run_full_pipeline.py` ağırdır, haftalık yeterli.

## GitHub Pages demo (`scripts/ops/`, `.github/workflows/pages.yml`)

Public static demo: the frontend is built with `VITE_STATIC_DATA=1` and every `/api/*` GET is read from JSON files exported by `scripts/ops/build_static_site.py` (no server runs).
- `build_static_site.py --out site [--season S] [--entity-seasons 2] [--competitions k] [--keep-existing]`: calls the real FastAPI app in-process and writes each read as `api/<path>/<sorted_query>.json`. Season-wide documents (teams, standings, fixtures, referees, stats, model audit) cover every stored season of every competition; match, team and referee documents the newest `--entity-seasons` seasons (for every national league including `/api/teams/manager-performance` of each team's manager in that season's staff file, the team profile's manager modal; the file is the manager's all-season record, so it follows the team files' refresh rule); player profiles every national league (Premier League and Bundesliga; the Bundesliga reads each player's seasons from `/api/players/compare-data`, inputs: its finished matches and Transfermarkt rows; market value history files keyed by the Transfermarkt id, `tm_id`, written only for players whose history is already stored in `player_market_value_history_cache`: the export never calls Transfermarkt (the endpoint downloads an uncached graph from the site's `ceapi`, up to 4 s a player; fill histories in bulk with `fetch_transfermarkt_league --history-workers 10`); a player without a stored history gets no file until it is stored, and the next export writes it because the file is still missing), per season the player has a match in. A national league with a model (Bundesliga, La Liga, Serie A) also gets `/api/predict` for every finished match of each closed season (`export_closed_season_predictions`: the same pre-match row the live page serves, features from earlier matches only), recorded as `predictions:<competition>:<season>` with the fingerprint of `models/production/<competition>/` (`models_digest`), so the files are written once and again only after the models change (first run: about 7,500 files, about 5 minutes after a 40-second table build per league). With `--keep-existing`, a closed season outside `--season` that was never backfilled gets its finished match pages (details, pre-match form and head-to-head, no predictions, team or referee files), a fresh fixture list, its season-wide documents (teams, standings, referees, season and week stats) only where missing (so a competition added later, such as the Bundesliga, gets its closed-season tables once and the Premier League keeps its existing files), the manager modal file of each PL team's manager that season and its player profiles once (national leagues: on every `--keep-existing` run each closed season's manager modal files, manager change file and team files (`export_team_files`: staff, team profiles, attacking leaders, tactics, stored transfers; score states only for the PL) are written once where missing, even for a season backfilled before, since those files arrived later), each file only if missing; `backfill:<competition>:<season>` in `api/_export_state.json` (signature `v<BACKFILL_VERSION>`, or the competition's own version in `BACKFILL_VERSION_BY_COMPETITION`) records it, so later runs skip it. A competition listed there (Bundesliga, v4: referees, stadiums and player statistics added after its first export) also gets each closed season's team profiles, staff and referee pages, and when its version is raised over an earlier backfill every one of those files is written again instead of kept. The first run after this costs about 3,300 match pages (UEFA ones fetched from the UEFA API) and about 3,300 profiles. `--keep-existing` keeps details and predictions of finished matches already exported, unless the match's signature (`MATCH_PAGE_VERSION` plus the mtime of its Opta `<match>_playerstats` file) differs from the one stored in `api/_export_state.json` under `match:<id>`: a finished page is written again when its player stats arrive or settle, and every finished page of the exported seasons once when `MATCH_PAGE_VERSION` is bumped (do that whenever the match detail payload or the match rating formula changes). It also refreshes per competition only what changed: when a competition season's inputs (fixtures, results, kickoff times, referee appointments, production models) are unchanged and the last refresh is under 24 hours old, team, referee and tactics files are kept and of the unplayed matches only those kicking off within 7 days are written again (lineups, referee). Premier League player profiles (about 6,000 files) follow the same rule for players with a current-season match (inputs: finished PL matches, `players_registry.json`, `player_match_logs.json`); closed-season profiles and players without a current-season match are written once. Signatures and refresh times live in `api/_export_state.json`. A pre-match run then writes about 160 files instead of about 6,000.
- `scripts/ops/publish_pages_data.sh` (`--full`): sets `COPYFILE_DISABLE=1` so macOS tar adds no `._*` files, uploads `data-lake.tar.gz` (`football.db` + `data/competitions`) to the `demo-data` release and dispatches `pages.yml`; `--full` also uploads a complete `static-api.tar.gz`. Run it where the data is synced after it changed; the first run needs `--full`.
- `pages.yml`: pushes to `frontend/**`, `src/api/**`, `src/analytics/**`, `models/production/**` or the export script, manual runs, and a 30-minute schedule whose zero-dependency gate skips the run unless a PL/UCL/UEL/Bundesliga/La Liga/Serie A/Ligue 1 match finished (`bl_completed`: finished matches in the DFL season feed; `ll_completed` / `sa_completed` / `l1_completed`: finished `esp.1` / `ita.1` / `fra.1` events of the last 7 days on the ESPN scoreboard), a PL kickoff is within 90 minutes or 12 hours passed (`sync-state.json` in the release). A manual or API dispatch runs in full, except with the input `gated=true`, which applies the same gate; an external cron-job.org job can use it (`POST /repos/<owner>/<repo>/actions/workflows/pages.yml/dispatches` with `{"ref":"main","inputs":{"gated":"true"}}`, every 10 minutes 15:00-23:59 Europe/Berlin; Madrid, Rome and Paris share the time zone, so the same job covers La Liga, Serie A and Ligue 1), so a finished Bundesliga, La Liga, Serie A or Ligue 1 (and UCL/UEL) match reaches the demo within about 10 minutes instead of waiting for GitHub's delayed schedule. Restores the lake and previous export, overlays the tracked `1x2_forecast_log.jsonl` (PL and, when tracked, each national league) and `manager_changes.json` from the checkout, syncs PL/UCL/UEL results and official lineups and every Bundesliga, La Liga, Serie A and Ligue 1 season (`sync_bundesliga_match_data`, `sync_laliga_match_data`, `sync_seriea_match_data`, `sync_ligue1_match_data`; files already in the lake are skipped; each league's Transfermarkt market values once, when the lake has none), then for the leagues with a model (Bundesliga, La Liga, Serie A, Ligue 1) logs the pre-kickoff forecasts of matches within 24 hours (`prospective_1x2_benchmark snapshot --competition <key> --horizon-hours 24`; runs are at most 12 hours apart), scores them, sends the Telegram pre-match, result and weekly messages (`telegram_notifier ... --competition <key>`) and commits the league logs and `reports/telegram_notified_league.json` to main, re-exports the current season, saves lake, export and state back and deploys with `VITE_BASE_PATH=/<repo>/`. The build job may run 120 minutes: a league's first export writes all its closed seasons once (the Bundesliga took about 29 minutes); a league's history is seeded into the lake with `publish_pages_data.sh` from a machine that already synced it, because a first download on the runner (La Liga: over 44 minutes) does not fit, and a run that times out saves nothing. Team transfer files are written only for (team, season) pairs already stored in `team_season_transfers_cache` (the export never scrapes Transfermarkt; fetch them where the data is synced, one request every few seconds, and publish the lake). The manager change file carries `competition` for the other leagues. Profiles of the other leagues read their season from `state._competition_squads_cache` (about 25 ms each, like the PL), so a league's first profile export no longer runs for hours. One-time setup: repo Settings > Pages > Source = GitHub Actions.
- `prematch_snapshot.yml` (dispatched every 10 minutes by the cron-job.org job `pl`, `*/10 10-22 * * *` in Europe/London time, with `mode=prematch`, `horizon_hours=1.5`, `only_confirmed_lineups=true`): a zero-dependency check first exits in seconds unless a PL kickoff within 1.5 hours is not yet frozen in `1x2_forecast_log.jsonl` (read through the contents API) or a match finished in the last 36 hours without a Telegram result; official XIs come about 75 minutes before kickoff, so a forecast is frozen and sent about 60-70 minutes before kickoff and a result is scored within about 10 minutes of the final whistle. It freezes forecasts shortly before kickoff with confirmed lineups, commits `1x2_forecast_log.jsonl` and dispatches `pages.yml`, as nbaModelApp's `snapshot.yml` does with its ledger (a push with `GITHUB_TOKEN` starts no workflow).
