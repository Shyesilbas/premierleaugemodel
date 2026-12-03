import React from 'react';
import { Swords, Trophy } from 'lucide-react';
import EmptyState from '../common/EmptyState';
import InlineError from '../common/InlineError';
import Skeleton from '../common/Skeleton';
import { REASON_SUFFIX } from '../../utils/knockout';
import { formatShortDay } from '../../utils/dateFormatters';
import { handleTeamBadgeError } from '../../utils/imageFallbacks';

// Columns read left to right, play-off to final. The API orders every round so that tie i of a round feeds tie i of
// the next one (same count, e.g. play-off -> last 16) or ties 2i and 2i+1 feed tie i (half the count). Each card sits
// in an equal-height slot, so the card that a pair feeds is centred between them and the connector lines meet.
const COLUMN_MIN_REM = 13;

const goalsOf = (leg, teamId) => {
  if (leg.home_score == null || leg.away_score == null) return null;
  return leg.home.id === teamId
    ? { goals: leg.home_score, shootout: leg.home_penalties }
    : { goals: leg.away_score, shootout: leg.away_penalties };
};

function LegCell({ leg, teamId, onSelectLeg }) {
  const score = goalsOf(leg, teamId);
  return (
    <button
      type="button"
      onClick={() => onSelectLeg(leg.match_id)}
      title={`${leg.leg ? `${leg.leg}. maç: ` : ''}${leg.home.name} - ${leg.away.name}`}
      className="w-5 cursor-pointer rounded-sm text-center tabular-nums text-text-tertiary transition-colors hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
    >
      {score ? score.goals : '-'}
      {score?.shootout != null && <sup className="ml-px">{score.shootout}</sup>}
    </button>
  );
}

function TieCard({ tie, onSelectTeam, onSelectLeg }) {
  const twoLegs = tie.legs.length > 1;
  const decided = tie.winner_id != null;
  const played = tie.legs.some(leg => leg.home_score != null);
  const how = REASON_SUFFIX[tie.reason];
  const total = team => {
    if (twoLegs) return tie.aggregate ? tie.aggregate[team.id] : null;
    return goalsOf(tie.legs[0], team.id)?.goals ?? null;
  };

  return (
    <div className="w-full overflow-hidden rounded border border-border-light bg-background-primary shadow-sm">
      {tie.teams.map(team => {
        const won = tie.winner_id === team.id;
        const lost = decided && !won;
        return (
          <div key={team.id} className="flex items-center gap-2 px-2.5 py-1.5 text-sm">
            <img src={team.logo} alt="" className="h-4 w-4 shrink-0 object-contain" onError={handleTeamBadgeError} />
            <button
              type="button"
              onClick={() => onSelectTeam?.(team.id)}
              title={team.name}
              className={`min-w-0 flex-1 cursor-pointer truncate rounded-sm text-left hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
                won ? 'font-semibold text-text-primary' : lost ? 'text-text-tertiary' : 'text-text-primary'
              }`}
            >
              {team.name}
            </button>
            {twoLegs && played && (
              <span className="flex shrink-0 items-center text-xs">
                {tie.legs.map(leg => <LegCell key={leg.match_id} leg={leg} teamId={team.id} onSelectLeg={onSelectLeg} />)}
              </span>
            )}
            {played ? (
              <span className={`w-6 shrink-0 text-right tabular-nums ${won ? 'font-semibold text-accent-teal' : lost ? 'text-text-tertiary' : 'text-text-primary'}`}>
                {total(team) ?? '-'}
                {!twoLegs && goalsOf(tie.legs[0], team.id)?.shootout != null && (
                  <sup className="ml-px text-text-tertiary">{goalsOf(tie.legs[0], team.id).shootout}</sup>
                )}
              </span>
            ) : null}
          </div>
        );
      })}
      {(!played || how) && (
        <div className="border-t border-border-light px-2.5 py-1 text-xs text-text-tertiary">
          {!played ? (
            <button
              type="button"
              onClick={() => onSelectLeg(tie.legs[0].match_id)}
              className="cursor-pointer rounded-sm tabular-nums hover:text-text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus"
            >
              {tie.legs.map(leg => formatShortDay(leg.kickoff_label)).filter(Boolean).join(' · ') || 'Tarih belli değil'}
            </button>
          ) : (
            <span>Tur {how} geçildi</span>
          )}
        </div>
      )}
    </div>
  );
}

/** One tie in its slot, with the connector stubs towards the previous and next rounds. */
function Slot({ children, stubLeft, stubRight }) {
  return (
    <div className="relative flex flex-1 items-center py-1.5">
      {stubLeft && <span aria-hidden="true" className="absolute -left-3 top-1/2 h-px w-3 bg-border" />}
      {children}
      {stubRight && <span aria-hidden="true" className="absolute -right-3 top-1/2 h-px w-3 bg-border" />}
    </div>
  );
}

function RoundColumn({ round, mergesIntoNext, feedsNext, fedByPrevious, onSelectTeam, onSelectLeg, champion }) {
  const showChampion = round.stage === 'final' && champion;
  const cards = round.ties.map(tie => (
    <Slot key={`${tie.stage}-${tie.teams.map(team => team.id).join('-')}`} stubLeft={fedByPrevious} stubRight={feedsNext}>
      <div className="relative w-full">
        <TieCard tie={tie} onSelectTeam={onSelectTeam} onSelectLeg={onSelectLeg} />
        {/* under the final card, out of the flow so the card stays centred on the connector */}
        {showChampion && (
          <p className="absolute inset-x-0 top-full mt-2 flex items-center gap-1.5 text-sm">
            <Trophy size={14} strokeWidth={1.5} className="shrink-0 text-accent-teal" aria-hidden="true" />
            <span className="text-text-tertiary">Şampiyon</span>
            <span className="truncate font-semibold text-text-primary">{champion.name}</span>
          </p>
        )}
      </div>
    </Slot>
  ));
  // Ties 2i and 2i+1 feed the same next tie: group them so one vertical line joins their stubs.
  const body = mergesIntoNext
    ? Array.from({ length: Math.ceil(cards.length / 2) }, (_, i) => (
      <div key={i} className="relative flex flex-1 flex-col">
        {cards.slice(2 * i, 2 * i + 2)}
        {cards.length > 2 * i + 1 && <span aria-hidden="true" className="absolute -right-3 bottom-1/4 top-1/4 w-px bg-border" />}
      </div>
    ))
    : cards;

  return (
    <section className="flex min-w-0 flex-col" aria-label={round.title}>
      <h3 className="mb-1 text-xs font-medium text-text-tertiary">{round.title}</h3>
      <div className="flex flex-1 flex-col">
        {body}
      </div>
    </section>
  );
}

export default function KnockoutBracket({ bracket, loading, error, onRetry, matchesById, onSelectMatch, onSelectTeam }) {
  if (loading) {
    return (
      <div className="grid grid-cols-5 gap-6" aria-busy="true">
        {[8, 8, 4, 2, 1].map((rows, column) => (
          <div key={column} className="flex flex-col justify-around gap-3">
            {Array.from({ length: rows }).map((_, row) => <Skeleton key={row} className="h-16" />)}
          </div>
        ))}
      </div>
    );
  }
  if (error) return <InlineError title="Turnuva ağacı yüklenemedi" message="Eşleşmeler alınamadı. Bağlantıyı kontrol edip tekrar deneyin." onRetry={onRetry} />;

  const rounds = bracket?.rounds || [];
  if (!rounds.length) {
    return <EmptyState icon={Swords} title="Eleme turları belli değil" description="Lig aşaması bittiğinde eşleşmeleri buradan takip edebilirsiniz." />;
  }

  const selectLeg = matchId => {
    const match = matchesById.get(Number(matchId));
    if (match) onSelectMatch?.(match);
  };
  const linked = (a, b) => Boolean(a && b) && (a.ties.length === b.ties.length || a.ties.length === 2 * b.ties.length);

  return (
    <div className="overflow-x-auto pb-2">
      <div
        className="grid gap-x-6"
        style={{ gridTemplateColumns: `repeat(${rounds.length}, minmax(${COLUMN_MIN_REM}rem, 1fr))` }}
      >
        {rounds.map((round, index) => {
          const next = rounds[index + 1];
          const previous = rounds[index - 1];
          return (
            <RoundColumn
              key={round.stage}
              round={round}
              feedsNext={linked(round, next)}
              mergesIntoNext={Boolean(next) && round.ties.length === 2 * next.ties.length}
              fedByPrevious={linked(previous, round)}
              onSelectTeam={onSelectTeam}
              onSelectLeg={selectLeg}
              champion={bracket.champion}
            />
          );
        })}
      </div>
    </div>
  );
}
