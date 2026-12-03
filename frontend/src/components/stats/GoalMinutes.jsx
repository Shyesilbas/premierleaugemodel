import { useState } from 'react';
import { ChevronDown } from 'lucide-react';
import { SegmentedControl } from '../common/Tabs';
import { StatsCard } from './statsParts';

function Bars({ labels, scored, conceded, max }) {
  return (
    <div className="grid gap-2" style={{ gridTemplateColumns: `repeat(${labels.length}, minmax(0, 1fr))` }}>
      {labels.map((label, index) => (
        <div key={label} className="flex min-w-0 flex-col items-center gap-2">
          <div className="flex h-36 w-full items-end justify-center gap-1">
            <div className="flex h-full w-5 flex-col items-center justify-end sm:w-7">
              <span className="mb-1 text-xs font-medium tabular-nums text-text-primary">{scored[index]}</span>
              <div className="w-full rounded-sm bg-accent-teal" style={{ height: `${max ? (scored[index] / max) * 100 : 0}%` }} />
            </div>
            {conceded && (
              <div className="flex h-full w-5 flex-col items-center justify-end sm:w-7">
                <span className="mb-1 text-xs tabular-nums text-text-secondary">{conceded[index]}</span>
                <div className="w-full rounded-sm bg-text-muted" style={{ height: `${max ? (conceded[index] / max) * 100 : 0}%` }} />
              </div>
            )}
          </div>
          <span className="text-xs tabular-nums text-text-secondary">{label}</span>
        </div>
      ))}
    </div>
  );
}

export default function GoalMinutes({ data, isWeek, gameweek, cumulativeLabel }) {
  const [teamId, setTeamId] = useState('all');
  const [view, setView] = useState('scope');
  const showScope = isWeek && view === 'scope';
  const labels = data?.labels || [];
  const team = data?.teams?.find((entry) => String(entry.team.id) === String(teamId));

  let scored = showScope ? data?.league_scope || [] : data?.league || [];
  let conceded = null;
  if (team) {
    scored = showScope ? team.scope_scored : team.scored;
    conceded = showScope ? team.scope_conceded : team.conceded;
  }
  const total = scored.reduce((sum, value) => sum + value, 0);
  const concededTotal = conceded ? conceded.reduce((sum, value) => sum + value, 0) : 0;
  const max = Math.max(1, ...scored, ...(conceded || []));

  return (
    <StatsCard title="Gol dakikaları" meta={showScope ? `Hafta ${gameweek}` : cumulativeLabel}>
      <div className="flex flex-col gap-4 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <div className="relative">
              <select
                id="goal-minutes-team"
                aria-label="Takım seçimi"
                value={teamId}
                onChange={(event) => setTeamId(event.target.value)}
                className="h-9 min-w-44 cursor-pointer appearance-none rounded border border-border bg-background-primary pl-3 pr-8 text-sm font-medium text-text-primary transition-colors duration-150 ease-out hover:border-card-border-hover focus:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
              >
                <option value="all">Tüm lig</option>
                {(data?.teams || []).map((entry) => (
                  <option key={entry.team.id} value={entry.team.id}>{entry.team.name}</option>
                ))}
              </select>
              <ChevronDown className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />
            </div>

            {isWeek && (
              <SegmentedControl
                ariaLabel="Dönem"
                value={view}
                onChange={setView}
                items={[{ id: 'scope', label: 'Bu hafta' }, { id: 'cumulative', label: `Hafta ${gameweek} itibarıyla` }]}
              />
            )}
          </div>

          <div className="flex items-center gap-4 text-xs text-text-secondary">
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden="true" className="h-2.5 w-2.5 rounded-sm bg-accent-teal" />
              Atılan gol
            </span>
            {conceded && (
              <span className="inline-flex items-center gap-1.5">
                <span aria-hidden="true" className="h-2.5 w-2.5 rounded-sm bg-text-muted" />
                Yenen gol
              </span>
            )}
            <span className="tabular-nums">Toplam {total}{conceded ? ` / ${concededTotal}` : ''}</span>
          </div>
        </div>

        {total === 0 && concededTotal === 0 ? (
          <p className="py-8 text-center text-sm text-text-secondary">
            {showScope && team ? 'Bu takımın bu haftaki maçında gol olmadı ya da maç oynanmadı.' : 'Bu kapsamda gol kaydı yok.'}
          </p>
        ) : (
          <Bars labels={labels} scored={scored} conceded={conceded} max={max} />
        )}
      </div>
    </StatsCard>
  );
}
