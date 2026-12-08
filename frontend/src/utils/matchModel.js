const EUROPEAN_KEYS = ['champions_league', 'europa_league'];

/** Only competitions with a prediction model (the Premier League and the national leagues) predict; UEFA cup matches show data only. */
export const hasModelPrediction = (match, competitionHasModel) => (
  Boolean(competitionHasModel)
  && !EUROPEAN_KEYS.includes(match?.competition?.key)
  && ![2, 3].includes(Number(match?.competition_id))
);

/** Decimal odds equivalent of a model probability in percent (100 / p), e.g. 40 -> "2.50"; "-" when unusable. */
export const probabilityToOdds = (probabilityPct) => {
  const p = Number(probabilityPct);
  if (!Number.isFinite(p) || p <= 0) return '-';
  return (100 / p).toFixed(2);
};
