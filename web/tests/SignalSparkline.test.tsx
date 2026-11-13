import { renderHook } from '@testing-library/react';
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { SignalSparkline } from '@/components/SignalSparkline';
import { useSignalHistory } from '@/lib/useSignalHistory';
import type { Quality } from '@/lib/types';

describe('SignalSparkline', () => {
  it('shows the FIC and a polyline with one point per sample', () => {
    render(<SignalSparkline signal={{ fic: 86, rssi: 50, valid: true }} history={[80, 86]} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('Signal 86');
    const points = screen.getByTestId('sparkline').getAttribute('points')!.trim().split(/\s+/);
    expect(points).toHaveLength(2);
  });

  it('puts rssi in the title', () => {
    render(<SignalSparkline signal={{ fic: 86, rssi: 50, valid: true }} history={[80, 86]} />);
    expect(screen.getByTestId('signal-gauge')).toHaveAttribute(
      'title',
      expect.stringContaining('50'),
    );
  });

  it('draws a flat middle line when all samples are equal', () => {
    render(<SignalSparkline signal={{ fic: 90, rssi: 50, valid: true }} history={[90, 90]} />);
    const ys = screen
      .getByTestId('sparkline')
      .getAttribute('points')!
      .trim()
      .split(/\s+/)
      .map((p) => Number(p.split(',')[1]));
    expect(new Set(ys)).toEqual(new Set([11]));
  });

  it('hides the sparkline with fewer than 2 points', () => {
    render(<SignalSparkline signal={{ fic: 86, rssi: 50, valid: true }} history={[86]} />);
    expect(screen.queryByTestId('sparkline')).toBeNull();
  });

  it('shows "no signal" for null and for an invalid zero mux', () => {
    const { rerender } = render(<SignalSparkline signal={null} history={[]} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('no signal');
    rerender(<SignalSparkline signal={{ fic: 0, rssi: 1, valid: false }} history={[]} />);
    expect(screen.getByTestId('signal-gauge')).toHaveTextContent('no signal');
  });
});

describe('useSignalHistory', () => {
  const q = (fic: number): Quality => ({ fic, rssi: 0, valid: true });

  it('appends each new fic value', () => {
    const { result, rerender } = renderHook(({ s }) => useSignalHistory(s, 1), {
      initialProps: { s: q(10) as Quality | null },
    });
    rerender({ s: q(20) });
    rerender({ s: q(30) });
    expect(result.current).toEqual([10, 20, 30]);
  });

  it('skips repeats of the same fic within 3 s (e.g. volume-only snapshots)', () => {
    const now = vi.spyOn(Date, 'now').mockReturnValue(1_000_000);
    const { result, rerender } = renderHook(({ s }) => useSignalHistory(s, 1), {
      initialProps: { s: q(40) as Quality | null },
    });
    now.mockReturnValue(1_000_500);
    rerender({ s: q(40) });
    now.mockReturnValue(1_002_900);
    rerender({ s: q(40) });
    expect(result.current).toEqual([40]);
    now.mockReturnValue(1_003_000);
    rerender({ s: q(40) });
    expect(result.current).toEqual([40, 40]);
    now.mockReturnValue(1_003_100);
    rerender({ s: q(41) });
    expect(result.current).toEqual([40, 40, 41]);
    now.mockRestore();
  });

  it('caps at max (default 20)', () => {
    const { result, rerender } = renderHook(({ s }) => useSignalHistory(s, 1), {
      initialProps: { s: q(0) as Quality | null },
    });
    for (let i = 1; i < 25; i++) rerender({ s: q(i) });
    expect(result.current).toHaveLength(20);
    expect(result.current[19]).toBe(24);
  });

  it('resets on a station change', () => {
    const s = q(10);
    const { result, rerender } = renderHook(({ id }) => useSignalHistory(s, id), {
      initialProps: { id: 1 as number | null },
    });
    expect(result.current).toEqual([10]);
    rerender({ id: 2 });
    expect(result.current).toEqual([]);
  });
});
