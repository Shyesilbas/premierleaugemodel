import { getJson, getJsonChecked, loadApiFresh, requestJson, withQuery } from './apiClient';

export const getMatchDetails = (matchId) => loadApiFresh(`/api/match/${matchId}/details`);
export async function getRecentMatchForm(matchId) {
  const { response, data } = await requestJson(`/api/match/${matchId}/recent-form`, { cache: 'no-cache' });
  return response.ok ? data : { form: {} };
}

export function getMatchPrediction(homeId, awayId, matchId, season, competition) {
  return getJson(withQuery('/api/predict', {
    home_id: homeId,
    away_id: awayId,
    match_id: matchId,
    season: season && season !== '2026_27' ? season : undefined,
    competition: competition && competition !== 'premier_league' ? competition : undefined,
  }));
}

/** The two teams' last (up to five) finished meetings in this competition before the match. */
export const getMatchHeadToHead = (matchId) => getJsonChecked(
  `/api/match/${matchId}/head-to-head`,
  undefined,
  'Karşılaşma geçmişi alınamadı',
);
