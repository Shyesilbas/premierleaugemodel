# Context Module (`frontend/src/context/`)

Global competition selection state and capability-flag registry (`hasModel`, `hasAudit`, `richData`, `hasTeamProfile`, `hasScoreStates`, `syncKinds`).

> [!NOTE]
> **Related Documentation & Runbooks:**
> - **Backend Registry:** [`src/competitions/README.md`](../../../src/competitions/README.md) · [`docs/data_sources.md`](../../../docs/data_sources.md)
> - **Key Entry Points:** [`CompetitionContext.jsx`](CompetitionContext.jsx) · [`competitionState.js`](competitionState.js) · [`ThemeContext.jsx`](ThemeContext.jsx) · [`themeState.js`](themeState.js)

## Business Rules & Invariants
- **Theme State (`ThemeContext.jsx`, `themeState.js`):** Persists light/dark mode (`pl-intel-theme` in `localStorage`) and toggles `:root.light` / `:root.dark` classes seamlessly.
- **Single Capability Registry (`COMPETITIONS`):** Defines `premier_league`, `champions_league`, `europa_league`, `bundesliga`, `la_liga`, `serie_a` and `ligue_1` (data-only; each `logo` is the league emblem without its wordmark under `public/competitions/`, and `CompetitionSelector` shows the `abbr` for a competition with `logo: null`) flags:
  - `hasModel`: `true` for `premier_league`, `bundesliga`, `la_liga` and `serie_a`; `false` for UEFA cups and `ligue_1` (data only, no model yet).
  - `hasAudit`: `true` for `premier_league`, `bundesliga`, `la_liga` and `serie_a`; `false` for UEFA cups and `ligue_1` (`ModelAuditTab`; the national leagues score finished matches with walk-forward predictions, `evaluation_type: walk_forward`).
  - `richData`: `true` for `premier_league`; `false` elsewhere (pre-loads club badges on mount via `getTeams`).
  - `hasTeamProfile`: `true` for `premier_league`, `bundesliga`, `la_liga`, `serie_a`, `ligue_1`: the team profile's game profile tab (tactics from `/api/teams/tactics`, attacking leaders from `/api/teams/attacking-leaders`; the other leagues show only the metrics their feeds record).
  - `hasScoreStates`: `true` for `premier_league` only: the score-state tab (`/api/teams/scenarios`) needs minute-by-minute shot and corner events, which the stored ESPN summaries of the other leagues do not keep.
- **Persistence:** Persists selected competition key in `localStorage` (`plm_competition`). There is no per-competition accent: every competition uses the shared teal accent.
- **Change rule:** Keep capability flags aligned with `config/competitions.yaml` and `src/api/routes/predict.py`.
