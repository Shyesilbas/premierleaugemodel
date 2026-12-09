# Ulusal lig modelleri: Bundesliga, La Liga, Serie A, Ligue 1

**Tarih:** 8 Aralık 2026 (Ligue 1: 9 Aralık 2026)
**Ham sonuçlar (tek kaynak):** `reports/models/<anahtar>_walk_forward.json`, `reports/models/<anahtar>_goal_model_eval.json`, `reports/models/<anahtar>_count_models.json`
**Üretim dosyaları:** `models/production/<anahtar>/` (`outcome_models_v1`, `goals_models_v1`, sayım modelleri)
**Sunum:** `src/api/league_prediction.py` (`GET /api/predict`, PL ile aynı yanıt şekli)

## 1. Ne yapıldı

Daha önce TheStatsAPI ligi için yazılmış genel ulusal lig hattı (`train_league_model`, `evaluate_league_goal_models`, `train_league_goals`, `train_league_counts`) üç lige açıldı. Hat istatistikleri yalnızca TheStatsAPI kayıtlarından okuyordu; bu liglerde o kaynak yok. `load_league_matches` artık resmi lig akışlarının (DFL/Bundesliga, LaLiga, Lega Serie A, LFP/Ligue 1) ortak `team_stats` kaydını (`{home, away}`) aynı sütunlara eşliyor; `load_player_lines` aynı akışların `player_stats` kaydından ilk 11 ve dakikaları okuyor (oyuncu puanı yok).

Veri farkları ve kurallar:

* Büyük fırsat, ceza sahasında dokunuş ve penaltısız xG bu akışlarda yok. Penaltı denemeleri ESPN olay akışından sayılır (gol, kurtarılan, kaçan, direkten dönen) ve penaltısız xG = xG - 0,78 x deneme.
* 1X2/gol özelliklerinin dayandığı bir istatistik, ligin kilitsiz oynanmış maçlarının %95'inden azında kayıtlıysa o lig için tamamen çıkarılır (`MIN_STAT_COVERAGE`). Gerçek sezonlarla önsel doldurulmuş sezonları karıştırmamak için. Sonuç: xG dört ligde de kullanılmıyor (Bundesliga'da 2021/22'den, Serie A'da ve Ligue 1'de 2024/25'ten var, La Liga'da yok; Ligue 1'de kilitsiz oynanmış maçların %26'sında).
* Oynanmış maçlarda hiç değişmeyen sütunlar 1X2 özellik listesine girmez; 1X2 ve Poisson gol modeli 77 özellikle, PL gol modeli 60 özellikle eğitildi.
* Taç modeli yoktur (8 Aralık 2026'da PL dahil tüm liglerden kaldırıldı).
* Oyuncu puanı olmadığı için ilk 11 puan özellikleri sabittir (ilk 11 süreklilik ve eksik düzenli oyuncu dakikaları gerçek veriden gelir).

Protokol PL ile aynıdır: dış sezonlar 2024/25 ve 2025/26 (her biri yalnızca önceki sezonlarla eğitilir), 2026/27 kilitli ve yalnızca izleme amaçlı puanlanır, eşli bootstrap 10.000 çekiliş (tohum 42), Benjamini-Hochberg.

## 2. 1X2 (log-loss, düşük daha iyi; dış sezonlar toplu)

| Lig | Maç | Model | Taban oran | Elo | Model - taban [GA] | Model - Elo [GA], q | Model - piyasa [GA], q (maç) |
|---|---|---|---|---|---|---|---|
| Bundesliga | 612 | 0.9951 | 1.0807 | 1.0009 | -0.0856 [-0.1135, -0.0560] | -0.0059 [-0.0213, 0.0094], 0.46 | +0.0162 [-0.0043, 0.0370], 0.20 (189) |
| La Liga | 760 | 0.9744 | 1.0609 | 0.9815 | -0.0865 [-0.1167, -0.0560] | -0.0071 [-0.0196, 0.0055], 0.37 | +0.0113 [-0.0131, 0.0362], 0.37 (241) |
| Serie A | 760 | 0.9845 | 1.0884 | 0.9884 | -0.1039 [-0.1314, -0.0761] | -0.0039 [-0.0158, 0.0079], 0.52 | +0.0140 [-0.0067, 0.0348], 0.30 (237) |
| Ligue 1 | 612 | 0.9809 | 1.0590 | 0.9882 | -0.0781 [-0.1094, -0.0461] | -0.0073 [-0.0205, 0.0053], 0.26 | +0.0213 [-0.0067, 0.0487], 0.20 (171) |

Model sütunu iki dış sezonun maç ağırlıklı ortalamasıdır. Her katta seçilen aday `logreg_C0.001`. Ligue 1 2023/24'ten 18 kulüplü olduğu için dış sezonları 306'şar maçtır.

**Karar:** Dört ligde de model taban oranı anlamlı geçiyor ve ortalama log-loss'u Elo'nunkinin altında; kapı kuralına göre model sunuluyor. Elo'ya üstünlük anlamlı değil (fark gürültü içinde), piyasaya göre sayısal olarak geride (anlamlı değil, oranlar yalnızca 2025/26'nın bir kısmında var). Kilitli 2026/27 izleme (karar dışı): Bundesliga 0.9698 (Elo 0.9803), La Liga 0.9655 (Elo 0.9820, piyasa 0.9256), Serie A 0.9119 (Elo 0.9116), Ligue 1 0.9811 (117 maç; Elo 0.9941, piyasa 0.9597).

## 3. Gol pazarları

Sunulan skor matrisi PL gol modelinindir (`pl_feature_model`), 1X2'ye hizalanır. Bir pazar, bu modelin kendisi değerlendirmede eğitim taban oranını FDR sonrası anlamlı geçtiyse modelden sunulur; başka bir aday o pazarda biraz daha düşük log-loss almış olsa bile (tek matris sunulduğu için önemli olan sunulan modelin geçmesidir, `train_league_goals.market_gates`). Aksi halde taban oran `baseline` etiketiyle sunulur.

| Lig | Ü1.5 | Ü2.5 | Ü3.5 | KG |
|---|---|---|---|---|
| Bundesliga | model | model | model | baseline |
| La Liga | model | model | model | baseline |
| Serie A | model | baseline | model | model |
| Ligue 1 | baseline | baseline | baseline | baseline |

Ligue 1'de sunulan model her pazarda taban orandan sayısal olarak biraz iyi (dış sezonlar toplu log-loss farkı Ü1.5 -0,0003, Ü2.5 -0,0097, Ü3.5 -0,0069, KG -0,0027), ama hiçbiri FDR sonrası anlamlı değil (en yakını Ü2.5: ham p 0,038, q 0,46; 612 maç). Kural gereği dört pazar da taban oranla sunulur; kazanç yok, benimsenmedi.

## 4. Sayım modelleri (PL ile aynı CV kapısı ve iç içe dış sezon kapısı)

| Lig | Korner | Ofsayt | Kart | Kurtarış |
|---|---|---|---|---|
| Bundesliga | `training_mean` (dış sezon 0/4) | `elastic_0.1_0.5` (4/4) | `ridge_250` (3/4) | `training_mean` (1/4) |
| La Liga | `ridge_250` (3/5) | `ridge_100` (5/5) | `ridge_100` (5/5) | `ridge_500` (5/5) |
| Serie A | `poisson_1` (3/5) | `ridge_50` (5/5) | `ridge_250` (3/5) | `training_mean` (0/5) |
| Ligue 1 | `training_mean` (CV kapısı geçilmedi) | `poisson_1` (3/4) | `training_mean` (dış sezon 2/4) | `training_mean` (dış sezon 2/4) |

Şut her ligde liganın şimdiye kadarki ortalamasıyla (`baseline`) sunulur.

## 5. Bilinen sınırlar

* xG kullanılmıyor; Bundesliga'nın 2021/22 sonrası xG'si ayrı bir ablasyonla denenebilir (eğitim 2021/22'den başlatılarak).
* Piyasa karşılaştırması yalnızca 2025/26'nın oranı olan maçlarında (189-241 maç); güç düşük.
* Sayım modellerinin son %20'lik test dilimi PL'deki gibi kilitli sezonun oynanmış maçlarını içerir; dağıtım kararı kısmi sezonu dışlayan dış sezon kapısına bağlıdır.
* İlk istek lig başına yaklaşık 40 saniye sürer (özellik tablosu kurulur), sonra veritabanı değişene kadar önbellektedir.

## 6. Sunum, tahmin kaydı ve bildirimler

* Bitmiş maçlar walk-forward modelle sunulur: üretim modelleri bütün oynanmış maçlarla eğitildiği için bitmiş bir maçın tahmini onlardan alınsa örneklem içi olurdu. Bunun yerine `train_league_walk_forward` her sezon için yalnızca o sezondan önceki kilitsiz sezonların oynanmış maçlarıyla bir model seti eğitir (`models/production/<anahtar>/walk_forward_v1.joblib`): 1X2 (`fit_outcome`, CV ile aday ve OOF kalibratör) ve Elo referansı, gol modeli (`select_blend_config` katta yeniden seçilir, taban oranlar katınki), sayım modelleri (üretim pipeline'ı katta yeniden eğitilir, NB2 dağılımı katta tahmin edilir). Hangi 1X2 kaynağının ve hangi gol pazarının modelden sunulacağı üretim kapı kararlarıyla aynıdır. API yanıtı `prediction_basis` (`kind: walk_forward`, `trained_seasons`) taşır ve maç sayfası "yalnızca X-Y sezonlarıyla eğitilmiş modelden" notunu gösterir. Ligin ilk kayıtlı sezonu (2019/20) için önceki sezon olmadığından tahmin sunulmaz (404). Oynanmamış maçlar üretim modelleriyle (`kind: production`) sunulur.
* Model takibi sayfası (`/api/model-audit`, `src/analytics/league_model_audit.py`): PL ile aynı yanıt yapısında; bitmiş maçlar maç öncesi dondurulmuş tahminle (`prospective`) ya da yoksa walk-forward tahminle (`walk_forward`) puanlanır, hiçbir bitmiş maç onu görmüş bir modelle puanlanmaz. Taban oran ve Elo referansı önceki sezonlarla eğitilir, eşli bootstrap ve (oran varsa) piyasa karşılaştırması PL'nin yardımcılarıyla hesaplanır. İlk kayıtlı sezon boş döner. Bekleyen maçlar takvime göre seçilir (`upcoming_rows`): ortası üç günden fazla geçmemiş ilk iki hafta ve önümüzdeki yedi günde başlayan her maç; öne çekilmiş ya da ertelenmiş maçlar (La Liga'nın Aralık'ta oynanan iki 23. hafta maçı gibi) güncel haftayı kaydırmaz. Bundesliga 2025/26: 306 maç, log-loss 0.9726 (taban 1.0705, Elo 0.9759, piyasa 0.9687).
* Canlı demo: modeli olan liglerde her sezonun bitmiş maçlarının walk-forward tahmini static export'a yazılır (`export_closed_season_predictions`, model parmak izi değişince yeniden yazılır; tahmini olmayan maçın eski dosyası silinir).
* İleriye dönük kayıt: `pages.yml` her çalışmada 24 saat içinde başlayacak maçların tahminini ligin kendi `1x2_forecast_log.jsonl` dosyasına kaydeder ve puanlar; Telegram'a PL ile aynı biçimde maç öncesi, sonuç ve haftalık özet gider.
