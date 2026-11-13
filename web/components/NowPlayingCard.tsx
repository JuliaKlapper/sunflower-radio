'use client';

import type { CSSProperties } from 'react';
import { stationColor } from '@/lib/colors';
import { listenAgainLink } from '@/lib/library';
import type { Display } from '@/lib/nowPlaying';

interface NowPlayingCardProps {
  display: Display;
  stationName: string;
  stationIndex: number;
  stationCount: number;
}

function PetalTile({ size, color, tint }: { size: number; color: string; tint: string }) {
  return (
    <div
      className="np-tile"
      style={{ width: size, height: size, background: tint } as CSSProperties}
      aria-hidden="true"
    >
      <svg width={size / 2} height={size / 2} viewBox="-6 -20 12 20">
        <path d="M0,0 Q6,-9 0,-20 Q-6,-9 0,0Z" fill={color} />
      </svg>
    </div>
  );
}

/**
 * The adaptive now-playing card: a confirmed lookup shows the music layout
 * (cover, title, artist, album, bio); anything else shows the text neutrally
 * with a listen-again link. Online extras only appear when they've arrived.
 */
export function NowPlayingCard({
  display,
  stationName,
  stationIndex,
  stationCount,
}: NowPlayingCardProps) {
  if (display === null) return null;

  const color = stationColor(stationIndex, stationCount);
  const tint = stationColor(stationIndex, stationCount, 0.18);

  if (display.kind === 'music') {
    const { track } = display;
    const albumLine = [track.album, track.year].filter(Boolean).join(' · ');
    return (
      <div className="card now-playing" data-testid="now-playing">
        <div className="np-row">
          {track.coverUrl ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              className="np-cover"
              src={track.coverUrl}
              alt=""
              width={76}
              height={76}
              referrerPolicy="no-referrer"
            />
          ) : (
            <PetalTile size={76} color={color} tint={tint} />
          )}
          <div className="np-text">
            <div className="np-title">{track.title}</div>
            <div className="np-artist">{track.artist}</div>
            {albumLine ? <div className="np-album">{albumLine}</div> : null}
          </div>
        </div>
        {track.bio ? (
          <div className="np-bio">
            <p className="np-bio-text">{track.bio.text}</p>
            {track.bio.url.startsWith('https://') ? (
              <a className="np-bio-link" href={track.bio.url} target="_blank" rel="noreferrer">
                Wikipedia · more ›
              </a>
            ) : null}
          </div>
        ) : null}
      </div>
    );
  }

  const link = listenAgainLink(stationName, display.primary);
  return (
    <div className="card now-playing" data-testid="now-playing">
      {link.mapped ? <div className="np-label">ON AIR</div> : null}
      <div className="np-row">
        <PetalTile size={48} color={color} tint={tint} />
        <div className="np-text">
          <div className="np-primary">{display.primary}</div>
          {display.secondary ? <div className="np-secondary">{display.secondary}</div> : null}
        </div>
      </div>
      <a
        className="np-listen"
        href={link.href}
        target="_blank"
        rel="noreferrer"
        style={
          {
            background: stationColor(stationIndex, stationCount, 0.15),
            borderColor: stationColor(stationIndex, stationCount, 0.4),
          } as CSSProperties
        }
      >
        {link.label} <span aria-hidden="true">↗</span>
      </a>
    </div>
  );
}
