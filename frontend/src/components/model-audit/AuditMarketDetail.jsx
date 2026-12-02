const fairOdds = (prob) => {
  const p = Number(prob);
  return p > 0 ? (100 / p).toFixed(2) : '-';
};
const odds = (value) => (value ? Number(value).toFixed(2) : '-');
const signed = (value) => (value > 0 ? `+${value}` : `${value}`);

function StatusDot({ tone }) {
  const tones = {
    success: 'bg-status-success',
    warning: 'bg-status-warning',
    error: 'bg-status-error',
    muted: 'bg-text-muted',
  };
  return <span aria-hidden="true" className={`inline-block w-1.5 h-1.5 rounded-full shrink-0 ${tones[tone]}`} />;
}

export function HitStatus({ hit }) {
  if (hit === null || hit === undefined) {
    return (
      <span className="inline-flex items-center gap-1.5 text-sm text-text-secondary whitespace-nowrap">
        <StatusDot tone="muted" />
        Bekleniyor
      </span>
    );
  }
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap ${hit ? 'text-status-success-text' : 'text-status-error-text'}`}>
      <StatusDot tone={hit ? 'success' : 'error'} />
      {hit ? 'Tuttu' : 'Yanıldı'}
    </span>
  );
}

function DeviationStatus({ error, tolerance }) {
  if (error === null || error === undefined) return null;
  const close = Math.abs(error) <= tolerance;
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm whitespace-nowrap tabular-nums ${close ? 'text-status-success-text' : 'text-text-secondary'}`}>
      <StatusDot tone={close ? 'success' : 'muted'} />
      {signed(error)} sapma
    </span>
  );
}

/** Three-way 1X2 cells; `highlight` marks the selected outcome. */
function ThreeWay({ items, highlight }) {
  return (
    <div className="grid grid-cols-3 gap-1 text-center min-w-40">
      {items.map(({ key, label, value, sub }) => {
        const active = highlight === key;
        return (
          <div
            key={key}
            className={`rounded-sm border px-1 py-1 ${active ? 'border-accent-teal bg-accent-teal-50' : 'border-border-light'}`}
          >
            <span className="block text-xs text-text-tertiary">{label}</span>
            <span className={`block text-sm tabular-nums ${active ? 'font-semibold text-text-primary' : 'text-text-secondary'}`}>{value}</span>
            {sub && <span className="block text-xs text-text-tertiary tabular-nums">{sub}</span>}
          </div>
        );
      })}
    </div>
  );
}

function ValueLine({ primary, secondary, meta }) {
  return (
    <div className="flex flex-col">
      <span className="text-sm text-text-primary tabular-nums whitespace-nowrap">
        <span className="font-medium">{primary}</span>
        {secondary && <span className="ml-1 text-text-tertiary">{secondary}</span>}
      </span>
      {meta && <span className="text-xs text-text-tertiary tabular-nums whitespace-nowrap">{meta}</span>}
    </div>
  );
}

/** Market-by-market breakdown of one audited match: model, closing market, outcome and hit status. */
export default function AuditMarketDetail({ match: m }) {
  const modelOverPick = m.prob_over_25 >= 50.0 ? '2.5 üst' : '2.5 alt';
  const modelOverProb = m.prob_over_25 >= 50.0 ? m.prob_over_25 : (100 - m.prob_over_25).toFixed(1);
  const played = m.is_played !== false;
  const actualTotalGoals = m.home_score + m.away_score;
  const actualOverResult = actualTotalGoals > 2.5 ? 'üst' : 'alt';
  const bttsThreshold = m.btts_threshold || 56.6;
  const modelBttsPick = m.prob_btts >= bttsThreshold ? 'KG var' : 'KG yok';
  const modelBttsProb = m.prob_btts >= bttsThreshold ? m.prob_btts : (100 - m.prob_btts).toFixed(1);
  const actualBttsResult = m.home_score > 0 && m.away_score > 0 ? 'KG var' : 'KG yok';
  const actualWinnerLabel = m.actual_result === 'home' ? m.home_name : m.actual_result === 'away' ? m.away_name : 'Beraberlik';

  const rows = [
    {
      key: '1x2',
      title: 'Maç sonucu',
      sub: `Öngörü: ${m.favorite_label}`,
      model: (
        <ThreeWay
          highlight={m.predicted_winner}
          items={[
            { key: 'home', label: '1', value: `%${m.prob_home}`, sub: fairOdds(m.prob_home) },
            { key: 'draw', label: 'X', value: `%${m.prob_draw}`, sub: fairOdds(m.prob_draw) },
            { key: 'away', label: '2', value: `%${m.prob_away}`, sub: fairOdds(m.prob_away) },
          ]}
        />
      ),
      market: (
        <ThreeWay
          highlight={played ? m.actual_result : null}
          items={[
            { key: 'home', label: '1', value: odds(m.market_home_odds) },
            { key: 'draw', label: 'X', value: odds(m.market_draw_odds) },
            { key: 'away', label: '2', value: odds(m.market_away_odds) },
          ]}
        />
      ),
      actual: played ? <ValueLine primary={actualWinnerLabel} secondary={m.score} /> : <ValueLine primary="-" />,
      status: <HitStatus hit={m.hit_1x2} />,
    },
    {
      key: 'ou25',
      title: '2.5 alt / üst',
      sub: `Beklenen gol: ${m.expected_goals}`,
      model: <ValueLine primary={modelOverPick} secondary={`%${modelOverProb}`} meta={`Adil oran ${fairOdds(modelOverProb)}`} />,
      market: <ValueLine primary={odds(m.market_over_25_odds)} meta="Üst kapanış" />,
      actual: played ? <ValueLine primary={`${actualTotalGoals} gol`} secondary={actualOverResult} /> : <ValueLine primary="-" />,
      status: <HitStatus hit={m.hit_over_25} />,
    },
    {
      key: 'btts',
      title: 'Karşılıklı gol',
      sub: 'İki takım da atar mı',
      model: <ValueLine primary={modelBttsPick} secondary={`%${modelBttsProb}`} meta={`Adil oran ${fairOdds(modelBttsProb)}`} />,
      market: <ValueLine primary={odds(m.market_btts_odds)} meta="KG var kapanış" />,
      actual: played ? <ValueLine primary={actualBttsResult} /> : <ValueLine primary="-" />,
      status: <HitStatus hit={m.hit_btts} />,
    },
    {
      key: 'corners',
      title: 'Toplam korner',
      sub: 'Model beklentisi',
      model: <ValueLine primary={`${m.expected_corners} korner`} />,
      market: <ValueLine primary="9.5" meta="Standart çizgi" />,
      actual: <ValueLine primary={`${m.actual_corners ?? '-'} korner`} />,
      status: <DeviationStatus error={m.corner_error} tolerance={2} />,
    },
    {
      key: 'cards',
      title: 'Toplam kart',
      sub: 'Disiplin',
      model: <ValueLine primary={`${m.expected_cards} kart`} />,
      market: <ValueLine primary="3.5 / 4.5" meta="Standart çizgi" />,
      actual: <ValueLine primary={`${m.actual_cards ?? '-'} kart`} />,
      status: <DeviationStatus error={m.card_error} tolerance={1} />,
    },
  ];

  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead>
          <tr className="border-b border-border-light text-xs text-text-tertiary">
            <th scope="col" className="py-2 pr-3 font-medium">Pazar</th>
            <th scope="col" className="px-3 py-2 font-medium">Model</th>
            <th scope="col" className="px-3 py-2 font-medium">Piyasa ({m.bookmaker || 'Bet365'})</th>
            <th scope="col" className="px-3 py-2 font-medium">{played ? 'Gerçekleşen' : 'Sonuç'}</th>
            <th scope="col" className="py-2 pl-3 text-right font-medium">Durum</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border-light">
          {rows.map(row => (
            <tr key={row.key}>
              <th scope="row" className="py-2 pr-3 align-middle font-normal">
                <span className="block whitespace-nowrap font-medium text-text-primary">{row.title}</span>
                <span className="block whitespace-nowrap text-xs tabular-nums text-text-tertiary">{row.sub}</span>
              </th>
              <td className="px-3 py-2 align-middle">{row.model}</td>
              <td className="px-3 py-2 align-middle">{row.market}</td>
              <td className="px-3 py-2 align-middle">{row.actual}</td>
              <td className="py-2 pl-3 text-right align-middle">{row.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
