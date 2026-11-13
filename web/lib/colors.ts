// Petal colour ramp shared by the dial, the list rows and the ambient glow:
// the hue sweeps 300 degrees from pink (330) around the wheel.
export function stationHue(index: number, count: number): number {
  if (count <= 0) return 0;
  return (330 + (index * 300) / count) % 360;
}

export function stationColor(index: number, count: number, alpha = 1): string {
  return `hsla(${stationHue(index, count)}, 90%, 60%, ${alpha})`;
}
