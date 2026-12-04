# Data Quality and Coverage

Snapshot generated 2026-12-04 from the local fixture cache and processed tables.
Run `python3 -m src.analytics.data_quality_report` to refresh this report.

## Match and source coverage

| Season | Fixtures | Completed | Upcoming | Stats files | Event streams | Details files |
|---|---:|---:|---:|---:|---:|---:|
| 2019-20 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2020-21 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2021-22 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2022-23 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2023-24 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2024-25 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2025-26 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2026-27 | 380 | 130 | 250 | 130/130 | 130/130 | 130/130 |

- Combined match table: 3,040 rows; 2,790 rows have both final scores.
- Combined feature table: 3,040 rows.
- Duplicate fixture IDs across the 8 season files: 0.
- Completed matches with referee name `Unknown`: 0/2790.

## Raw provider field coverage

Coverage counts team-match rows where the raw stats response contains a non-null value. `_reported` flags describe this stats endpoint only. Missing saves, corners, yellow-card, red-card, and offside values are filled from the match event stream when available; source values remain in `_raw` columns. If no stream is available, an omitted red-card value retains the sparse-event zero convention.

| Raw metric | Present team-match rows | Coverage |
|---|---:|---:|
| `won_corners` (corners) | 5461/5580 | 97.9% |
| `total_throws` (throw-ins) | 5580/5580 | 100.0% |
| `saves` (saves) | 5200/5580 | 93.2% |
| `total_yel_card` (yellow cards) | 4667/5580 | 83.6% |
| `total_red_card` (red cards) | 340/5580 | 6.1% |
| `total_offside` (offsides) | 4385/5580 | 78.6% |
| `total_scoring_att` (shots) | 5580/5580 | 100.0% |
| `possession_percentage` (possession) | 5580/5580 | 100.0% |
| `att_ibox_target` (xG proxy: inside-box shots on target) | 4731/5580 | 84.8% |
| `att_obox_target` (xG proxy: outside-box shots on target) | 3376/5580 | 60.5% |
| `big_chance_created` (xG proxy: big chances) | 4209/5580 | 75.4% |

## Event-based label recovery

The PulseLive match event stream contains team-attributed corner, yellow-card, red-card, and offside events, plus saved-shot events. For saves, the shooter's team is read from the event text and the save is attributed to the opposing goalkeeper's team. For a missing stats-endpoint value, processing fills the effective metric from that match's event stream and records an `_event_reconstructed` flag; the original provider value remains in a `_raw` column and `_reported` continues to indicate stats-endpoint coverage. Existing reported stats values take precedence.

| Target | Stats API complete match labels | Reconstructed team values | Usable match labels |
|---|---:|---:|---:|
| Saves | 2419 | 380 | 2790 |
| Corners | 2671 | 119 | 2790 |
| Cards | 1998 | 6153 | 2790 |
| Offsides | 1719 | 1195 | 2790 |

## Current target distributions

| Target | Complete-label rows | Mean | Variance / mean |
|---|---:|---:|---:|
| `total_corners` | 2790 | 10.340 | 1.158 |
| `total_throws` | 2790 | 37.646 | 2.196 |
| `total_saves` | 2790 | 5.977 | 1.082 |
| `total_cards` | 2790 | 3.771 | 1.138 |
| `total_offsides` | 2790 | 3.416 | 1.263 |
| `total_goals` | 2790 | 2.859 | 0.961 |

## Missing-stat selection audit

For each target, complete and incomplete match samples are compared by season and by match outcome. Team rates include home and away appearances; teams need at least 20 appearances to enter the ranking. The team table includes only targets with at least one missing team value.

| Target | Season | Played matches | Complete labels | Missing labels | Missing rate |
|---|---|---:|---:|---:|---:|
| Corners | 2019-20 | 380 | 362 | 18 | 4.7% |
| Corners | 2020-21 | 380 | 364 | 16 | 4.2% |
| Corners | 2021-22 | 380 | 364 | 16 | 4.2% |
| Corners | 2022-23 | 380 | 367 | 13 | 3.4% |
| Corners | 2023-24 | 380 | 362 | 18 | 4.7% |
| Corners | 2024-25 | 380 | 356 | 24 | 6.3% |
| Corners | 2025-26 | 380 | 369 | 11 | 2.9% |
| Corners | 2026-27 | 130 | 127 | 3 | 2.3% |
| Throw-ins | 2019-20 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2020-21 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2021-22 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2022-23 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2023-24 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2024-25 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2025-26 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2026-27 | 130 | 130 | 0 | 0.0% |
| Saves | 2019-20 | 380 | 380 | 0 | 0.0% |
| Saves | 2020-21 | 380 | 380 | 0 | 0.0% |
| Saves | 2021-22 | 380 | 380 | 0 | 0.0% |
| Saves | 2022-23 | 380 | 380 | 0 | 0.0% |
| Saves | 2023-24 | 380 | 380 | 0 | 0.0% |
| Saves | 2024-25 | 380 | 380 | 0 | 0.0% |
| Saves | 2025-26 | 380 | 380 | 0 | 0.0% |
| Saves | 2026-27 | 130 | 130 | 0 | 0.0% |
| Cards | 2019-20 | 380 | 380 | 0 | 0.0% |
| Cards | 2020-21 | 380 | 380 | 0 | 0.0% |
| Cards | 2021-22 | 380 | 380 | 0 | 0.0% |
| Cards | 2022-23 | 380 | 380 | 0 | 0.0% |
| Cards | 2023-24 | 380 | 380 | 0 | 0.0% |
| Cards | 2024-25 | 380 | 380 | 0 | 0.0% |
| Cards | 2025-26 | 380 | 380 | 0 | 0.0% |
| Cards | 2026-27 | 130 | 130 | 0 | 0.0% |
| Offsides | 2019-20 | 380 | 380 | 0 | 0.0% |
| Offsides | 2020-21 | 380 | 380 | 0 | 0.0% |
| Offsides | 2021-22 | 380 | 380 | 0 | 0.0% |
| Offsides | 2022-23 | 380 | 380 | 0 | 0.0% |
| Offsides | 2023-24 | 380 | 380 | 0 | 0.0% |
| Offsides | 2024-25 | 380 | 380 | 0 | 0.0% |
| Offsides | 2025-26 | 380 | 380 | 0 | 0.0% |
| Offsides | 2026-27 | 130 | 130 | 0 | 0.0% |

### Missingness versus match outcome

| Target | Usable label coverage | Sample | Home win | Draw | Away win | Mean total goals |
|---|---:|---|---:|---:|---:|---:|
| Corners | 95.7% | Complete (2671) | 43.0% | 24.1% | 32.9% | 2.853 |
| Corners | 95.7% | Missing (119) | 52.1% | 19.3% | 28.6% | 2.992 |
| Throw-ins | 100.0% | Complete (2790) | 43.4% | 23.9% | 32.7% | 2.859 |
| Saves | 100.0% | Complete (2790) | 43.4% | 23.9% | 32.7% | 2.859 |
| Cards | 100.0% | Complete (2790) | 43.4% | 23.9% | 32.7% | 2.859 |
| Offsides | 100.0% | Complete (2790) | 43.4% | 23.9% | 32.7% | 2.859 |

### Teams with the highest missing rates

| Target | Team | Appearances | Missing | Missing rate |
|---|---|---:|---:|---:|
| Corners | West Bromwich Albion | 38 | 2 | 5.3% |
| Corners | Newcastle United | 279 | 14 | 5.0% |
| Corners | Crystal Palace | 279 | 12 | 4.3% |
| Corners | Norwich City | 76 | 3 | 3.9% |
| Corners | Ipswich Town | 51 | 2 | 3.9% |

## Known data limits

- Training excludes rows when a target remains unavailable. Saves, corners, cards, and offsides use event-derived fallbacks for missing stats values, so provider coverage no longer determines whether a saves match label is usable when a complete event stream is available.
- Event-derived values fill only missing stats values. The source metric remains available in a `_raw` column, and provider coverage remains visible through `_reported` flags. A match without a usable event stream and without the provider value can still have a missing target.
- The historical `home_xg`, `away_xg`, and `total_xg` columns are an aggregate-stat proxy. It is produced only when all required inputs are present; it is not official Opta shot-level xG or a trained xG model.
- The current season is incomplete. Its season holdout is marked partial and should not be compared as if it were a full-season result.
