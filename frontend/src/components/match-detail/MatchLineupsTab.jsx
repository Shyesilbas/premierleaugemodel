import { ChevronRight, Users } from 'lucide-react';
import { Badge } from '../common/Badge';
import { Card } from '../common/Card';
import EmptyState from '../common/EmptyState';
import { SegmentedControl } from '../common/Tabs';
import PitchLineup from '../PitchLineup';
import PlayerAvatar from '../PlayerAvatar';
import { RedCardIcon, YellowCardIcon } from './eventIcons';

const ratingTone = (rating) =>
  rating >= 7.5 ? 'text-status-success-text' : rating < 5.5 ? 'text-status-error-text' : 'text-text-primary';

const fmt1 = (value) => (value != null && !Number.isNaN(Number(value)) ? Number(value).toFixed(1) : '-');
const signed = (value) => (value > 0 ? `+${value}` : `${value}`);

function PlayerContribution({ stat }) {
  return (
    <>
      {stat?.goals > 0 && <span className="text-xs tabular-nums text-status-success-text">{stat.goals} gol</span>}
      {stat?.assists > 0 && <span className="text-xs tabular-nums text-status-info-text">{stat.assists} asist</span>}
      {stat?.red_cards > 0 ? <RedCardIcon /> : stat?.yellow_cards > 0 ? <YellowCardIcon /> : null}
    </>
  );
}

function PlayerRow({ player, index, side, stats, isCompleted, compact = false, onClick, formatPosition }) {
  const stat = (stats || []).find(ps => String(ps.id) === String(player.id));
  const rating = stat?.rating != null ? stat.rating : player.rating;
  return (
    <button
      type="button"
      onClick={(e) => onClick(player, side, e)}
      className="group flex w-full cursor-pointer items-center justify-between gap-3 rounded px-2 py-2 text-left transition-colors hover:bg-background-tertiary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
      title={`${player.name} maç performansını görüntüle`}
    >
      <span className="flex min-w-0 items-center gap-2.5">
        <PlayerAvatar
          photoUrl={player.photo_url}
          name={player.name}
          shirt={player.shirt || index + 1}
          fallback="initials"
          size={compact ? 'w-6 h-6 text-xs' : 'w-8 h-8 text-xs'}
          className="shrink-0"
        />
        <span className="w-6 shrink-0 text-right text-xs tabular-nums text-text-tertiary">{player.shirt || (compact ? '' : index + 1)}</span>
        <span className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5">
          <span className={`truncate font-medium text-text-primary ${compact ? 'text-sm' : 'text-sm'}`}>{player.name}</span>
          {player.captain && <span className="text-xs text-text-tertiary">Kaptan</span>}
          <PlayerContribution stat={stat} />
        </span>
      </span>
      <span className="flex shrink-0 items-center gap-2.5">
        {rating != null ? (
          <span
            className={`text-sm font-semibold tabular-nums ${ratingTone(rating)}`}
            title={isCompleted ? `Maç performans reytingi: ${fmt1(rating)}/10` : `Form puanı: ${fmt1(rating)}/10`}
          >
            {fmt1(rating)}
          </span>
        ) : isCompleted ? (
          <span className="text-sm text-text-tertiary" title="Değerlendirilmedi">-</span>
        ) : null}
        <span className="w-10 text-right text-xs text-text-tertiary">{formatPosition(player.position)}</span>
        {!compact && <ChevronRight className="h-4 w-4 text-text-muted transition-colors group-hover:text-text-secondary" strokeWidth={1.5} aria-hidden="true" />}
      </span>
    </button>
  );
}

function TeamLineupCard({ lineup, team, side, stats, isCompleted, onPlayerClick, groupPlayersByPosition, formatPosition }) {
  return (
    <Card className="space-y-4 self-start">
      <div className="flex items-center justify-between gap-3 border-b border-border-light pb-3">
        <div className="flex min-w-0 items-center gap-3">
          <img src={team.badge} alt="" className="h-8 w-8 shrink-0 object-contain" />
          <div className="min-w-0">
            <h3 className="truncate text-sm font-semibold text-text-primary">{team.name}</h3>
            <span className="text-sm text-text-tertiary">{side === 'home' ? 'Ev sahibi' : 'Deplasman'}</span>
          </div>
        </div>
        {lineup?.formation && <Badge className="tabular-nums">{lineup.formation}</Badge>}
      </div>

      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <span className="text-sm font-medium text-text-primary">İlk 11 <span className="tabular-nums text-text-tertiary">({lineup?.starters?.length || 0})</span></span>
          <span className="text-xs text-text-tertiary">İstatistik için oyuncuya tıklayın</span>
        </div>

        {groupPlayersByPosition(lineup?.starters).map((group) => (
          <div key={group.key} className="space-y-1">
            <span className="block px-2 text-xs font-medium tabular-nums text-text-tertiary">{group.label} ({group.list.length})</span>
            <div>
              {group.list.map((p, idx) => (
                <PlayerRow
                  key={p.id || idx}
                  player={p}
                  index={idx}
                  side={side}
                  stats={stats}
                  isCompleted={isCompleted}
                  onClick={onPlayerClick}
                  formatPosition={formatPosition}
                />
              ))}
            </div>
          </div>
        ))}
      </div>

      {lineup?.substitutes?.length > 0 && (
        <div className="space-y-1 border-t border-border-light pt-4">
          <span className="block px-2 text-sm font-medium text-text-primary">
            Yedekler <span className="tabular-nums text-text-tertiary">({lineup.substitutes.length})</span>
          </span>
          <div className="grid grid-cols-1 sm:grid-cols-2">
            {lineup.substitutes.map((sub, idx) => (
              <PlayerRow
                key={sub.id || idx}
                player={sub}
                index={idx}
                side={side}
                stats={stats}
                isCompleted={isCompleted}
                compact
                onClick={onPlayerClick}
                formatPosition={formatPosition}
              />
            ))}
          </div>
        </div>
      )}
    </Card>
  );
}

function TeamRating({ name, ratings }) {
  return (
    <div className="min-w-0 px-3 text-center">
      <span className="block truncate text-sm text-text-tertiary">{name}</span>
      <span className="mt-0.5 block text-xl font-semibold tabular-nums text-text-primary">
        {fmt1(ratings.overall)} <span className="text-xs font-normal text-text-tertiary">/ 10</span>
      </span>
      <span className="mt-0.5 block text-xs tabular-nums text-text-tertiary">
        Hücum {fmt1(ratings.attack)} · Savunma {fmt1(ratings.defense)}
      </span>
    </div>
  );
}

export default function MatchLineupsTab({
  homeLineup,
  awayLineup,
  homeTeam,
  awayTeam,
  playerStats,
  lineupViewMode,
  setLineupViewMode,
  isCompleted,
  prediction,
  handlePlayerClick,
  groupPlayersByPosition,
  formatPosition,
}) {
  if (!homeLineup && !awayLineup) {
    return (
      <EmptyState
        icon={Users}
        title="Kadro açıklanmadı"
        description="Bu maç için henüz resmi kadro veya ilk 11 verisi açıklanmamış."
      />
    );
  }

  const analysis = prediction?.lineup_analysis;
  const impact = analysis?.lineup_impact;
  const ratingsFor = (lineup, xi) => ({
    overall: lineup?.team_ratings?.overall ?? xi?.team_overall,
    attack: lineup?.team_ratings?.attack ?? xi?.team_attack,
    defense: lineup?.team_ratings?.defense ?? xi?.team_defense,
  });
  const official = analysis?.is_official || isCompleted;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-text-primary">İlk 11 ve kadrolar</h2>
          <p className="text-sm text-text-tertiary">Taktik diziliş ve yedek kulübesi</p>
        </div>
        <SegmentedControl
          ariaLabel="Kadro görünümü"
          value={lineupViewMode}
          onChange={setLineupViewMode}
          items={[{ id: 'pitch', label: 'Saha' }, { id: 'list', label: 'Liste' }]}
        />
      </div>

      {(homeLineup?.team_ratings || analysis) && (
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-text-primary">
              {isCompleted ? 'Maç performansı ve oyuncu reytingleri' : 'İlk 11 formu ve model etkisi'}
            </h3>
            <Badge variant={official ? 'success' : 'neutral'} dot>
              {analysis?.status_label || (isCompleted ? 'Resmi kadrolar' : 'Muhtemel 11 baz alındı')}
            </Badge>
          </div>

          <div className="grid grid-cols-1 items-center gap-4 sm:grid-cols-3 sm:divide-x sm:divide-border-light">
            <TeamRating name={homeTeam?.name} ratings={ratingsFor(homeLineup, analysis?.home_xi)} />
            <div className="px-3 text-center">
              <span className="block text-sm text-text-tertiary">Kadro etkisi</span>
              {impact ? (
                <div className="mt-1 space-y-0.5 text-sm tabular-nums">
                  <p className="text-text-secondary">Gol <span className="font-semibold text-text-primary">{signed(impact.delta_home_goals)} / {signed(impact.delta_away_goals)}</span></p>
                  <p className="text-text-secondary">
                    Kart <span className={`font-semibold ${impact.delta_cards > 0 ? 'text-status-warning-text' : 'text-text-primary'}`}>{signed(impact.delta_cards)}</span>
                  </p>
                </div>
              ) : (
                <p className="mt-1 text-xs text-text-tertiary">Model çarpanları ilk 11 açıklandığında güncellenir.</p>
              )}
            </div>
            <TeamRating name={awayTeam?.name} ratings={ratingsFor(awayLineup, analysis?.away_xi)} />
          </div>

          {impact?.summary_text && (
            <p className="border-t border-border-light pt-3 text-center text-sm text-text-tertiary">{impact.summary_text}</p>
          )}
        </Card>
      )}

      {lineupViewMode === 'pitch' ? (
        <PitchLineup
          homeLineup={homeLineup}
          awayLineup={awayLineup}
          homeTeam={homeTeam}
          awayTeam={awayTeam}
          playerStats={playerStats}
          onPlayerClick={handlePlayerClick}
        />
      ) : (
        <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
          <TeamLineupCard
            lineup={homeLineup}
            team={homeTeam}
            side="home"
            stats={playerStats?.home}
            isCompleted={isCompleted}
            onPlayerClick={handlePlayerClick}
            groupPlayersByPosition={groupPlayersByPosition}
            formatPosition={formatPosition}
          />
          <TeamLineupCard
            lineup={awayLineup}
            team={awayTeam}
            side="away"
            stats={playerStats?.away}
            isCompleted={isCompleted}
            onPlayerClick={handlePlayerClick}
            groupPlayersByPosition={groupPlayersByPosition}
            formatPosition={formatPosition}
          />
        </div>
      )}
    </div>
  );
}
