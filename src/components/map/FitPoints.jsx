import { useEffect } from 'react';
import { useMap } from 'react-leaflet';
import L from 'leaflet';

/**
 * Shows all points. The map is created before the page has settled on its
 * size, so it is fitted again whenever that changes, until somebody moves the
 * map themselves; from then on it only learns its new size.
 */
export function FitPoints({ points, zoom = 13 }) {
  const map = useMap();
  useEffect(() => {
    if (!points.length) return undefined;
    const box = map.getContainer();
    let touched = false;
    const touch = () => {
      touched = true;
    };
    const fit = () => {
      map.invalidateSize({ animate: false });
      if (touched) return;
      if (points.length === 1) map.setView(points[0], zoom, { animate: false });
      else map.fitBounds(L.latLngBounds(points), { padding: [42, 42], animate: false });
    };
    const moves = ['pointerdown', 'wheel', 'keydown'];
    moves.forEach((name) => box.addEventListener(name, touch, { passive: true }));
    const sizes = new ResizeObserver(fit);
    sizes.observe(box);
    fit();
    return () => {
      sizes.disconnect();
      moves.forEach((name) => box.removeEventListener(name, touch));
    };
  }, [map, points, zoom]);
  return null;
}
