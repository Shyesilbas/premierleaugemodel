import { probabilityToOdds } from '../../utils/matchModel';

const signed = (value) => (value > 0 ? `+${value}` : `${value}`);
const hasValue = (value) => value !== null && value !== undefined && value !== '';

function StatusDot({ tone }) {
  const tones = {
    success: 'bg-status-success',
    error: 'bg-status-error',
    muted: 'bg-text-muted',
  };
  return <span aria-hidden="true" className={`inline-block w-1.5 h-1.5 rounded-full shrink-0 ${tones[tone]}`} />;
}

/** Hit or miss as dot plus text; unplayed matches show a muted dash instead of a status. */
export function HitStatus({ hit }) {
  if (hit === null || hit === undefined) {
    return <span className="text-sm text-text-tertiary">-</span>;
  }
  return (
    <span className={`inline-flex items-center gap-1.5 text-sm font-medium whitespace-nowrap ${hit ? 'text-status-success-text' : 'text-status-error-text'}`}>
      <StatusDot tone={hit ? 'success' : 'error'} />
      {hit ? 'Tuttu' : 'Yanıldı'}
    </span>
  );
}

function Item({ label, children }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-text-tertiary">{label}</dt>
      <dd className="mt-0.5 text-sm tabular-nums text-text-secondary">{children}</dd>
    </div>
  );
}

/** Expected value, then the actual value and its deviation once the match is played. */
function ExpectedVsActual({ expected, actual, error, tolerance, played }) {
  if (!hasValue(expected)) return '-';
  const showActual = played && hasValue(actual);
  const close = hasValue(error) && Math.abs(error) <= tolerance;
  return (
    <>
      <span className="font-medium text-text-primary">{expected}</span>
      {showActual && (
        <>
          <span className="text-text-tertiary"> · gerçek </span>
          <span className="font-medium text-text-primary">{actual}</span>
          {hasValue(error) && (
            <span className={close ? 'text-status-success-text' : 'text-text-tertiary'}> ({signed(error)})</span>
          )}
        </>
      )}
    </>
  );
}

/**
 * Expanded audit row: only what the row itself does not show. Decimal odds equivalents of the model
 * probabilities, and expected goals, corners and cards (with actual values once played).
 */
export default function AuditMatchDetail({ match: m }) {
  const played = m.is_played !== false;
  const overIsPick = m.prob_over_25 >= 50;
  const overLabel = overIsPick ? '2.5 üst' : '2.5 alt';
  const overProb = overIsPick ? m.prob_over_25 : 100 - m.prob_over_25;
  const bttsThreshold = m.btts_threshold || 56.6;
  const bttsIsYes = m.prob_btts >= bttsThreshold;
  const bttsLabel = bttsIsYes ? 'KG var' : 'KG yok';
  const bttsProb = bttsIsYes ? m.prob_btts : 100 - m.prob_btts;
  const totalGoals = played && hasValue(m.home_score) && hasValue(m.away_score) ? m.home_score + m.away_score : null;

  const outcomes = [
    { key: 'home', label: '1', prob: m.prob_home },
    { key: 'draw', label: 'X', prob: m.prob_draw },
    { key: 'away', label: '2', prob: m.prob_away },
  ];

  return (
    <dl className="grid grid-cols-2 gap-x-6 gap-y-3 sm:grid-cols-3 lg:grid-cols-5">
      <Item label="1X2 oran karşılığı">
        {outcomes.map(({ key, label, prob }, idx) => (
          <span key={key}>
            {idx > 0 && <span className="text-text-tertiary"> · </span>}
            <span className="text-text-tertiary">{label} </span>
            <span className={key === m.predicted_winner ? 'font-medium text-accent-teal' : 'text-text-primary'}>
              {probabilityToOdds(prob)}
            </span>
          </span>
        ))}
      </Item>
      <Item label="Gol tahmini oranı">
        <span className="text-text-tertiary">{overLabel} </span>
        <span className="text-text-primary">{probabilityToOdds(overProb)}</span>
        <span className="text-text-tertiary"> · {bttsLabel} </span>
        <span className="text-text-primary">{probabilityToOdds(bttsProb)}</span>
      </Item>
      <Item label="Beklenen gol">
        <ExpectedVsActual expected={m.expected_goals} actual={totalGoals} played={played} />
      </Item>
      <Item label="Beklenen korner">
        <ExpectedVsActual expected={m.expected_corners} actual={m.actual_corners} error={m.corner_error} tolerance={2} played={played} />
      </Item>
      <Item label="Beklenen kart">
        <ExpectedVsActual expected={m.expected_cards} actual={m.actual_cards} error={m.card_error} tolerance={1} played={played} />
      </Item>
    </dl>
  );
}
