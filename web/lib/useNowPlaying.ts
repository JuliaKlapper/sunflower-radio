'use client';

import { useCallback, useEffect, useRef, useState } from 'react';
import { lookupTrack, type TrackInfo } from '@/lib/lookup';
import { chooseDisplay, splitText, type Display, type Held } from '@/lib/nowPlaying';

const RECHECK_MS = 30_000;

/**
 * The now-playing display for the live station text: neutral at once, music
 * once a lookup confirms the current text. A lookup result is applied only if
 * its text is still on air, so an old answer never shows under a new text.
 */
export function useNowPlaying(stationText: string | null, stationId: number | null): Display {
  const [display, setDisplay] = useState<Display>(null);
  const textRef = useRef<string | null>(null);
  const stationRef = useRef<number | null>(null);
  const confirmedRef = useRef<TrackInfo | null>(null);
  const heldRef = useRef<Held | null>(null);

  const recompute = useCallback(() => {
    const next = chooseDisplay(textRef.current, confirmedRef.current, heldRef.current, Date.now());
    heldRef.current = next.held;
    setDisplay(next.display);
  }, []);

  // One effect for both inputs so a tune that also changes the text never
  // carries the old station's held track over.
  useEffect(() => {
    if (stationId !== stationRef.current) {
      stationRef.current = stationId;
      heldRef.current = null;
    }
    if (stationText !== textRef.current) {
      textRef.current = stationText;
      confirmedRef.current = null;
    }
    recompute();
  }, [stationText, stationId, recompute]);

  useEffect(() => {
    if (stationText === null) return;
    const { primary, secondary } = splitText(stationText);
    if (secondary === null) return;
    let cancelled = false;
    Promise.resolve(lookupTrack(primary, secondary))
      .then((track) => {
        if (cancelled || textRef.current !== stationText) return;
        confirmedRef.current = track;
        recompute();
      })
      .catch(() => {
        // lookup never throws by contract; stay neutral if it does
      });
    return () => {
      cancelled = true;
    };
  }, [stationText, recompute]);

  // Re-evaluate periodically so a held music result can expire.
  useEffect(() => {
    const id = setInterval(recompute, RECHECK_MS);
    return () => clearInterval(id);
  }, [recompute]);

  return display;
}
