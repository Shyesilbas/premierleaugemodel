import { ArrowRight, ChevronRight, Shield } from 'lucide-react';
import { formatSeasonLabel } from '../../utils/dateFormatters';
import { Badge } from '../common/Badge';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';

export default function TeamManagerHistorySection({
  activeTeamTab,
  teamSeason,
  managerChanges,
  displayManager,
  onSelectManager,
}) {
  if (activeTeamTab !== 'managers') return null;

  return (
    <div className="space-y-4">
      {displayManager?.name?.display && (
        <Card as="section" aria-label="Mevcut teknik direktör" className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0">
            <span className="inline-flex items-center gap-1.5 text-xs text-text-tertiary">
              <span className="h-1.5 w-1.5 rounded-full bg-status-success" aria-hidden="true" />
              <span>Görevdeki teknik direktör</span>
            </span>
            <h2 className="mt-1 truncate text-base font-semibold text-text-primary">{displayManager.name.display}</h2>
          </div>

          {onSelectManager && (
            <button
              type="button"
              onClick={() => onSelectManager(displayManager)}
              className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded border border-border bg-background-primary px-3 text-sm font-medium text-text-primary transition-colors hover:border-card-border-hover hover:text-accent-teal focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              <span>Rakip performansı</span>
              <ChevronRight className="h-4 w-4 text-text-tertiary" strokeWidth={1.5} aria-hidden="true" />
            </button>
          )}
        </Card>
      )}

      <Card as="section" padding="none" aria-labelledby="team-manager-history-title" className="overflow-hidden">
        <div className="flex items-center justify-between gap-3 border-b border-border-light px-4 py-3 sm:px-5">
          <div>
            <h2 id="team-manager-history-title" className="text-sm font-semibold text-text-primary">Teknik direktör değişiklikleri</h2>
            <p className="text-sm text-text-tertiary">
              {teamSeason === 'all' ? 'Tüm kayıtlı sezonlar' : `${formatSeasonLabel(teamSeason)} sezonu`}
            </p>
          </div>
          <span className="text-sm tabular-nums text-text-secondary">{managerChanges.length} değişiklik</span>
        </div>
        {managerChanges.length ? (
          <ul className="divide-y divide-border-light">
            {managerChanges.map((change, index) => {
              const interim = change.appointment_type === 'interim';
              return (
                <li key={`${change.season}-${change.appointment_date}-${index}`} className="flex items-center gap-3 px-4 py-3 sm:px-5">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
                      <span className="text-text-secondary">{change.outgoing_manager}</span>
                      <ArrowRight className="h-3.5 w-3.5 text-text-tertiary" strokeWidth={1.5} aria-label="yerine" />
                      <span className="font-medium text-text-primary">{change.incoming_manager}</span>
                    </div>
                    <p className="mt-0.5 text-xs tabular-nums text-text-tertiary">
                      {new Date(`${change.appointment_date}T12:00:00`).toLocaleDateString('tr-TR', { day: 'numeric', month: 'long', year: 'numeric' })}
                      {' · '}{formatSeasonLabel(change.season)}
                      {' · '}Hafta {change.gameweek}
                    </p>
                  </div>
                  <Badge variant={interim ? 'warning' : 'neutral'} className="shrink-0">
                    {interim ? 'Geçici' : 'Atama'}
                  </Badge>
                </li>
              );
            })}
          </ul>
        ) : (
          <EmptyState
            compact
            bordered={false}
            icon={Shield}
            title="Değişiklik yok"
            description="Bu sezon için kayıtlı teknik direktör değişikliği yok."
          />
        )}
      </Card>
    </div>
  );
}
