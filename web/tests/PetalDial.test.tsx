import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { PetalDial } from '@/components/PetalDial';
import type { Station } from '@/lib/types';

const STATIONS: Station[] = [
  { id: 0, name: 'Alpha' },
  { id: 1, name: 'Bravo' },
  { id: 2, name: 'Charlie' },
];

describe('PetalDial', () => {
  it('tapping a dot tunes that station immediately', () => {
    const onSelect = vi.fn();
    render(<PetalDial stations={STATIONS} selectedId={0} onSelect={onSelect} />);
    fireEvent.click(screen.getByTestId('dot-2'));
    expect(onSelect).toHaveBeenCalledWith(2);
  });

  it('shows the selected station in the centre as NN (counting from 01) and Name', () => {
    render(<PetalDial stations={STATIONS} selectedId={1} onSelect={vi.fn()} />);
    const center = screen.getByTestId('sunflower-center');
    expect(center).toHaveTextContent('02');
    expect(center).toHaveTextContent('Bravo');
  });

  it('marks the selected dot pressed', () => {
    render(<PetalDial stations={STATIONS} selectedId={1} onSelect={vi.fn()} />);
    expect(screen.getByTestId('dot-1')).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByTestId('dot-0')).toHaveAttribute('aria-pressed', 'false');
  });

  it('disables every dot while scanning', () => {
    render(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} disabled />);
    expect(screen.getByTestId('dot-1')).toBeDisabled();
  });

  it('renders an empty centre with no stations', () => {
    render(<PetalDial stations={[]} selectedId={null} onSelect={vi.fn()} />);
    expect(screen.getByTestId('sunflower-center')).toHaveTextContent('—');
  });

  it('hovering a petal shows "NN Name" in a tooltip', () => {
    render(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
    fireEvent.pointerEnter(screen.getByTestId('dot-2'));
    expect(screen.getByTestId('petal-tooltip')).toHaveTextContent('03 Charlie');
    fireEvent.pointerLeave(screen.getByTestId('dot-2'));
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
  });

  it('focusing a petal shows the tooltip', () => {
    render(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    fireEvent.focus(screen.getByTestId('dot-1'));
    expect(screen.getByTestId('petal-tooltip')).toHaveTextContent('02 Bravo');
    fireEvent.blur(screen.getByTestId('dot-1'));
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
  });

  it('rotates the ring so the selection is on top', () => {
    render(<PetalDial stations={STATIONS} selectedId={1} onSelect={vi.fn()} />);
    expect(screen.getByTestId('dial-ring').style.transform).toContain('rotate(-120deg)');
  });

  it('wraps the shortest way', () => {
    const { rerender } = render(
      <PetalDial stations={STATIONS} selectedId={2} onSelect={vi.fn()} />,
    );
    expect(screen.getByTestId('dial-ring').style.transform).toContain('rotate(-240deg)');
    rerender(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    expect(screen.getByTestId('dial-ring').style.transform).toContain('rotate(-360deg)');
  });

  it('long names get the long class', () => {
    const stations = [{ id: 0, name: 'Schwarzwaldradio' }];
    render(<PetalDial stations={stations} selectedId={0} onSelect={vi.fn()} />);
    expect(screen.getByText('Schwarzwaldradio')).toHaveClass('dial-name-long');
  });

  it('survives a list change and a missing selection', () => {
    const { rerender, container } = render(
      <PetalDial stations={STATIONS} selectedId={1} onSelect={vi.fn()} />,
    );
    const five = [0, 1, 2, 3, 4].map((id) => ({ id, name: `S${id}` }));
    rerender(<PetalDial stations={five} selectedId={99} onSelect={vi.fn()} />);
    expect(container.innerHTML).not.toContain('NaN');
    expect(screen.getByTestId('sunflower-center')).toHaveTextContent('—');
  });

  it('renders one station without NaN', () => {
    const { container } = render(
      <PetalDial stations={[{ id: 0, name: 'Solo' }]} selectedId={0} onSelect={vi.fn()} />,
    );
    expect(container.innerHTML).not.toContain('NaN');
    expect(screen.getByTestId('sunflower-center')).toHaveTextContent('Solo');
  });

  it('a station-count change after several laps does not spin multiple turns', () => {
    const ringAngle = () =>
      Number(/rotate\((-?[\d.]+)deg\)/.exec(screen.getByTestId('dial-ring').style.transform)![1]);
    const { rerender } = render(
      <PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />,
    );
    for (let i = 1; i <= 9; i++) {
      rerender(<PetalDial stations={STATIONS} selectedId={i % 3} onSelect={vi.fn()} />);
    }
    const before = ringAngle();
    expect(before).toBe(-1080);
    const five = [0, 1, 2, 3, 4].map((id) => ({ id, name: `S${id}` }));
    rerender(<PetalDial stations={five} selectedId={0} onSelect={vi.fn()} />);
    expect(Math.abs(ringAngle() - before)).toBeLessThanOrEqual(180);
    rerender(<PetalDial stations={STATIONS} selectedId={99} onSelect={vi.fn()} />);
    expect(Math.abs(ringAngle() - before)).toBeLessThanOrEqual(180);
  });

  it('hides the tooltip while disabled', () => {
    const { rerender } = render(
      <PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />,
    );
    fireEvent.pointerEnter(screen.getByTestId('dot-2'));
    expect(screen.getByTestId('petal-tooltip')).toBeInTheDocument();
    rerender(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} disabled />);
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
    rerender(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
  });

  it('clears the tooltip when the hovered station disappears', () => {
    const { rerender } = render(
      <PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />,
    );
    fireEvent.pointerEnter(screen.getByTestId('dot-2'));
    rerender(<PetalDial stations={STATIONS.slice(0, 2)} selectedId={0} onSelect={vi.fn()} />);
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
    rerender(<PetalDial stations={STATIONS} selectedId={0} onSelect={vi.fn()} />);
    expect(screen.queryByTestId('petal-tooltip')).toBeNull();
  });
});
