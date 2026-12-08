// Seasons that have data, per competition. UEFA competitions have no "all seasons" view: tables, squads and
// ties are per season, so a mixed view would be misleading.
export const PREMIER_LEAGUE_SEASONS = ['2026_27', '2025_26', '2024_25', '2023_24', '2022_23', '2021_22', '2020_21', '2019_20', 'all'];
export const UEFA_SEASONS = ['2026_27', '2025_26', '2024_25', '2023_24', '2022_23'];

// Bundesliga: DFL and ESPN statistics from 2019/20 (xG from 2021/22); per-season views like the other national leagues.
export const BUNDESLIGA_SEASONS = ['2026_27', '2025_26', '2024_25', '2023_24', '2022_23', '2021_22', '2020_21', '2019_20'];

// La Liga: fixtures, referees and ESPN player data from 2019/20; Opta team statistics and lineups from 2023/24.
export const LALIGA_SEASONS = BUNDESLIGA_SEASONS;

// Serie A: Lega Serie A team statistics and lineups and ESPN player data from 2019/20 (throw-ins from 2023/24, xG from 2024/25).
export const SERIEA_SEASONS = BUNDESLIGA_SEASONS;

// Ligue 1: LFP fixtures, officials and per-player Opta statistics and ESPN player data from 2019/20 (xG from 2024/25).
export const LIGUE1_SEASONS = BUNDESLIGA_SEASONS;

export const NATIONAL_LEAGUE_SEASONS = ['2026_27', '2025_26', '2024_25', '2023_24', '2022_23'];

export const seasonsFor = competitionKey => {
  if (competitionKey === 'premier_league') return PREMIER_LEAGUE_SEASONS;
  if (competitionKey === 'champions_league' || competitionKey === 'europa_league') return UEFA_SEASONS;
  if (competitionKey === 'bundesliga') return BUNDESLIGA_SEASONS;
  if (competitionKey === 'la_liga') return LALIGA_SEASONS;
  if (competitionKey === 'serie_a') return SERIEA_SEASONS;
  if (competitionKey === 'ligue_1') return LIGUE1_SEASONS;
  return NATIONAL_LEAGUE_SEASONS;
};
