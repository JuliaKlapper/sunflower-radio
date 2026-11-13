import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ThemeToggle } from '@/components/ThemeToggle';
import { THEME_INIT_SCRIPT } from '@/lib/theme';

// Node's own (empty) `localStorage` global shadows jsdom's: install an in-memory one.
function memoryStorage(): Storage {
  const store: Record<string, string> = {};
  Object.defineProperties(store, {
    getItem: { value: (k: string) => (k in store ? store[k] : null) },
    setItem: { value: (k: string, v: string) => (store[k] = String(v)) },
    removeItem: { value: (k: string) => delete store[k] },
  });
  vi.stubGlobal('localStorage', store);
  return store as unknown as Storage;
}

const root = document.documentElement;

beforeEach(() => {
  delete root.dataset.theme;
});
afterEach(() => vi.unstubAllGlobals());

describe('ThemeToggle', () => {
  it('switches dark to light and back, and remembers the choice', () => {
    const storage = memoryStorage();
    render(<ThemeToggle />);
    fireEvent.click(screen.getByRole('button', { name: 'Switch to light theme' }));
    expect(root.dataset.theme).toBe('light');
    expect(storage.getItem('sunflower:theme')).toBe('light');

    fireEvent.click(screen.getByRole('button', { name: 'Switch to dark theme' }));
    expect(root.dataset.theme).toBe('dark');
    expect(storage.getItem('sunflower:theme')).toBe('dark');
  });

  it('starts from the theme already on the page', () => {
    root.dataset.theme = 'light';
    render(<ThemeToggle />);
    expect(screen.getByRole('button', { name: 'Switch to dark theme' })).toBeInTheDocument();
  });

  it('still switches when storage throws', () => {
    vi.stubGlobal('localStorage', {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('blocked');
      },
    });
    render(<ThemeToggle />);
    fireEvent.click(screen.getByRole('button', { name: 'Switch to light theme' }));
    expect(root.dataset.theme).toBe('light');
  });
});

describe('THEME_INIT_SCRIPT', () => {
  it('applies the saved theme before the app renders', () => {
    memoryStorage().setItem('sunflower:theme', 'light');
    new Function(THEME_INIT_SCRIPT)();
    expect(root.dataset.theme).toBe('light');
  });

  it('defaults to dark when nothing (or junk) is saved', () => {
    memoryStorage().setItem('sunflower:theme', 'pink');
    new Function(THEME_INIT_SCRIPT)();
    expect(root.dataset.theme).toBe('dark');
  });
});
