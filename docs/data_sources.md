# Veri Kaynakları Haritası

**Güncelleme:** 3 Aralık 2026 (TheStatsAPI kullanımı bırakıldı; UCL/UEL ayrıntısı UEFA'nın ücretsiz açık verisinden gelir). Hangi turnuva için hangi veri nereden geliyor, hangi script çekiyor, ham dosya ve veritabanında nerede duruyor. Yeni bir kaynak ya da turnuva eklendiğinde bu dosya güncellenir.

Dizin düzeni ve ortam değişkenleri: [scripts_reference.md §0](scripts_reference.md). Script ayrıntıları: [scripts_reference.md](scripts_reference.md). Bu sayfanın sonunda turnuva veri script'lerinin kataloğu var.

## 1. Özet: veri türü x turnuva

| Veri | Premier League (39) | Şampiyonlar Ligi (2) | Avrupa Ligi (3) |
|---|---|---|---|
| Fikstür ve sonuç | PulseLive | UEFA maç API'si | UEFA maç API'si |
| Resmi puan durumu | Maçlardan hesaplanır | UEFA puan durumu API'si (eşitlik bozma kuralları dahil) | UEFA puan durumu API'si |
| Takım maç istatistiği | PulseLive | UEFA matchstats (sahip olma, pas, şut, tackle, mesafe...) | Aynı |
| xG | Yeni çekilmez; 3 Aralık 2026'ya kadar TheStatsAPI'den alınanlar saklı | UEFA xG yayımlamaz; eski TheStatsAPI değerleri saklı | Aynı |
| Kadro ve oyuncu maç verisi | PulseLive | UEFA kadro (anlık) + UEFA matchstats oyuncu istatistiği (dakika, gol, asist, şut, pas, tackle, mesafe, en yüksek hız; rating yok) | Aynı |
| Oyuncu maç istatistiği (Opta) | PulseLive `stats/player/<id>?fixtures=<maç>`: pas, ilerletme, büyük şans, top kapma, pas arası, ikili mücadele, top kaybı, hata, kalecilik, sahadayken yenen gol (xG yok). Yalnızca 5 Aralık 2026 ve sonrası başlayan maçlar | UEFA matchstats oyuncu istatistiği (yukarıda) | Aynı |
| Olay akışı / zaman akışı | PulseLive | UEFA (anlık, saklanmaz) | Aynı |
| Şut haritası | PulseLive (şut olayları) | Yok | Yok |
| Bahis oranları | Yeni çekilmez; 3 Aralık 2026'ya kadar alınan TheStatsAPI oranları saklı | Aynı (2024/25 ve sonrası saklı) | Aynı |
| Takım kadrosu, piyasa değeri | Transfermarkt (kamu API sarmalayıcı) | Kadro: sezondaki maç kadrolarında adı geçen herkes (UEFA); piyasa değeri yok | Aynı |
| Teknik direktör | PulseLive (resmi kadro) + elle doğrulanmış değişiklik dosyası | UEFA (son maç kadrosundaki teknik direktör) | Aynı |
| Hakem | PulseLive | UEFA | UEFA |
| Stadyum | PulseLive | UEFA | UEFA |
| Kulüp rozeti | Depodaki yerel dosyalar | UEFA CDN (bağlantı) | UEFA CDN (bağlantı) |
| Turnuva logosu | Resmi amblem, kırpılmış (`frontend/public/competitions`) | Aynı | Aynı |
| Tahmin modeli | Var (`models/production/premier_league/`) | Yok | Yok |

## 2. Turnuva turnuva

### Premier League (`competition_id` 39)
- **Sağlayıcı:** PulseLive (resmi veri). Fikstür, takım ve oyuncu maç istatistikleri, olay akışı, maç detayı, kadro.
- **Script:** `src/ingest/fetch_season_data.py` (tek sezon), `sync_season_data.py` (artımlı; düğmenin çalıştırdığı; biten maçlar için Opta oyuncu istatistiklerini de çeker: maç başına sahaya çıkan oyuncu sayısı kadar, yaklaşık 30 istek ve 1-2 saniye; `PLAYER_STATS_SINCE` = 5 Aralık 2026 öncesi doldurulmaz, başlama saatinden 4 saat önce çekilen dosya bir kez daha çekilir), `sync_prematch_lineups.py` (maç öncesi resmi kadrolar), `fetch_team_staff.py` (teknik kadro).
- **Ek kaynaklar:** piyasa değerleri `fetch_transfermarkt_market_values.py` (Transfermarkt, `transfermarkt-api.fly.dev`). TheStatsAPI xG ve oran içe aktarıcıları 3 Aralık 2026'da kaldırıldı; o güne kadar alınan xG (`external_match_xg`) ve oranlar (`external_match_odds`) veritabanında durur, yeni maçlar için gelmez.
- **Ham dosya:** `data/competitions/premier_league/raw/fixtures_<sezon>.json`, `raw/matches/<id>_{stats,stream,details}.json`.
- **İşlenmiş:** `processed/` altındaki parquet tabloları, özellikler, değerlendirme JSON'ları, tahmin günlüğü.
- **Veritabanı:** `matches` (`competition_id = 39`), `external_match_xg`, `external_match_odds`, `team_market_values`, `player_market_values`, `referees`.

### Şampiyonlar Ligi (2) ve Avrupa Ligi (3)
- **Fikstür, sonuç, puan durumu:** UEFA'nın herkese açık, anahtarsız API'leri (`match.uefa.com/v5/matches`, `standings.uefa.com/v1/standings`). Script: `src/ingest/sync_competition_data.py`. Eleme turları 9-13 sabit hafta numarasını taşır; eleme öncesi eleme turları (preliminary/qualifying) alınmaz. 2022/23-2023/24 sekiz gruplu grup aşaması, 2024/25 ve sonrası tek 36 takımlı lig aşaması.
- **Kadro ve olaylar (anlık):** UEFA `/lineups` ve `/events` uç noktaları, maç sayfası açılırken sorgulanır; veritabanına yazılmaz.
- **Takım ve oyuncu maç istatistikleri:** UEFA'nın uefa.com'un da kullandığı ücretsiz, anahtarsız `matchstats.uefa.com/v2/{team,player}-statistics/<maç>` uç noktaları ve kadro için `match.uefa.com/v5/matches/<maç>/lineups`. Script: `python3 -m src.ingest.sync_uefa_match_stats` (düğme `sync_competition` üzerinden çağırır). UEFA maç kimliği yerel maç kimliğiyle aynıdır, ad eşleme gerekmez. Ham yanıt maç başına ~1 MB olduğu için yalnızca kullanılan alanlar (takım başına ~30 sayı, oyuncu başına dakika, gol, asist, şut, pas, tackle, uzaklaştırma, top kazanma, kart, kurtarış, mesafe, en yüksek hız; kadrodan ad, forma, mevki, yaş, ülke, fotoğraf) saklanır (~35 KB). xG ve oyuncu notu UEFA verisinde yoktur. 2022/23'ten bu yana tüm bitmiş UCL/UEL maçları (1.568 maç) 3 Aralık 2026'da dolduruldu.
- **Kadro, teknik direktör:** sezon boyunca maç kadrolarında adı geçen oyuncular ve son maç kadrosundaki teknik direktör, aynı saklı yanıtlardan türetilir (`src/api/competition_squads.py`).
- **Ham dosya:** `data/competitions/<anahtar>/raw/uefa/{fixtures,standings}_<sezon>.json`, `raw/uefa/matches/<maç>_{team_stats,player_stats}.json`; eski `raw/thestatsapi/...` dosyaları arşiv olarak durur, okunmaz.
- **Veritabanı:** `matches` (`competition_id` 2/3, `stage`, `group_name`, `leg`, `advancing_team_id`, korner/şut/kart/faul toplamları...), `external_match_payloads` (sağlayıcı `UEFA`, türler `team_stats`, `player_stats`), `external_competition_payloads` (UEFA resmi tablo). Eski `TheStatsAPI` satırları silinmedi ama UCL/UEL okuyucuları artık yalnızca `UEFA` satırlarını kullanır.
- **Not:** Önceki sahte (rastgele üretilmiş) veri silindi; yalnızca bu kaynaklar kullanılır.

## 3. Dış servisler ve kurallar

| Servis | Ne için | Anahtar | Sınır ve notlar |
|---|---|---|---|
| UEFA maç ve puan durumu API'si | UCL/UEL fikstür, sonuç, kadro, olay, resmi tablo | Yok | Düz `Mozilla/5.0` kullanıcı aracısı çalışır; özel imza engellenir |
| UEFA matchstats (`matchstats.uefa.com/v2`) | UCL/UEL maç başına takım ve oyuncu istatistikleri | Yok | Ücretsiz; script 4 maçı aynı anda çeker, 429/5xx'te geri çekilip tekrar dener. Eski sezonlarda (ör. UEL 2022/23) mesafe ve hız alanları boş gelebilir |
| TheStatsAPI | Artık kullanılmıyor (3 Aralık 2026) | Anahtar kodda okunmaz | Daha önce indirilmiş dosyalar ve veritabanı satırları arşiv; ulusal lig yükleyicisi (`load_thestatsapi_league`) yalnızca bu saklı dosyaları okur |
| PulseLive | Premier League resmi verisi | Yok | |
| openfootball (`raw.githubusercontent.com/openfootball/football.json`) | Ulusal lig takvimi (isteğe bağlı) | Yok | Kamu malı (CC0) |
| TheSportsDB | Kulüp rozeti, lig logosu (isteğe bağlı) | Genel test anahtarı | Dakikada ~30 istek; sınırlandığında script bekler |
| Transfermarkt (kamu API sarmalayıcı) | PL piyasa değerleri | Yok | Hız sınırlı; 26 Ekim 2026'da `transfermarkt-api.fly.dev` 504 (upstream timeout) döndü |
| Transfermarkt (`www.transfermarkt.com`, sayfalar ve `ceapi/marketValueDevelopment/graph`) | İsteğe bağlı ulusal lig kulüp/oyuncu değeri ve tarihli değer geçmişi | Yok | Tarayıcı kullanıcı aracısı gerekir; hızlı istemciye 403/429 döner, script istekleri 2,5 sn aralıkla yapar ve indirilmiş dosyayı tekrar çekmez |

## 4. Karar günlüğü (neden böyle)

- **Sahte veri yok:** Gemini oturumundan kalan rastgele UCL/UEL verisi tamamen silindi.
- **TheStatsAPI bırakıldı (3 Aralık 2026):** Ücretli anahtar artık kullanılmıyor. UCL/UEL ayrıntısı UEFA'nın ücretsiz açık verisine taşındı; PL xG ve oran içe aktarımı ile ulusal lig indiricisi kaldırıldı. Sonuç: yeni maçlar için xG ve bahis oranı gelmez (ileriye dönük 1X2 testindeki piyasa karşılaştırması mevcut oranlarla sınırlı kalır), UCL/UEL'de oyuncu notu, şut haritası ve piyasa değeri yoktur.
- **Oranlar (geçmiş):** 2024/25 öncesi sezonlar için hiç çekilmedi.
- **Şut haritası:** Hiçbir turnuva, sezon ya da maç için yeni çekilmez (25 Ekim 2026 kararı). 1X2 modeli bu veriden beslenmiyor; takım düzeyindeki xG ve şut sayıları zaten istatistik yanıtında geliyor.
- **Tahmin modeli:** Yalnızca Premier League üretimde aktiftir. UCL/UEL için denenen yürüyen pencere modeli taban orandan iyi, ülke öncüllü Elo'dan ayırt edilemez, piyasadan kötü çıktığı için kaldırıldı.
- **Ortak piyasa değeri tabloları (`team_market_values`, `player_market_values`):** Çoklu turnuva şemasında `competition_id` taşır; PL ad eşlemeleri `competition_id = 39` ile sınırlandırılır (`ensure_market_value_tables`).
- **PL piyasa değeri sızıntısı (26 Ekim 2026):** PL'nin sezon satırları da sezon sonu değerlemesidir ve 1X2 modelinde maç öncesi özellik olarak kullanılır. Etki tavanı küçük olduğu için tarihli değerlerle yeniden üretim yapılmadı; PL Transfermarkt çekimi durduruldu (kısmi ham dosyalar `data/competitions/premier_league/raw/transfermarkt/`, kullanılmıyor). Ayrıntı: `docs/reports/models/outcome_1x2_model.md` §4.
- **Tek veritabanı:** `data/football.db` ortaktır (PL takım sayfalarında Avrupa maçlarını birleştirmek için); ham veri ise turnuva klasörlerinde dosya olarak tutulur.

## 5. Yeni bir lig eklerken

1. `config/competitions.yaml`: kimlik (benzersiz), sağlayıcı, `provider_competition_id`, bölgeler, varsa `schedule_source`.
2. Yeni ulusal lig verisi indiren bir kaynak şu an yok (TheStatsAPI indiricisi 3 Aralık 2026'da kaldırıldı). Önceden indirilmiş `raw/thestatsapi/` dosyaları varsa `fetch_openfootball_schedule` ile tam takvimi al, `fetch_team_badges --league-id` ile rozetleri indir; piyasa değeri için `transfermarkt_code` ekleyip `fetch_transfermarkt_league` çalıştır.
3. `load_thestatsapi_league` ile saklı dosyaları yükle; kimlik çakışması koruması (`assert_ids_free`) çalışır.
4. `frontend/src/context/competitionState.js` içine turnuvayı ekle (`kind`, `hasModel`, `hasAudit`, `richData`, `syncKinds`) ve `index.css` içine vurgu rengini.
5. Bu dosyayı ve [artifact_registry.md](artifact_registry.md) girdilerini güncelle.

## 6. Script kataloğu: turnuva verisi için eklenenler

Hepsi `--help` ile kullanım, girdi, çıktı ve gereksinimi yazar. Hepsinin dizinini `python3 -m src.ingest --help` da listeler.

| Komut | Ne işe yarar | Anahtar | Yazdığı yer |
|---|---|---|---|
| `python3 -m src.ingest.sync_competition --competition <anahtar> --season <sezon>` | "Veri güncelle" düğmesinin UCL/UEL için çalıştırdığı boru hattı: UEFA fikstür, sonuç ve tablo, ardından istatistiği eksik bitmiş maçların takım ve oyuncu istatistikleri; UEFA'nın henüz yayımlamadığı maçları `warnings` ile bildirir | Gerekmez | Ham dosyalar ve `football.db` |
| `python3 -m src.ingest.sync_uefa_match_stats --competition <anahtar> --season <sezon\|all> [--refresh] [--workers 4]` | Bitmiş UCL/UEL maçlarının takım ve oyuncu istatistiklerini UEFA'nın açık verisinden çeker; kayıtlı maçları atlar | Gerekmez | `football.db`, `raw/uefa/matches/` |
| `python3 -m src.ingest.load_thestatsapi_league --competition <anahtar> [--seasons ...]` | Önceden indirilmiş TheStatsAPI dosyalarını ağ kullanmadan veritabanına yükler | Gerekmez | `football.db` |
| `python3 -m src.ingest.fetch_openfootball_schedule --competition <anahtar>` | Tam sezon takvimini indirir (yayınlanmamış haftalar için) | Gerekmez | `raw/openfootball/` |
| `python3 -m src.ingest.fetch_team_badges --competition <anahtar> [--league-id <id>]` | Kulüp rozetlerini ve lig logosunu indirir | Gerekmez (test anahtarı) | `frontend/public/badges/`, `frontend/public/competitions/` |
| `python3 -m src.ingest.fetch_transfermarkt_league --competition <anahtar> [--seasons ...] [--skip-history] [--offline]` | Transfermarkt'tan sezon sezon kulüp ve oyuncu piyasa değerlerini ve oyuncuların tarihli değer geçmişini indirir ve yükler; `--offline` yalnızca diskteki dosyaları yükler, `--download-only` veritabanına yazmaz | Gerekmez | `raw/transfermarkt/`, `football.db` |
| `python3 -m src.ingest.sync_competition_data --competition <anahtar> --season <sezon>` | Fikstür, sonuç ve resmi tabloyu veritabanına yazar (UEFA kupaları için UEFA'dan, ligler için kaydedilmiş dosyalardan) | Gerekmez | `football.db`, `raw/uefa/` |
| `python3 -m src.ingest.export_competition_raw` | Tek seferlik: veritabanındaki UCL/UEL TheStatsAPI kayıtlarını dosyalara döker, UEFA yanıtlarını yeniden çekip kaydeder | Gerekmez | `raw/uefa/`, `raw/thestatsapi/` |
| `python3 -m src.models.train_league_counts --competition <anahtar>` | Ulusal lig korner, taç, ofsayt, kart ve kurtarış sayım modellerini PL ile aynı kapılarla eğitir, rapor JSON'u ve üretim dosyalarını yazar | Gerekmez | `reports/models/`, `models/production/<anahtar>/` |
| `python3 -m src.models.train_league_model --competition <anahtar>` | Ulusal lig 1X2 ve gol modelini walk-forward eğitir, kıyaslar, rapor ve üretim dosyası yazar | Gerekmez | `reports/models/`, `models/production/<anahtar>/` |
| `python3 research/box_features_ablation.py` | PL 1X2 modelinde ceza sahası giriş ve dokunuş özelliklerinin dış sezon ablasyonu | Gerekmez | `reports/experiments/` |

Yardımcı modüller (komut satırı yok): `src/ingest/raw_store.py` (ham dosya yolları, atomik yazma, turnuva kilidi), `src/ingest/club_names.py` (kulüp adı eşleme), `src/ingest/statsapi_store.py` (saklı TheStatsAPI dosyalarının toplam ve oran yazıcıları), `src/ingest/providers/uefa.py`, `src/ingest/providers/thestatsapi_league.py` (sağlayıcılar), `src/api/uefa_match_details.py`, `src/api/statsapi_match_details.py` (maç sayfası), `src/api/competition_squads.py`, `src/api/competition_stats.py`, `src/api/european_fixtures.py`, `src/api/knockout.py`.
