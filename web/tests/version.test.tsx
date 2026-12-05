import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { UpdateNotice, VersionFooter } from '@/components/Version';
import { isStale, runningVersion } from '@/lib/version';

const RUNNING = { build: 'lq3x9k', version: '1.0.0 · a1b2c3d' };

afterEach(() => {
  vi.unstubAllEnvs();
});

describe('runningVersion', () => {
  it('reads the build baked in at build time', () => {
    vi.stubEnv('NEXT_PUBLIC_BUILD_ID', 'lq3x9k');
    vi.stubEnv('NEXT_PUBLIC_VERSION', '1.0.0 · a1b2c3d');
    expect(runningVersion()).toEqual(RUNNING);
  });

  it('is null outside a build (dev server, tests)', () => {
    vi.stubEnv('NEXT_PUBLIC_BUILD_ID', '');
    expect(runningVersion()).toBeNull();
  });
});

describe('isStale', () => {
  it('is true when the Pi serves a different build than the one running', () => {
    expect(isStale(RUNNING, { build: 'lq4abc', version: '1.0.1 · b2c3d4e' })).toBe(true);
  });

  it('is false for the same build', () => {
    expect(isStale(RUNNING, { ...RUNNING })).toBe(false);
  });

  it('is false while either side is unknown (stream still connecting, dev build)', () => {
    expect(isStale(RUNNING, null)).toBe(false);
    expect(isStale(null, RUNNING)).toBe(false);
  });
});

describe('VersionFooter', () => {
  it('shows the running version', () => {
    render(<VersionFooter running={RUNNING} stale={false} />);
    expect(screen.getByTestId('version')).toHaveTextContent('sunflower-radio v1.0.0 · a1b2c3d');
    expect(screen.getByTestId('version')).not.toHaveTextContent('old');
  });

  it('marks an old copy', () => {
    render(<VersionFooter running={RUNNING} stale />);
    expect(screen.getByTestId('version')).toHaveTextContent('(old UI)');
  });

  it('renders nothing without a build', () => {
    const { container } = render(<VersionFooter running={null} stale={false} />);
    expect(container).toBeEmptyDOMElement();
  });
});

describe('UpdateNotice', () => {
  it('offers a reload', () => {
    const onReload = vi.fn();
    render(<UpdateNotice onReload={onReload} />);
    expect(screen.getByTestId('update')).toHaveTextContent('A newer version is on the radio.');
    fireEvent.click(screen.getByRole('button', { name: 'Reload' }));
    expect(onReload).toHaveBeenCalledOnce();
  });
});
