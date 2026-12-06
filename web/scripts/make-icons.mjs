// Draws the Sunflower Radio app icon from the dial's petal shape and hue ramp
// (components/PetalDial.tsx, lib/colors.ts) and renders every size the app uses.
// Run from web/: node scripts/make-icons.mjs
// sharp comes with Next.js as an optional dependency; if it is missing, run
// npm install --no-save sharp first.
import { writeFileSync } from 'node:fs';
import sharp from 'sharp';

const N = 16;
const hue = (i) => (330 + (i * 300) / N) % 360;
const leaf = (w, h) => `M0,0 Q${w},${-h * 0.45} 0,${-h} Q${-w},${-h * 0.45} 0,0Z`;

function svg({ rounded, scale }) {
  const petals = [];
  for (let i = N - 1; i >= 0; i--) {
    const sel = i === 0;
    const a = (i * 360) / N;
    const [w, h] = sel ? [30, 150] : [21, 118];
    const fill = `hsl(${hue(i)}, 90%, 60%)`;
    petals.push(
      `<path transform="rotate(${a}) translate(0,-92)" d="${leaf(w, h)}" fill="${fill}"${sel ? ' filter="url(#glow)"' : ''}/>`,
    );
  }
  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <radialGradient id="bloom" cx="50%" cy="50%" r="55%">
      <stop offset="0" stop-color="hsl(330, 80%, 45%)" stop-opacity="0.55"/>
      <stop offset="1" stop-color="#0d0c12" stop-opacity="0"/>
    </radialGradient>
    <filter id="glow" x="-100%" y="-100%" width="300%" height="300%">
      <feGaussianBlur stdDeviation="7" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
    </filter>
  </defs>
  <rect width="512" height="512" rx="${rounded ? 112 : 0}" fill="#0d0c12"/>
  <rect width="512" height="512" rx="${rounded ? 112 : 0}" fill="url(#bloom)"/>
  <g transform="translate(256,262) scale(${scale})">
    ${petals.join('\n    ')}
    <circle r="70" fill="#2a1a2c" stroke="rgba(255,255,255,0.14)" stroke-width="4"/>
    <circle r="26" fill="hsl(330, 90%, 60%)" filter="url(#glow)"/>
  </g>
</svg>
`;
}

const tab = svg({ rounded: true, scale: 1 }); // favicon: the browser shows it as is
const full = svg({ rounded: false, scale: 0.92 }); // iOS and Chrome round the corners themselves
const maskable = svg({ rounded: false, scale: 0.76 }); // Android crops to the inner 80 %

writeFileSync('app/icon.svg', tab);
const png = (source, size, file) =>
  sharp(Buffer.from(source), { density: 300 }).resize(size, size).png().toFile(file);
await Promise.all([
  png(full, 180, 'app/apple-icon.png'),
  png(full, 192, 'public/icon-192.png'),
  png(full, 512, 'public/icon-512.png'),
  png(maskable, 512, 'public/icon-maskable-512.png'),
]);
console.log('icons written to app/ and public/');
