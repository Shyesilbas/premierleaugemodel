# Data Quality and Coverage

Snapshot generated 2026-12-03 from the local fixture cache and processed tables.
Run `python3 -m src.analytics.data_quality_report` to refresh this report.

## Match and source coverage

| Season | Fixtures | Completed | Upcoming | Stats files | Event streams | Details files |
|---|---:|---:|---:|---:|---:|---:|
| 2022-23 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2023-24 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2024-25 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2025-26 | 380 | 380 | 0 | 380/380 | 380/380 | 380/380 |
| 2026-27 | 380 | 129 | 251 | 129/129 | 129/129 | 129/129 |

- Combined match table: 1,900 rows; 1,649 rows have both final scores.
- Combined feature table: 1,900 rows.
- Duplicate fixture IDs across the 5 season files: 0.
- Completed matches with referee name `Unknown`: 0/1649.

## Raw provider field coverage

Coverage counts team-match rows where the raw stats response contains a non-null value. `_reported` flags describe this stats endpoint only. Missing saves, corners, yellow-card, red-card, and offside values are filled from the match event stream when available; source values remain in `_raw` columns. If no stream is available, an omitted red-card value retains the sparse-event zero convention.

| Raw metric | Present team-match rows | Coverage |
|---|---:|---:|
| `won_corners` (corners) | 3229/3298 | 97.9% |
| `total_throws` (throw-ins) | 3298/3298 | 100.0% |
| `saves` (saves) | 3074/3298 | 93.2% |
| `total_yel_card` (yellow cards) | 2828/3298 | 85.7% |
| `total_red_card` (red cards) | 201/3298 | 6.1% |
| `total_offside` (offsides) | 2591/3298 | 78.6% |
| `total_scoring_att` (shots) | 3298/3298 | 100.0% |
| `possession_percentage` (possession) | 3298/3298 | 100.0% |
| `att_ibox_target` (xG proxy: inside-box shots on target) | 2834/3298 | 85.9% |
| `att_obox_target` (xG proxy: outside-box shots on target) | 1954/3298 | 59.2% |
| `big_chance_created` (xG proxy: big chances) | 2598/3298 | 78.8% |

## Event-based label recovery

The PulseLive match event stream contains team-attributed corner, yellow-card, red-card, and offside events, plus saved-shot events. For saves, the shooter's team is read from the event text and the save is attributed to the opposing goalkeeper's team. For a missing stats-endpoint value, processing fills the effective metric from that match's event stream and records an `_event_reconstructed` flag; the original provider value remains in a `_raw` column and `_reported` continues to indicate stats-endpoint coverage. Existing reported stats values take precedence.

| Target | Stats API complete match labels | Reconstructed team values | Usable match labels |
|---|---:|---:|---:|
| Saves | 1430 | 224 | 1649 |
| Corners | 1580 | 69 | 1649 |
| Cards | 1236 | 3567 | 1649 |
| Offsides | 1015 | 707 | 1649 |

## Current target distributions

| Target | Complete-label rows | Mean | Variance / mean |
|---|---:|---:|---:|
| `total_corners` | 1649 | 10.260 | 1.117 |
| `total_throws` | 1649 | 35.499 | 1.938 |
| `total_saves` | 1649 | 6.027 | 1.079 |
| `total_cards` | 1649 | 4.057 | 1.105 |
| `total_offsides` | 1649 | 3.435 | 1.244 |
| `total_goals` | 1649 | 2.939 | 0.950 |

## Missing-stat selection audit

For each target, complete and incomplete match samples are compared by season and by match outcome. Team rates include home and away appearances; teams need at least 20 appearances to enter the ranking. The team table includes only targets with at least one missing team value.

| Target | Season | Played matches | Complete labels | Missing labels | Missing rate |
|---|---|---:|---:|---:|---:|
| Corners | 2022-23 | 380 | 367 | 13 | 3.4% |
| Corners | 2023-24 | 380 | 362 | 18 | 4.7% |
| Corners | 2024-25 | 380 | 356 | 24 | 6.3% |
| Corners | 2025-26 | 380 | 369 | 11 | 2.9% |
| Corners | 2026-27 | 129 | 126 | 3 | 2.3% |
| Throw-ins | 2022-23 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2023-24 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2024-25 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2025-26 | 380 | 380 | 0 | 0.0% |
| Throw-ins | 2026-27 | 129 | 129 | 0 | 0.0% |
| Saves | 2022-23 | 380 | 380 | 0 | 0.0% |
| Saves | 2023-24 | 380 | 380 | 0 | 0.0% |
| Saves | 2024-25 | 380 | 380 | 0 | 0.0% |
| Saves | 2025-26 | 380 | 380 | 0 | 0.0% |
| Saves | 2026-27 | 129 | 129 | 0 | 0.0% |
| Cards | 2022-23 | 380 | 380 | 0 | 0.0% |
| Cards | 2023-24 | 380 | 380 | 0 | 0.0% |
| Cards | 2024-25 | 380 | 380 | 0 | 0.0% |
| Cards | 2025-26 | 380 | 380 | 0 | 0.0% |
| Cards | 2026-27 | 129 | 129 | 0 | 0.0% |
| Offsides | 2022-23 | 380 | 380 | 0 | 0.0% |
| Offsides | 2023-24 | 380 | 380 | 0 | 0.0% |
| Offsides | 2024-25 | 380 | 380 | 0 | 0.0% |
| Offsides | 2025-26 | 380 | 380 | 0 | 0.0% |
| Offsides | 2026-27 | 129 | 129 | 0 | 0.0% |

### Missingness versus match outcome

| Target | Usable label coverage | Sample | Home win | Draw | Away win | Mean total goals |
|---|---:|---|---:|---:|---:|---:|
| Corners | 95.8% | Complete (1580) | 44.1% | 24.6% | 31.3% | 2.946 |
| Corners | 95.8% | Missing (69) | 50.7% | 20.3% | 29.0% | 2.783 |
| Throw-ins | 100.0% | Complete (1649) | 44.4% | 24.4% | 31.2% | 2.939 |
| Saves | 100.0% | Complete (1649) | 44.4% | 24.4% | 31.2% | 2.939 |
| Cards | 100.0% | Complete (1649) | 44.4% | 24.4% | 31.2% | 2.939 |
| Offsides | 100.0% | Complete (1649) | 44.4% | 24.4% | 31.2% | 2.939 |

### Teams with the highest missing rates

| Target | Team | Appearances | Missing | Missing rate |
|---|---|---:|---:|---:|
| Corners | Leicester City | 76 | 4 | 5.3% |
| Corners | Southampton | 76 | 4 | 5.3% |
| Corners | Wolverhampton Wanderers | 152 | 7 | 4.6% |
| Corners | Ipswich Town | 51 | 2 | 3.9% |
| Corners | Aston Villa | 165 | 6 | 3.6% |

## Known data limits

- Training excludes rows when a target remains unavailable. Saves, corners, cards, and offsides use event-derived fallbacks for missing stats values, so provider coverage no longer determines whether a saves match label is usable when a complete event stream is available.
- Event-derived values fill only missing stats values. The source metric remains available in a `_raw` column, and provider coverage remains visible through `_reported` flags. A match without a usable event stream and without the provider value can still have a missing target.
- The historical `home_xg`, `away_xg`, and `total_xg` columns are an aggregate-stat proxy. It is produced only when all required inputs are present; it is not official Opta shot-level xG or a trained xG model.
- The current season is incomplete. Its season holdout is marked partial and should not be compared as if it were a full-season result.
