import React from 'react';
import { useCompetition } from '../../context/competitionState';

// Segmented logo switch. Logos are data, so the active item lifts on the track instead of taking a color.
export default function CompetitionSelector({ compact = false }) {
  const { competitionKey, selectCompetition, competitionsList } = useCompetition();

  return (
    <div
      role="group"
      aria-label="Turnuva seçici"
      className={`inline-flex items-center gap-1 rounded border border-border bg-background-secondary p-1 ${
        compact ? 'w-full justify-between' : ''
      }`}
    >
      {competitionsList.map((comp) => {
        const isSelected = comp.key === competitionKey;
        return (
          <button
            key={comp.key}
            type="button"
            aria-pressed={isSelected}
            aria-label={comp.name}
            title={comp.name}
            onClick={() => selectCompetition(comp.key)}
            className={`flex h-7 cursor-pointer items-center justify-center rounded-sm px-2.5 transition duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-border-focus ${
              compact ? 'flex-1' : ''
            } ${
              isSelected
                ? 'bg-background-primary shadow-sm'
                : 'opacity-60 hover:opacity-100'
            }`}
          >
            {comp.logo ? (
              <img src={comp.logo} alt="" className="h-5 w-auto object-contain" />
            ) : (
              <span className="text-xs font-semibold text-text-primary">{comp.abbr}</span>
            )}
          </button>
        );
      })}
    </div>
  );
}
