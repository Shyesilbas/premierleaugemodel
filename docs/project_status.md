# Project Status

**Snapshot:** 7 Aralık 2026  
**Belgeler:** [Veri kaynakları haritası](data_sources.md) · [README](../README.md) · [Rapor Merkezi](../reports/README.md) · [Ana Rapor](reports/premier_league_models_comprehensive_report.md) · [Model Raporları](reports/models/) · [Model Benchmarks](../reports/model_benchmarks.md)

---

## 1. Veri

| Kalem | Değer |
| :--- | :--- |
| Fikstür (Premier League) | 3.040 (8 sezon: 2019/20–2026/27) |
| Oynanmış maç | 2.790 · 2026/27: 130/380 (kilitli sezon, yalnızca raporlanır) |
| Sağlayıcı xG kapsamı (2026/27) | 176 maç (`external_match_xg`) |
| Özellik tablosu | `data/competitions/premier_league/processed/features_matches_all.parquet` (`3.040` satır, `747` sütun) |
| İleriye dönük tahmin kaydı | `data/competitions/premier_league/processed/1x2_forecast_log.jsonl`: 241 kayıt (`reports/prospective_1x2_scorecard.json` 3 Aralık 2026 itibarıyla güncellendi; son 14 gün için 21 yeni maç-öncesi tahmin eklendi) |

### Avrupa kupaları (yalnızca veri, model yok)

| Turnuva | Satır | Oynanmış | Kaynak |
| :--- | :--- | :--- | :--- |
| Şampiyonlar Ligi (`competition_id` 2) | 772 | 700 | UEFA herkese açık API (fikstür, sonuç, kadro, olay, puan durumu) + TheStatsAPI (istatistik, xG, oyuncu, şut haritası, kadro/piyasa değeri) |
| Avrupa Ligi (`competition_id` 3) | 804 | 732 | Aynı |

### Bundesliga (veri + model)

| Turnuva | Satır | Oynanmış | Kaynak |
| :--- | :--- | :--- | :--- |
| Bundesliga (`competition_id` 78) | 2.448 | 2.250 | DFL açık akışı (fikstür, sonuç, hakem, stadyum, takım istatistiği, xG 2021/22'den, kadro) + Transfermarkt (piyasa değeri) + ESPN (kart, kurtarış, olay akışı, oyuncu temel istatistiği, stadyum, DraftKings oranları: 287 maç) |

Sezonlar 2019/20–2026/27 (7 Aralık 2026'da 8 sezon tek seferde indirildi: 4 paralel istekle birkaç dakika, ham dosyalar 138 MB). Her oynanmış maçta DFL `stats`/`lineup` ve ESPN `summary` var; bunlardan türetilen `BUNDESLIGA` `player_stats`/`team_stats` kayıtlarıyla oyuncu listesi, oyuncu profili (sezon kayıtları ve PL formülüyle puan), karşılaştırma (1.852 oyuncu), kulüp kadrosu, teknik direktör ve istatistik sekmesi PL ile aynı biçimde çalışır. Hakem ve stadyum DFL maç günü akışından: 2.250 oynanmış maçın hepsinde hakem var (8 sezonda 37 hakem). Transfermarkt'tan 144 kulüp-sezon ve 4.731 oyuncu piyasa değeri (yaş, uyruk dahil; 7 Aralık 2026, değer geçmişi çekilmedi). Taç verisi ve oyuncu başına Opta istatistiği (pas, xG, tackle, mesafe) yok. Union Berlin - Bochum (2024/25, 14 Aralık 2024) DFL akışında sahada biten 1-1 ile durur; masa başında 0-2 tescil edildiği için resmi tablo ile 2024/25 puan durumunda bu iki takımda fark vardır.

### La Liga (veri + model)

| Turnuva | Satır | Oynanmış | Kaynak |
| :--- | :--- | :--- | :--- |
| La Liga (`competition_id` 140) | 3.040 | 2.810 | laliga.com hafta sayfaları (fikstür, sonuç, hakem, stadyum, rozet) + LaLiga maç sayfaları (Opta takım istatistiği, kadro, diziliş, kaptan, teknik direktör, fotoğraf; 2023/24'ten) + ESPN (oyuncu temel istatistiği, olay akışı, 2023/24 öncesi takım istatistiği, DraftKings oranları: 391 maç) + Transfermarkt (piyasa değeri) |

Sezonlar 2019/20–2026/27 (7 Aralık 2026'da tek seferde indirildi; LaLiga maç sayfası ilk istekte ~7 sn sürdüğü için 2023/24 sonrası 4, sonra 10 paralel istekle; ham dosyalar 133 MB). Oynanmış 2.810 maçın hepsi ESPN ile eşleşti (2025/26 30. haftası saatsiz yayımlandığı için gün içinde skor ve adla eşlenir) ve hepsinde hakem var (8 sezonda 37 hakem; LaLiga'nın hakem yazmadığı 2025/26'daki 15 maçta ESPN'den). Taç ve Opta takım istatistiği 1.290 maçta (2023/24'ten). Türetilmiş `LALIGA` `player_stats`/`team_stats` ile oyuncu listesi, profil, karşılaştırma (2.295 oyuncu), kulüp kadrosu ve istatistik sekmesi PL ile aynı biçimde çalışır. Transfermarkt'tan 160 kulüp-sezon ve 5.408 oyuncu piyasa değeri (7 Aralık 2026, değer geçmişi çekilmedi; 20 kulübün hepsi her sezon eşleşti, "R. Racing Club" = Racing Santander). xG yok (ücretsiz kaynak bulunamadı).

### Serie A (veri + model)

| Turnuva | Satır | Oynanmış | Kaynak |
| :--- | :--- | :--- | :--- |
| Serie A (`competition_id` 135) | 3.040 | 2.798 | Lega Serie A API'si (fikstür, sonuç, stadyum, logo, takım istatistiği, xG 2024/25'ten, kadro, rol, kaptan, uyruk, teknik direktör 2023/24'ten) + ESPN (oyuncu temel istatistiği, olay akışı, hakemin bir kısmı, DraftKings oranları: 375 maç) + Transfermarkt (hafta sayfalarından hakem, piyasa değeri) |

Sezonlar 2019/20–2026/27 (7 Aralık 2026'da tek seferde indirildi: Lega sezon listesi sezon başına tek istek, maç başına iki Lega ve bir ESPN isteği 10 paralel, toplam ~7 dakika; Transfermarkt hakem sayfaları 2,5 sn aralıkla; ham dosyalar 179 MB). Oynanmış 2.798 maçın hepsinde Lega istatistik/kadro dosyası ve ESPN özeti var, hepsi ESPN ile eşleşti. Hakem 2.798 maçın hepsinde (8 sezonda 75 hakem): ESPN 2022/23'ten bir kısmını verir (2026/27'de 5. haftadan sonra hiç), gerisi Transfermarkt hafta sayfalarından (2019/20-2021/22'de 1.041 maç, 2026/27'de 88 maç); iki kaynağın farklı yazdığı iki hakem ("Alberto Ruben Arena", "Maria Sole Ferrieri Caputi") tek ada indirildi. Taç 1.275 maçta (2023/24'ten), xG 2024/25'ten. Türetilmiş `LEGASERIEA` `player_stats`/`team_stats` ile oyuncu listesi, profil, karşılaştırma (2.506 oyuncu profili), kulüp kadrosu ve istatistik sekmesi PL ile aynı biçimde çalışır; Lega her oyuncunun rolünü verdiği için yedekler de konumlu. Oyuncu fotoğrafı yok (Lega'nın portreleri ~600 KB). Transfermarkt'tan 160 kulüp-sezon ve 6.046 oyuncu piyasa değeri (7 Aralık 2026, değer geçmişi çekilmedi; 2026/27'de en değerli kadro Inter, 738 milyon avro). İlk denemede "Inter Milan" hem Inter'e hem Milan'a uyduğu için eşleşme durdu; alt küme eşleştirmesi artık ilerleme kalmayana kadar tekrarlanıyor ("AC Milan" Milan'ı alınca "Inter Milan" tekil kalır).

### Ligue 1 (veri + model)

| Turnuva | Satır | Oynanmış | Kaynak |
| :--- | :--- | :--- | :--- |
| Ligue 1 (`competition_id` 61) | 2.643 | 2.454 | LFP API'si (fikstür, sonuç, hakem, stadyum, teknik direktör 2021/22'den, diziliş, rol, uyruk, oyuncu başına Opta sayımları her sezon, xG 2024/25'ten) + ESPN (oyuncu temel istatistiği, olay akışı, seyirci, DraftKings oranları: 288 maç) + Transfermarkt (piyasa değeri, oyuncu fotoğrafı, değer geçmişi) |

Sezonlar 2019/20–2026/27 (8 Aralık 2026'da indirildi; LFP maç belgesi ve ESPN özeti 8-10 paralel istekle, hiç 429 yok; ham dosyalar 362 MB). 2019/20 Covid nedeniyle 279 maçta bitti; 2023/24'ten lig 18 kulüplü (sezon 306 maç). Oynanmış 2.454 maçın hepsinde LFP belgesi ve ESPN özeti var, hepsi ESPN ile eşleşti: ertelenen üç maç (OM-Rennes 2020/21, Saint-Étienne-OM 2021/22, OM-Lyon 2023/24) hafta listesinde ilk tarihinde kaldığı için ESPN'in onayladığı gerçek tarihe taşındı. 2021/22'de yarıda kalıp yeniden oynanan iki maç listede iki kez geçer, bir kez saklanır. Hakem ve stadyum her maçta (8 sezonda 41 hakem). Teknik direktör 2021/22'den (Serie A ve La Liga'da olduğu gibi 2019-2021 yok). Transfermarkt'tan 152 kulüp-sezon, 4.849 oyuncu piyasa değeri (4.618'inde portre) ve 2.429 oyuncunun tarihli değer geçmişi (8 Aralık 2026, `--history-workers 10`, 2.000 isteğin hepsi 200; 2026/27'de en değerli kadro PSG, 1,38 milyar avro). Kulüp eşleştirmesine Fransız adları için takma adlar eklendi ("Olympique Lyonnais" -> Lyon, "Montpellier HSC" -> Hérault, "Le Havre AC" -> Athletic). Model 9 Aralık 2026'da eğitildi (`has_model: true`): 1X2 modeli sunuluyor, gol pazarları taban oranla, sayım modellerinden yalnızca ofsayt modelden; ayrıntı [reports/models/national_league_models.md](reports/models/national_league_models.md).

### Avrupa kupaları (notlar)

Sezonlar 2022/23–2026/27. 2022/23-2023/24 sekiz gruplu klasik grup aşaması, 2024/25'ten itibaren tek 36 takımlı lig aşaması (8 hafta) ve eleme turları. Eleme turları 9-13 sabit hafta numaralarını taşır. Oranlar yalnızca 2024/25 ve sonrası için çekildi.

- Eksik `won_corners` değerleri olay akışından kurtarılır (`69` takım değeri; kurtarış hedefi olay akışıyla `1.608` maçın tamamında dolu). Ham değerler ve kurtarma bayrakları ayrı tutulur.
- Gerçekleşmiş maç xG'si yalnızca gösterim ve maç sonrası analiz içindir; maç öncesi modellerde kullanılmaz, çünkü başlama saatinden sonra bilinir.
- Ayrıntı: [Data Quality](../reports/data_quality.md).

## 2. Modeller

| Model | Üretimde | Değerlendirme | Rapor |
| :--- | :--- | :--- | :--- |
| Gol skor matrisi (`v1.6`) | Bağımsız Poisson × Dixon-Coles, `full` 60 özellik (`exp_match_xg_10` ve `exp_venue_match_xg` dahil), α=10, w_dc=0.0; eğitim/değerlendirme/API'de 1X2'ye (`v1.4`) hizalı; O1.5, O2.5, O3.5 ve KG kalibratörleri aktif; KG etiketi kapalı | 2.790 fit (`2.660` kalibrasyon); 6 dış sezon (`N=2,280`) Skor NLL `2.9779`, O2.5 LL `0.6819`, Δ prior `−0.0068` (`6/6` negatif sezon, ECE `0.0244`) | [goals_model.md](reports/models/goals_model.md) |
| 1X2 (`v1.4`) | 74 özellikli lojistik (C=0.001; `npxG` + `npBC` + `sdiff_pa_entries` + İlk 11 `xi_continuity_diff`, `xi_weighted_ov_diff`, `missing_reg_mins_diff`) + ayrıştırılmış L2 cezalı OOF sıcaklık/bias kalibrasyonu (`reg_temp=0.10, reg_bias=0.50`) | `2.410` fit (`1.833` OOF); 3 dış sezon (`N=1,140`) Pooled LL `0.9644` (`Δ = −0.0088`, `p = 0.0088`), CV LL `0.9755`; 532 holdout LL `1.000` vs `1.078`, Brier `0.598`, RPS `0.2041`, Acc `%51.69` | [outcome_1x2_model.md](reports/models/outcome_1x2_model.md) |
| Korner | `training_mean` | Geliştirme dış sezon kapısı geçilemedi → ortalama (holdout RMSE `3.3177`) | [corners_model.md](reports/models/corners_model.md) |
| Ofsayt | `poisson_1` | Holdout RMSE `1.8607` vs `1.9527` (`R² 0.0766`) | [offsides_model.md](reports/models/offsides_model.md) |
| Kart | `ridge_250` | Holdout RMSE `2.0725` vs `2.0758` (CV ve dış-sezon kapısı geçti) | [cards_model.md](reports/models/cards_model.md) |
| Toplam Şut | `ridge_100` | 18 özellikli şut modeli; CV RMSE `5.7868` vs `6.0072`, 558 holdout RMSE `5.5034` vs `5.6038` (`R² 0.0354`), 6/6 dış sezon (`p < 0.0001`) | — |
| Kurtarış | `training_mean` | Geliştirme dış sezon kapısı geçilemedi → ortalama (holdout RMSE `2.3727`) | [saves_model.md](reports/models/saves_model.md) |

Artifact tarihleri: Tüm Premier League modelleri **4 Aralık 2026**'da `2.790` maçlık 8 sezonluk (`2019/20–2026/27`) yerel veriyle (`2026_27` kilitli `130` maç seçime ve kalibrasyona kapalı tutularak) yeniden eğitilmiştir (`models/production/premier_league/`). Şampiyonlar Ligi ve Avrupa Ligi yalnızca veri gösterir; yerel yapılandırmada üç aktif turnuva (`premier_league`, `champions_league`, `europa_league`) bulunur.

## 3. Son Değişiklikler (3 Aralık 2026)

- **Güncel yeniden eğitim & prospektif kayıt (`1.649` maç):** `run_full_pipeline.py --skip rebuild` ve `prospective_1x2_benchmark snapshot/score` çalıştırıldı; ofsayt modeli `ridge_250`'den `poisson_1`'e geçti (`holdout RMSE 1.8859` vs `1.9903`), yaklaşan 14 gün için 21 yeni maç-öncesi tahmin kaydedildi.
- **İzole model deneyleri (3 Aralık 2026, kilitli `2026_27` hariç, `N=1,140`):**
  - **1X2 `S-1` piyasa değeri sızıntı ölçümü:** Geçmiş sezonlarda `S-1` değerine geçildiğinde pooled LL `+0.0065` (`24/25: +0.0007`, `25/26: +0.0041`) arttı; canlı `2026/27` etkilenmiyor.
  - **1X2 Avrupa kupası dinlenme/yorgunluk (UCL+UEL):** 5 varyantın tamamı reddedildi (`Δ = +0.00005…+0.00160`, `q_fdr >= 0.367`).
  - **Korner / Şut / Kart ablasyonu:** `total_yellow_cards_target_usable` bayrağında `0` hatalı satır doğrulandı (`1.649/1.649` usable). Doğrudan şut modeli (`shots_curated_10`) dış sezonlarda mevcut `saves × 4.1` heuristiğinden `-0.2205` RMSE daha iyi (`5.9946` vs `6.2151`); korner (`parsimonious_6`, `-0.0272` RMSE) ve kart (`cards_roll10_compact`, `-0.0221` RMSE) `2/3` tam dış sezonda ortalamayı yense de `%80` dev içi 2-sezon kapısında `1/2` kaldığı için üretime alınmadı.
  - **Gol modeli (`v1.6` deneyleri):** İlk 11 devamlılık/eksik özellikleri (`G1`) 3/3 sezonda yön olarak iyileşse de (`Δ NLL = -0.00076`, CI `[-0.00227, +0.00080]`, `q_fdr = 0.503`) anlamlı eşiği geçemediğinden reddedildi; tempo toplamları (`G2`) ve Avrupa yorgunluğu (`G3`) reddedildi.

### Önceki Tur (17 Kasım 2026)

- **Tek lig + Avrupa kupaları sadeleştirmesi:** Yalnızca `premier_league` (39) ve UEFA kupaları (`champions_league` 2, `europa_league` 3) aktif bırakıldı; çoklu ulusal lig iskeleti (`provider: thestatsapi`) genel amaçlı biçimde korundu.
- **Tam PL pipeline ve rapor senkronu:** `run_full_pipeline.py` ve `prospective_1x2_benchmark score` güncel veritabanıyla (`1.608` oynanmış PL maçı, `2026_27: 88`) yeniden çalıştırıldı; taç modeli `poisson_10`'dan `ridge_100`'e geçti, korner/kart/kurtarış dürüst `training_mean` baz çizgisinde kaldı ve el ile bakımı yapılan tüm model dokümanları yeni `.joblib` çıktılarıyla hizalandı.
- **Dokümantasyon ve doğrulama hattı:** `AGENTS.md`, modül hub `README.md` dosyaları, `.agents/skills/*` ve `scripts/verify.sh` birleşik kontrol zinciri (`check_no_emoji`, `check_docs`, `check_api_endpoints`, backend testleri, frontend `lint:design`, `oxlint`, `vite build`) kuruldu; frontend yerel `<dialog>` ve semantik karanlık/aydınlık mod token'larına geçirildi.
- **Testler:** 383/383 geçiyor (`test_league_serving` Bundesliga, La Liga, Serie A ve Ligue 1 modelleri için parametreli çalışır).

### Önceki Kilometre Taşları (24–26 Ekim 2026)

- **Kod tabanı sadeleştirme ve turnuva bazlı düzen:** `src/core/` kaldırıldı; `data/competitions/<anahtar>/` ve `models/production/<anahtar>/` klasör yapısı, `data/football.db`, UEFA + TheStatsAPI Avrupa kupaları verisi ve yetenek bayrakları (`hasModel`, `hasAudit`, `richData`, `syncKinds`) yerleştirildi.
- **Kod tabanı ve model metodolojisi denetimi (`K1–K9`):** 1X2 ensemble kapısı, hibrit `prospective` vs `in_sample_backfill` ayrımı, 1X2-hizalı gol değerlendirme/kalibrasyon hattı, sayım modelleri iki-aşamalı CV + geliştirme dış sezon kapısı ve `140` sütunluk train-serve parity (`tests/test_train_serve_parity.py`) tamamlandı.
- **PL piyasa değeri sızıntısı notu:** PL 1X2 modelinin `log_mv_ratio` / `effective_log_mv_ratio` özellikleri geçmiş sezonlarda sezon sonu Transfermarkt değerini okur; etki tavanı küçük (`+0.0016`, `H4c`) olduğu için düşük öncelikli kontrol olarak izlenmektedir ([outcome_1x2_model.md](reports/models/outcome_1x2_model.md) §4).
- **Testler:** Güncel test koşusu doğrulama adımında izlenir (`pytest -q`).

## 4. Bilinen Sınırlar

- **Gol modeli** takım güç farkını yakalıyor ama toplam gol hacmini sınırlı ayırt edebiliyor; piyasa 2.5 Üst'te önde olduğundan bahis edge'i iddiası için temel oluşturmaz.
- **1X2 modeli** genel beraberlik oranını biliyor ama beraberliği maç maç sınırlı ayırabiliyor (holdout `Draw AUC = 0.5574`).
- **Sayım modellerinin** ortalamaya karşı kazancı ofsaytta (`poisson_1`) dış-sezon kapısını geçiyor (taç modeli 8 Aralık 2026'da PL ve ulusal liglerden kaldırıldı); korner, kart ve kurtarış `training_mean` baseline'ında.
- **API'de model olan sayım alanları:** `offsides`, `cards` ve `shots` (`shots_model_v1.joblib`, `ridge_100`) aktif becerili modellerdir; `corners` ve `saves` `training_mean` baz çizgisinde kalır. Bkz. [API Entegrasyonu §2.6](model_api_integration.md).
- **İleriye dönük kayıt:** `reports/prospective_1x2_scorecard.json` her artifact parmak izi için ayrı prospektif gruplar tutar; örneklem büyüdükçe istatistiksel güç artacaktır.

## 5. Çoklu Lig Mimari Altyapısı (Multi-League Readiness)

- **Turnuva Kayıt Defteri (`config/competitions.yaml`):** Premier League (`39`), Şampiyonlar Ligi (`2`), Avrupa Ligi (`3`); biçim, sağlayıcı ve sezon varsayılanları burada.
- **Ulusal lig modelleri (8 Aralık 2026):** Bundesliga, La Liga ve Serie A, resmi lig akışlarının `team_stats` kayıtlarıyla (`load_league_matches`) genel ulusal lig hattında eğitildi; Ligue 1 9 Aralık 2026'da eklendi (LFP `team_stats`). Dördünde de 1X2 modeli taban oranı anlamlı geçti ve Elo'dan kötü değil (model sunuluyor). Gol ve sayım pazarları pazar bazlı kapılarla; ayrıntı ve metrikler [reports/models/national_league_models.md](reports/models/national_league_models.md).
- **Ortak Motor & Sağlayıcılar:** `src/models/` ve `src/features/` modülleri çoklu turnuvaya uyumludur; yeni bir ulusal lig eklendiğinde `fetch_thestatsapi_league`, `load_thestatsapi_league`, `fetch_openfootball_schedule`, `train_league_*` ve `league_prediction` modülleri yeniden kullanılabilir. `src/competitions/normalizer.py` şu an üretim modellerinde kablolanmamıştır.

## 6. Sıradaki İşler

1. Her oyun haftasından sonra `python3 run_full_pipeline.py` çalıştır, ardından API'yi yeniden başlat (`model_benchmarks.md`, `data_quality.md`, `team_*.md` yenilenir).
2. Maç öncesi tahmin kaydını sürdür (`python3 -m src.analytics.prospective_1x2_benchmark snapshot --horizon-days 14`) ve biten maçları puanla (`score`).
3. 1X2 forensic denetimini (`reports/audits/1x2_model_audit.md`) güncel 74 özellikli (`v1.4`) üretim artifact'ı üzerinde yenile.
4. `2026/27` tamamlandığında geliştirme dış sezon kapısı 3 tam sezona çıktığında korner (`parsimonious_6`), kart (`cards_roll10_compact`) ve doğrudan toplam şut (`shots_curated_10`) adaylarını yeniden sına.
