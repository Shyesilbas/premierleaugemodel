# Veri Kaynakları Haritası

**Güncelleme:** 7 Aralık 2026 (La Liga eklendi: laliga.com sayfaları ve ESPN; Bundesliga eklendi: DFL ve ESPN açık verisi; 3 Aralık 2026'da TheStatsAPI kullanımı bırakıldı, UCL/UEL ayrıntısı UEFA'nın ücretsiz açık verisinden gelir). Hangi turnuva için hangi veri nereden geliyor, hangi script çekiyor, ham dosya ve veritabanında nerede duruyor. Yeni bir kaynak ya da turnuva eklendiğinde bu dosya güncellenir.

Dizin düzeni ve ortam değişkenleri: [scripts_reference.md §0](scripts_reference.md). Script ayrıntıları: [scripts_reference.md](scripts_reference.md). Bu sayfanın sonunda turnuva veri script'lerinin kataloğu var.

## 1. Özet: veri türü x turnuva

| Veri | Premier League (39) | Şampiyonlar Ligi (2) | Avrupa Ligi (3) | Bundesliga (78) | La Liga (140) |
|---|---|---|---|---|---|
| Fikstür ve sonuç | PulseLive | UEFA maç API'si | UEFA maç API'si | DFL (`wapp.bapi.bundesliga.com`), 2017/18'den | laliga.com hafta sayfaları (`__NEXT_DATA__`), 2019/20'den |
| Resmi puan durumu | Maçlardan hesaplanır | UEFA puan durumu API'si (eşitlik bozma kuralları dahil) | UEFA puan durumu API'si | Maçlardan hesaplanır | Maçlardan hesaplanır |
| Takım maç istatistiği | PulseLive | UEFA matchstats (sahip olma, pas, şut, tackle, mesafe...) | Aynı | DFL (korner, ofsayt, faul, isabetli/isabetsiz şut, pas, sahip olma, ikili mücadele, mesafe, sprint) + ESPN (toplam şut, kart, kurtarış, orta, uzun top, tackle, pas arası, uzaklaştırma); 2019/20'den | LaLiga maç sayfası Opta toplamları (PL ile aynı anahtarlar: korner, taç, şut, pas, tackle, ikili mücadele, kurtarış, PPDA...; 2023/24'ten); öncesi ESPN (taç yok) |
| xG | Yeni çekilmez; 3 Aralık 2026'ya kadar TheStatsAPI'den alınanlar saklı | UEFA xG yayımlamaz; eski TheStatsAPI değerleri saklı | Aynı | DFL (resmi, 2021/22'den; öncesi 0 gelir, saklanmaz) | Yok (ücretsiz kaynak bulunamadı) |
| Kadro ve oyuncu maç verisi | PulseLive | UEFA kadro (anlık) + UEFA matchstats oyuncu istatistiği (dakika, gol, asist, şut, pas, tackle, mesafe, en yüksek hız; rating yok) | Aynı | DFL kadro (diziliş, teknik direktör, fotoğraf) + ESPN oyuncu temel istatistiği (gol, asist, şut, faul, kart, kurtarış); dakika değişikliklerden türetilir. Sezon kadrosu, oyuncu profili, karşılaştırma ve istatistik sekmesi bunlardan türetilen UEFA biçimindeki `BUNDESLIGA` `player_stats` kayıtlarını okur; puan PL formülüyle hesaplanır | ESPN oyuncu temel istatistiği + LaLiga maç sayfası kadrosu (diziliş, kaptan, teknik direktör, fotoğraf; 2023/24'ten); türetilmiş `LALIGA` `player_stats` kayıtları |
| Oyuncu maç istatistiği (Opta) | PulseLive `stats/player/<id>?fixtures=<maç>`: pas, ilerletme, büyük şans, top kapma, pas arası, ikili mücadele, top kaybı, hata, kalecilik, sahadayken yenen gol (xG yok). Yalnızca 5 Aralık 2026 ve sonrası başlayan maçlar | UEFA matchstats oyuncu istatistiği (yukarıda) | Aynı | Yok | Yok |
| Olay akışı / zaman akışı | PulseLive | UEFA (anlık, saklanmaz) | Aynı | ESPN (gol, asist, kart, değişiklik; saklanır) | ESPN (saklanır) |
| Şut haritası | PulseLive (şut olayları) | Yok | Yok | Yok | Yok |
| Bahis oranları | Yeni çekilmez; 3 Aralık 2026'ya kadar alınan TheStatsAPI oranları saklı | Aynı (2024/25 ve sonrası saklı) | Aynı | ESPN (DraftKings 1X2 ve Ü/A 2.5 açılış/kapanış; yalnızca yakın sezonlar) | ESPN (DraftKings; yalnızca yakın sezonlar) |
| Takım kadrosu, piyasa değeri | Transfermarkt (kamu API sarmalayıcı) | Kadro: sezondaki maç kadrolarında adı geçen herkes (UEFA); piyasa değeri yok | Aynı | Kadro: sezondaki maç kadrolarında adı geçen herkes (ESPN + DFL); piyasa değeri, yaş ve uyruk Transfermarkt'tan (`fetch_transfermarkt_league`, `transfermarkt_code: L1`; oyuncu kulüp içinde adla eşlenir) | Kadro: maç kadrolarında adı geçen herkes (ESPN); piyasa değeri, yaş, uyruk Transfermarkt (`transfermarkt_code: ES1`) |
| Teknik direktör | PulseLive (resmi kadro) + elle doğrulanmış değişiklik dosyası | UEFA (son maç kadrosundaki teknik direktör) | Aynı | DFL maç kadrosu | LaLiga maç sayfası (2023/24'ten) |
| Hakem | PulseLive | UEFA | UEFA | DFL maç günü akışı (`/en/.../matchdays/<DFL-DAY>.json`, 2019/20'den; `Dr.` unvanı atılır) | laliga.com hafta sayfası (rol 5, `Árbitro Principal`; 2019/20'den); sayfada yoksa ESPN (2025/26'da 15 maç) |
| Stadyum | PulseLive | UEFA | UEFA | DFL maç günü akışı (o sezondaki adıyla); yoksa ESPN. Seyirci sayısı ESPN | laliga.com hafta sayfası; yoksa ESPN. Seyirci ESPN |
| Kulüp rozeti | Depodaki yerel dosyalar | UEFA CDN (bağlantı) | UEFA CDN (bağlantı) | DFL CDN (`assets.bundesliga.com`, bağlantı) | LaLiga CDN (`assets.laliga.com`, bağlantı) |
| Turnuva logosu | Resmi amblem, kırpılmış (`frontend/public/competitions`) | Aynı | Aynı | Resmi amblem, yazısız kırpılmış (`frontend/public/competitions/bundesliga.svg`, Wikipedia) | Resmi amblem, yazısız kırpılmış (`frontend/public/competitions/la_liga.svg`, Wikimedia Commons) |
| Tahmin modeli | Var (`models/production/premier_league/`) | Yok | Yok | Yok (veri hazır; taç özelliği olmadan eğitilebilir) | Yok |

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

### Bundesliga (`competition_id` 78)
- **Sağlayıcılar:** iki herkese açık, anahtarsız JSON akışı; her biri güçlü olduğu alan için kullanılır.
  - **DFL** (`wapp.bapi.bundesliga.com`, bundesliga.com'un arkasındaki resmi akış): sezon fikstürü ve sonuçlar (`.../seasons/<DFL-SEA-...>/matches.json`, 2017/18'den), maç başına `stats.json` (xG 2021/22'den, korner, ofsayt, faul, isabetli/isabetsiz şut, pas, pas isabeti, sahip olma, ikili mücadele, mesafe ve sprint 2020/21'den, DFL kazanma olasılığı 2022/23'ten) ve `lineup.json` (ilk 11 ve yedekler, diziliş, teknik direktör, fotoğraf); İngilizce maç günü akışı (`/en/DFL-COM-000001/seasons/<sezon>/matchdays/<DFL-DAY>.json`) her maçın hakemini ve stadyumunu verir.
  - **ESPN** (`site.api.espn.com`, lig `ger.1`): günlük `scoreboard` ile maç eşleme, maç başına `summary` (28 takım istatistiği, kart, kurtarış, oyuncu temel istatistiği, olay akışı, stadyum, seyirci; yakın maçlarda DraftKings açılış/kapanış 1X2 ve Ü/A 2.5).
- **Kimlikler:** DFL kimlikleri (`DFL-MAT-J043GB`, `DFL-CLU-00000G`) son ekleri 36 tabanında sayıdır; yerel kimlik `match_id = 3_000_000_000 + sayı`, `team_id = 30_000_000 + sayı` (PL, UEFA ve ulusal lig aralıklarıyla çakışmaz).
- **Eşleme:** ESPN maçı DFL maçıyla başlama saati (3 saat pencere) ve skorla eşlenir; kalan eşitlikte kulüp adı benzerliği karar verir. Skor tutmayan maçlar için ikinci aşamada iki kulüp adı da güçlü eşleşiyorsa (benzerlik en az 0,9) skor aranmaz: masa başında değişen sonuçlar (Union Berlin - Bochum 2024/25: sahada 1-1, tescil 0-2) DFL'de oynanan, ESPN'de tescil edilen skorla durur. Eşleme `raw/espn/event_map.json` içinde saklanır. 7 Aralık 2026 tam çekiminde 2.250/2.250 maç eşleşti.
- **Script:** `python3 -m src.ingest.sync_bundesliga_match_data --seasons <sezon...> [--workers 4] [--rederive]` (fikstür + istatistik + hakem; diskteki dosyaları tekrar çekmez; `--rederive` türetilmiş oyuncu ve takım kayıtlarını diskteki dosyalardan yeniden kurar), "Veri güncelle" düğmesi `sync_competition` üzerinden aynı işi tek sezon için yapar. Piyasa değeri: `python3 -m src.ingest.fetch_transfermarkt_league --competition bundesliga --skip-history` (PL gibi elle; Pages iş akışı veri gölünde Bundesliga değeri yoksa bir kez çalıştırır).
- **Hakem ve stadyum:** maçları bitmiş maç günü bir kez indirilip `raw/dfl/matchdays/<DFL-DAY>.json` olarak saklanır; açık maç günü, sonraki maçı en çok 10 gün uzaktaysa her çalışmada yeniden okunur (hakemler maçtan birkaç gün önce açıklanır).
- **Ham dosya:** `data/competitions/bundesliga/raw/dfl/fixtures_<sezon>.json`, `raw/dfl/matches/<maç>_{stats,lineup}.json`, `raw/espn/matches/<maç>_summary.json` (kırpılmış, ~26 KB), `raw/espn/scoreboard/<gün>.json`, `raw/espn/event_map.json`, `raw/dfl/matchdays/<DFL-DAY>.json`, `raw/transfermarkt/` (kulüp ve kadro sayfaları).
- **Veritabanı:** `matches` (`competition_id = 78`; korner, şut, isabetli şut, kurtarış, faul, kart, xG, hakem, stadyum), `external_match_payloads` (sağlayıcı `DFL` türler `stats`, `lineup`; sağlayıcı `ESPN` tür `summary`; türetilmiş sağlayıcı `BUNDESLIGA` türler `player_stats`, `team_stats`: UEFA ile aynı biçim, oyuncu kimliği ESPN sporcu kimliği, takım kimliği yerel kimlik), `external_match_odds` (sağlayıcı `ESPN`, bahisçi DraftKings), `team_market_values` ve `player_market_values` (`competition_id = 78`).
- **Eksikler:** taç atışı (taç modeli taşınamaz), Opta düzeyinde oyuncu istatistiği (oyuncu başına pas, xG, tackle, mesafe yok), şut haritası, eski sezon oranları. football-data.co.uk Türkiye'de erişime kapalı (Spor Toto kararı), Understat erişilemiyor, Sofascore/FotMob otomatik istemciye kapalı; bu yüzden kullanılmadı.

### La Liga (`competition_id` 140)
- **Sağlayıcılar:** anahtarsız iki kaynak.
  - **laliga.com** (Next.js sitesi; her sayfa verisini `<script id="__NEXT_DATA__">` içinde taşır): hafta sayfası `/en-GB/laliga-easports/results/<2019-20>/gameweek-<N>` (sezon başına 38 sayfa; maç, skor, durum, stadyum, `persons_role` içinde hakem rol 5, VAR 9, AVAR 10) ve maç sayfası `/en-GB/match/<slug>` (2023/24'ten; 135-170 Opta takım toplamı PL adlarıyla, kadro, diziliş, kaptan, teknik direktör, 64x64 fotoğraf). Daha eski maç sayfaları 404 döner; bu maçlar `raw/laliga/match_pages_missing.json` içinde hatırlanır ve tekrar istenmez. Sitenin içine gömülü anahtarla çalışan resmi `apim.laliga.com` API'si kullanılmaz.
  - **ESPN** (`site.api.espn.com`, lig `esp.1`): Bundesliga ile aynı kod (`src/ingest/espn_soccer.py`): maç eşleme, `summary` (oyuncu temel istatistiği, olay akışı, takım istatistiği, stadyum, seyirci, hakem 2022/23'ten, yakın sezonlarda DraftKings oranları).
- **Kimlikler:** `match_id = 6_000_000_000 + LaLiga maç kimliği`, `team_id = 60_000_000 + LaLiga kulüp kimliği`.
- **Önbellek:** biten hafta sayfası bir kez okunur (`raw/laliga/gameweeks/<sezon>/<NN>.json`); açık hafta, sonraki maçı en çok 10 gün uzaktaysa ya da kopyası 24 saatten eskiyse yeniden okunur (bir günden eski ertelenmiş maç yalnızca 24 saat kuralına girer). Maç sayfası ve ESPN özeti diskteyse tekrar çekilmez. Tüm istekler 4 paralel.
- **Script:** `python3 -m src.ingest.sync_laliga_match_data --seasons <sezon...> [--workers 4] [--rederive]`; "Veri güncelle" düğmesi ve sunucu cron'u `sync_competition --competition la_liga` ile tek sezonu çalıştırır. Piyasa değeri: `python3 -m src.ingest.fetch_transfermarkt_league --competition la_liga --skip-history`.
- **Ham dosya:** `data/competitions/la_liga/raw/laliga/fixtures_<sezon>.json`, `raw/laliga/gameweeks/<sezon>/<NN>.json`, `raw/laliga/matches/<maç>_match.json`, `raw/espn/matches/<maç>_summary.json`, `raw/espn/scoreboard/<gün>.json`, `raw/espn/event_map.json`, `raw/transfermarkt/`.
- **Veritabanı:** `matches` (`competition_id = 140`; korner, taç 2023/24'ten, şut, isabetli şut, kurtarış, faul, kart, hakem, stadyum), `external_match_payloads` (sağlayıcı `LALIGA` tür `match`; `ESPN` tür `summary`; türetilmiş `LALIGA` türler `player_stats`, `team_stats`), `external_match_odds` (`ESPN`), `team_market_values` / `player_market_values` (`competition_id = 140`).
- **Eksikler:** xG (Understat hata sayfası, FBref ve worldfootball 403), 2023/24 öncesi Opta takım istatistiği, taç, teknik direktör ve oyuncu fotoğrafı; ESPN'de yedekler `SUB` konumuyla gelir, sezon kadrosunda oyuncunun en sık adı geçtiği konum kullanılır.

## 3. Dış servisler ve kurallar

| Servis | Ne için | Anahtar | Sınır ve notlar |
|---|---|---|---|
| UEFA maç ve puan durumu API'si | UCL/UEL fikstür, sonuç, kadro, olay, resmi tablo | Yok | Düz `Mozilla/5.0` kullanıcı aracısı çalışır; özel imza engellenir |
| UEFA matchstats (`matchstats.uefa.com/v2`) | UCL/UEL maç başına takım ve oyuncu istatistikleri | Yok | Ücretsiz; script 4 maçı aynı anda çeker, 429/5xx'te geri çekilip tekrar dener. Eski sezonlarda (ör. UEL 2022/23) mesafe ve hız alanları boş gelebilir |
| TheStatsAPI | Artık kullanılmıyor (3 Aralık 2026) | Anahtar kodda okunmaz | Daha önce indirilmiş dosyalar ve veritabanı satırları arşiv; ulusal lig yükleyicisi (`load_thestatsapi_league`) yalnızca bu saklı dosyaları okur |
| PulseLive | Premier League resmi verisi | Yok | |
| DFL (`wapp.bapi.bundesliga.com`) | Bundesliga fikstür, sonuç, takım istatistiği, xG, kadro | Yok | Tarayıcı kullanıcı aracısı; istek ~0,15 sn; script 4 paralel istek kullanır, 429/5xx'te geri çekilir |
| laliga.com (sayfalar, `__NEXT_DATA__`) | La Liga fikstür, sonuç, hakem, stadyum, Opta takım istatistiği, kadro | Yok | Tarayıcı kullanıcı aracısı; 4 paralel istek, 429/5xx'te geri çekilir; maç sayfası 2023/24'ten |
| ESPN (`site.api.espn.com`, `ger.1`, `esp.1`) | Bundesliga ve La Liga maç eşleme, kart, kurtarış, olay akışı, oyuncu temel istatistiği, stadyum, oran | Yok | Belgelenmemiş açık uç nokta; tarih aralığı sorgusu desteklenmez, gün gün sorgulanır |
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
| `python3 -m src.ingest.sync_competition --competition <anahtar> --season <sezon>` | "Veri güncelle" düğmesinin PL dışı turnuvalar için çalıştırdığı boru hattı: UCL/UEL'de UEFA fikstür, sonuç ve tablo, ardından istatistiği eksik bitmiş maçların takım ve oyuncu istatistikleri; Bundesliga'da `sync_bundesliga_match_data`, La Liga'da `sync_laliga_match_data` (tek sezon); henüz yayımlanmamış maçları `warnings` ile bildirir | Gerekmez | Ham dosyalar ve `football.db` |
| `python3 -m src.ingest.sync_uefa_match_stats --competition <anahtar> --season <sezon\|all> [--refresh] [--workers 4]` | Bitmiş UCL/UEL maçlarının takım ve oyuncu istatistiklerini UEFA'nın açık verisinden çeker; kayıtlı maçları atlar | Gerekmez | `football.db`, `raw/uefa/matches/` |
| `python3 -m src.ingest.sync_bundesliga_match_data --seasons <sezon...> [--workers 4] [--rederive]` | Bundesliga fikstür ve sonuçları (DFL), bitmiş maçların DFL istatistik/kadro ve ESPN özet dosyaları, hakem ve stadyum (DFL maç günü akışı), türetilmiş oyuncu/takım istatistikleri, toplamlar ve DraftKings oranları; diskteki dosyaları tekrar çekmez | Gerekmez | `raw/dfl/`, `raw/espn/`, `football.db` |
| `python3 -m src.ingest.sync_laliga_match_data --seasons <sezon...> [--workers 4] [--rederive]` | La Liga fikstür, sonuç, hakem ve stadyum (laliga.com hafta sayfaları), bitmiş maçların LaLiga maç sayfası (2023/24'ten) ve ESPN özeti, türetilmiş oyuncu/takım istatistikleri, toplamlar ve oranlar; diskteki dosyaları tekrar çekmez | Gerekmez | `raw/laliga/`, `raw/espn/`, `football.db` |
| `python3 -m src.ingest.load_thestatsapi_league --competition <anahtar> [--seasons ...]` | Önceden indirilmiş TheStatsAPI dosyalarını ağ kullanmadan veritabanına yükler | Gerekmez | `football.db` |
| `python3 -m src.ingest.fetch_openfootball_schedule --competition <anahtar>` | Tam sezon takvimini indirir (yayınlanmamış haftalar için) | Gerekmez | `raw/openfootball/` |
| `python3 -m src.ingest.fetch_team_badges --competition <anahtar> [--league-id <id>]` | Kulüp rozetlerini ve lig logosunu indirir | Gerekmez (test anahtarı) | `frontend/public/badges/`, `frontend/public/competitions/` |
| `python3 -m src.ingest.fetch_transfermarkt_league --competition <anahtar> [--seasons ...] [--skip-history] [--offline]` | Transfermarkt'tan sezon sezon kulüp ve oyuncu piyasa değerlerini ve oyuncuların tarihli değer geçmişini indirir ve yükler; `--offline` yalnızca diskteki dosyaları yükler, `--download-only` veritabanına yazmaz | Gerekmez | `raw/transfermarkt/`, `football.db` |
| `python3 -m src.ingest.sync_competition_data --competition <anahtar> --season <sezon>` | Fikstür, sonuç ve resmi tabloyu veritabanına yazar (UEFA kupaları için UEFA'dan, ligler için kaydedilmiş dosyalardan) | Gerekmez | `football.db`, `raw/uefa/` |
| `python3 -m src.ingest.export_competition_raw` | Tek seferlik: veritabanındaki UCL/UEL TheStatsAPI kayıtlarını dosyalara döker, UEFA yanıtlarını yeniden çekip kaydeder | Gerekmez | `raw/uefa/`, `raw/thestatsapi/` |
| `python3 -m src.models.train_league_counts --competition <anahtar>` | Ulusal lig korner, taç, ofsayt, kart ve kurtarış sayım modellerini PL ile aynı kapılarla eğitir, rapor JSON'u ve üretim dosyalarını yazar | Gerekmez | `reports/models/`, `models/production/<anahtar>/` |
| `python3 -m src.models.train_league_model --competition <anahtar>` | Ulusal lig 1X2 ve gol modelini walk-forward eğitir, kıyaslar, rapor ve üretim dosyası yazar | Gerekmez | `reports/models/`, `models/production/<anahtar>/` |
| `python3 research/box_features_ablation.py` | PL 1X2 modelinde ceza sahası giriş ve dokunuş özelliklerinin dış sezon ablasyonu | Gerekmez | `reports/experiments/` |

Yardımcı modüller (komut satırı yok): `src/ingest/raw_store.py` (ham dosya yolları, atomik yazma, turnuva kilidi), `src/ingest/club_names.py` (kulüp adı eşleme), `src/ingest/statsapi_store.py` (saklı TheStatsAPI dosyalarının toplam ve oran yazıcıları), `src/ingest/providers/uefa.py`, `src/ingest/providers/bundesliga.py`, `src/ingest/providers/laliga.py`, `src/ingest/providers/thestatsapi_league.py` (sağlayıcılar), `src/ingest/espn_soccer.py` ve `src/ingest/public_feeds.py` (ortak ESPN ve açık akış istemcisi), `src/ingest/derived_payloads.py` (UEFA biçiminde türetilmiş oyuncu/takım kayıtları), `src/api/uefa_match_details.py`, `src/api/bundesliga_match_details.py`, `src/api/laliga_match_details.py`, `src/api/opta_team_stats.py`, `src/api/statsapi_match_details.py` (maç sayfası), `src/api/competition_squads.py`, `src/api/competition_stats.py`, `src/api/european_fixtures.py`, `src/api/knockout.py`.
