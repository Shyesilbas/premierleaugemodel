import React, { useMemo, useState } from 'react';
import { User } from 'lucide-react';

function buildPhotoCandidates(primaryUrl) {
  if (!primaryUrl) return [];
  const urls = [primaryUrl];

  // Premier League: if 2025/26+ portrait fails (e.g. player left before 2025/26), fall back to legacy 2024/25 CDN.
  const plNew = /resources\.premierleague\.com\/premierleague25\/photos\/players\/110x140\/(\d+)\.png$/.exec(primaryUrl);
  if (plNew) {
    urls.push(`https://resources.premierleague.com/premierleague/photos/players/250x250/p${plNew[1]}.png`);
  }

  // UEFA: if current season portrait is missing, fall back to the previous season's portrait.
  const uefa = /^(https:\/\/img\.uefa\.com\/imgml\/TP\/players\/\d+\/)(\d{4})(\/324x324\/\d+\.jpg)$/.exec(primaryUrl);
  if (uefa) {
    const prevYear = Number(uefa[2]) - 1;
    if (prevYear >= 2022) {
      urls.push(`${uefa[1]}${prevYear}${uefa[3]}`);
    }
  }

  return urls;
}

export default function PlayerAvatar({
  player,
  photoUrl,
  name,
  shirt,
  size = 'md',
  shape = 'circle',
  fallback = 'initials',
  className = '',
  imgClassName = '',
}) {
  const resolvedPhoto = photoUrl !== undefined ? photoUrl : player?.photo_url;
  const resolvedName = name !== undefined ? name : player?.name;
  const resolvedShirt = shirt !== undefined ? shirt : player?.shirt;

  const candidates = useMemo(() => buildPhotoCandidates(resolvedPhoto), [resolvedPhoto]);
  const [attemptState, setAttemptState] = useState({ src: resolvedPhoto, index: 0 });
  const attemptIndex = attemptState.src === resolvedPhoto ? attemptState.index : 0;
  const activeUrl = candidates[attemptIndex] || null;

  // Size mapping
  const sizeMap = {
    xs: 'w-6 h-6 text-xs',
    sm: 'w-8 h-8 text-xs',
    md: 'w-10 h-10 text-xs',
    lg: 'w-14 h-14 text-sm',
    xl: 'w-16 h-16 text-base',
    '2xl': 'w-20 h-20 text-lg',
  };

  const shapeClass = shape === 'circle' ? 'rounded-full' : 'rounded';
  const sizeClass = sizeMap[size] || size;

  const getInitials = (n) => {
    if (!n) return '';
    const parts = n.trim().split(/\s+/);
    if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
    return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
  };

  const initials = getInitials(resolvedName);

  return (
    <div
      className={`relative flex shrink-0 select-none items-center justify-center overflow-hidden border border-border bg-background-tertiary ${shapeClass} ${sizeClass} ${className}`}
    >
      {activeUrl ? (
        <img
          src={activeUrl}
          alt={resolvedName || ''}
          className={`h-full w-full object-cover object-top ${imgClassName}`}
          onError={() => setAttemptState({ src: resolvedPhoto, index: attemptIndex + 1 })}
          loading="lazy"
        />
      ) : (
        <div className="flex h-full w-full flex-col items-center justify-center bg-background-tertiary font-medium tabular-nums text-text-secondary">
          {fallback === 'shirt' && resolvedShirt ? (
            <span className="leading-none">#{resolvedShirt}</span>
          ) : initials ? (
            <span className="font-sans font-semibold leading-none text-text-primary">{initials}</span>
          ) : resolvedShirt ? (
            <span className="leading-none">#{resolvedShirt}</span>
          ) : (
            <User className="h-1/2 w-1/2 text-text-muted" />
          )}
        </div>
      )}
    </div>
  );
}
