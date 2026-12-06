import type { Metadata, Viewport } from 'next';
import type { ReactNode } from 'react';
import { THEME_INIT_SCRIPT } from '@/lib/theme';
import './globals.css';

export const metadata: Metadata = {
  title: 'Sunflower Radio',
  description: 'DAB+ radio controller for the Raspberry Pi',
  appleWebApp: { title: 'Sunflower' },
};

// The browser bar and the installed app's title bar take the default (dark)
// background; the theme is a per-browser toggle, not the OS setting.
export const viewport: Viewport = { themeColor: '#0d0c12' };

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    // The head script sets data-theme before React hydrates.
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
