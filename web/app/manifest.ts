import type { MetadataRoute } from 'next';

// Static export needs the manifest rendered at build time.
export const dynamic = 'force-static';

// The web app manifest: the name, colours and icons Chrome and Android use when the
// radio is installed as an app. iOS takes app/apple-icon.png instead.
export default function manifest(): MetadataRoute.Manifest {
  return {
    name: 'Sunflower Radio',
    short_name: 'Sunflower',
    description: 'DAB+ radio controller for the Raspberry Pi',
    start_url: '/',
    display: 'standalone',
    background_color: '#0d0c12',
    theme_color: '#0d0c12',
    icons: [
      { src: '/icon-192.png', sizes: '192x192', type: 'image/png' },
      { src: '/icon-512.png', sizes: '512x512', type: 'image/png' },
      { src: '/icon-maskable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
    ],
  };
}
