export type Theme = 'dark' | 'light';

const STORAGE_KEY = 'sunflower:theme';

// Runs inline in <head> before first paint, so a saved light theme never
// flashes dark. Dark is the default; storage may be blocked (private mode).
export const THEME_INIT_SCRIPT = `try{var t=localStorage.getItem('${STORAGE_KEY}')}catch(e){}document.documentElement.dataset.theme=t==='light'?'light':'dark'`;

export function currentTheme(): Theme {
  return document.documentElement.dataset.theme === 'light' ? 'light' : 'dark';
}

export function applyTheme(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  try {
    localStorage.setItem(STORAGE_KEY, theme);
  } catch {
    // not remembered, but the switch still works for this visit
  }
}
