# UI Components Module

Top-level feature views, shared primitives (`common/`), and domain subpackages for multi-competition fixtures, profiles, statistics, match detail, and ML prediction / audit views.

> [!NOTE]
> **Related Documentation & Standards:**
> - **Design & Architecture:** [`restrained-ui-design-standard`](../../../.agents/skills/restrained-ui-design-standard/SKILL.md) · [`frontend-modular-architecture`](../../../.agents/skills/frontend-modular-architecture/SKILL.md) · [`frontend/README.md`](../../README.md)
> - **Backend Counterpart:** [`src/api/README.md`](../../../src/api/README.md) · [`docs/model_api_integration.md`](../../../docs/model_api_integration.md)
> - **Key Entry Points:** [`App.jsx`](../App.jsx) · [`Sidebar.jsx`](Sidebar.jsx) · [`FixturesTab.jsx`](FixturesTab.jsx) · [`MatchDetailPage.jsx`](MatchDetailPage.jsx) · [`ModelAuditTab.jsx`](ModelAuditTab.jsx) · [`TeamProfilesTab.jsx`](TeamProfilesTab.jsx) · [`PlayerProfilesTab.jsx`](PlayerProfilesTab.jsx) · [`PlayerCompareTab.jsx`](PlayerCompareTab.jsx) · [`RefereesTab.jsx`](RefereesTab.jsx) · [`StatsTab.jsx`](StatsTab.jsx)

## Business Rules & Invariants
- **Shared Primitives (`common/`):** `Badge`, `Button`, `Card`, `CommandPalette` (`Cmd+K` club/player quick jump), `CompetitionSelector`, `EmptyState` (title + description), `ErrorBoundary`, `InlineError` (title + retry), `Input`, `KpiCard` (label, value, meta; `tone` default / positive / negative / accent colors the value), `ChartPoint` and `ChartTooltip` (`ChartTooltip.jsx`: hoverable, focusable and tappable chart marks with an edge-anchored tooltip, shared with nbaModelApp), `ModalDialog` (`<dialog closedby="any">`), `PageHeader` (the page h1), `Select`, `Skeleton`, `Tabs` / `SegmentedControl`, `TabBar` (adapter over `Tabs`), `ThemeToggle`. Data views render loading skeletons, empty states and retryable error states rather than bespoke spinners.
- **Selection:** tabs use `Tabs` (underline or segmented), view switches and filters use `SegmentedControl`, selected rows and chips use teal (`bg-accent-teal-50 text-accent-teal-800`); `bg-primary` is only the primary CTA.
- **Match detail:** `MatchDetailPage` is the only match view; tabs call `onSelectMatch` instead of opening their own modal.
- **Capability-Gated Navigation:** `ModelAuditTab` is shown only when `hasAudit` is true (`premier_league`), and prediction views check `hasModel` / `hasModelPrediction` so UCL/UEL never render model widgets.
- **Domain Subpackages:** `fixtures/` (`FixturesGameweeksView`, `FixturesStandingsView`, `FixtureMatchCard`, `FixtureMatchRow`, `KnockoutBracket`), `match-detail/` (`MatchPredictionTab`, `MatchEventsTab`, `MatchTimelineTab`, `MatchLineupsTab`, `MatchStatsTab`, `MatchOddsTab`, `MatchScoreboard`), `model-audit/` (`AuditPredictionsTable` one row per audited match with an expandable `AuditMarketDetail`, `AuditBaselinesSection`, `AuditChartsSection` ChartFrame-style rolling accuracy and calibration charts, `AuditBacktestCalibration`), `player-profile/` (`PlayerSearchPanel`, `PlayerDiscoveryGrid`, `PlayerProfileHeader`, `PlayerFormTrend`, `PlayerMatchHistory`), `stats/`, and `team-profile/`.
- **Change rule:** Run `npm run lint:design && npm run lint && npm run build` inside `frontend/` after any component or CSS edit.
