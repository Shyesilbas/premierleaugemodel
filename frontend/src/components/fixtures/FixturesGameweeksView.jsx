import { formatDayLabel } from '../../utils/dateFormatters';
import { SearchX } from 'lucide-react';
import { Badge } from '../common/Badge';
import EmptyState from '../common/EmptyState';
import Skeleton from '../common/Skeleton';
import { getTeam } from '../../data/teams';
import FixtureMatchCard from './FixtureMatchCard';
import FixtureMatchRow from './FixtureMatchRow';

export default function FixturesGameweeksView({
  loading,
  filteredGameweeks,
  displayMode,
  currentGameweek,
  teamManagers,
  teamForms,
  pendingMatchIds,
  refreshingMatchId,
  onRefreshMatch,
  onMatchClick,
  onSelectTeam,
}) {
  return (
    <>
      {loading ? (
        <div className="space-y-4" aria-busy="true" aria-label="Maçlar yükleniyor">
          <Skeleton className="h-5 w-36" />
          <div className="space-y-px overflow-hidden rounded border border-border-light bg-background-primary shadow-sm">
            {Array.from({ length: 5 }, (_, i) => (
              <div key={i} className="flex items-center gap-4 px-4 py-3">
                <Skeleton className="h-4 w-14" />
                <Skeleton className="h-4 flex-1" />
                <Skeleton className="h-4 w-24" />
              </div>
            ))}
          </div>
        </div>
      ) : filteredGameweeks.length === 0 ? (
        <EmptyState
          icon={SearchX}
          title="Eşleşen maç yok"
          description="Arama veya filtrelerle eşleşen maç bulunamadı. Filtreleri temizleyip tekrar deneyin."
        />
      ) : (
              <div className="space-y-8">
                {filteredGameweeks.map(gwObj => {
                  const showHeader = filteredGameweeks.length > 1 || (gwObj.stage && gwObj.stage !== 'league');
                  const matchCount = gwObj.days.reduce((acc, d) => acc + d.matches.length, 0);

                  return (
                    <div key={gwObj.gameweek} className="space-y-4">
                      {showHeader && (
                        <div className="flex items-center justify-between border-b border-border-light pb-2">
                          <div className="flex items-center gap-2">
                            <h2 className="text-lg font-semibold text-text-primary">{gwObj.title || `Hafta ${gwObj.gameweek}`}</h2>
                            {gwObj.stage && gwObj.stage !== 'league' && (
                              <Badge>{gwObj.stage_title || 'Eleme turu'}</Badge>
                            )}
                          </div>
                          <span className="text-sm tabular-nums text-text-tertiary">{matchCount} maç</span>
                        </div>
                      )}

                      {/* Day Groups inside Gameweek */}
                      <div className="space-y-5">
                      {gwObj.days.map((dayObj, dayIdx) => (
                        <div key={dayIdx} className="space-y-2.5">
                          
                          {/* Day Subheader */}
                          <h3 className="px-1 text-sm font-medium text-text-tertiary">{formatDayLabel(dayObj.day)}</h3>

                          {/* Matches List or Grid for that Day */}
                          {displayMode === 'list' ? (
                            <div className="divide-y divide-border-light overflow-hidden rounded border border-border-light bg-background-primary shadow-sm">
                              {dayObj.matches.map(m => {
                                const home = getTeam(m.home_id, m.home_name);
                                const away = getTeam(m.away_id, m.away_name);
                                return (
                                  <FixtureMatchRow
                                    key={m.match_id}
                                    match={m}
                                    home={home}
                                    away={away}
                                    isPendingRefresh={pendingMatchIds?.has(Number(m.match_id))}
                                    isRefreshing={Number(refreshingMatchId) === Number(m.match_id)}
                                    onRefreshMatch={onRefreshMatch}
                                    onMatchClick={onMatchClick}
                                    onSelectTeam={onSelectTeam}
                                  />
                                );
                              })}
                            </div>
                          ) : (
                            /* Matches Grid for that Day (Detaylı Kartlar) */
                            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                              {dayObj.matches.map(m => {
                                const home = getTeam(m.home_id, m.home_name);
                                const away = getTeam(m.away_id, m.away_name);
                                const homeManager = teamManagers[String(m.home_id)];
                                const awayManager = teamManagers[String(m.away_id)];
                                return (
                                  <FixtureMatchCard
                                    key={m.match_id}
                                    match={m}
                                    home={home}
                                    away={away}
                                    homeManager={homeManager}
                                    awayManager={awayManager}
                                    currentGameweek={currentGameweek}
                                    homeForm={teamForms.get(Number(m.home_id)) || []}
                                    awayForm={teamForms.get(Number(m.away_id)) || []}
                                    isPendingRefresh={pendingMatchIds?.has(Number(m.match_id))}
                                    isRefreshing={Number(refreshingMatchId) === Number(m.match_id)}
                                    onRefreshMatch={onRefreshMatch}
                                    onMatchClick={onMatchClick}
                                    onSelectTeam={onSelectTeam}
                                  />
                                );
                              })}
                          </div>
                        )}

                        </div>
                      ))}
                    </div>

                  </div>
                  );
                })}
              </div>
            )}
    </>
  );
}
