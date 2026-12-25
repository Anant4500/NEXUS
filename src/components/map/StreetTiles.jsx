import { useEffect, useState } from 'react';
import { TileLayer } from 'react-leaflet';
import { WifiOff } from 'lucide-react';
import { request } from '@/services/v1';

let source; // the same for every map, so it is asked for once

function streetMap() {
  source ??= request('get', '/map').catch((error) => {
    source = undefined;
    throw error;
  });
  return source;
}

/**
 * The street map behind the pins. The server says where it comes from: the
 * administrator can use a map server of their own, or switch the streets off.
 * Pins never depend on it, and a note says so when there are no streets.
 */
export function StreetTiles() {
  const [tiles, setTiles] = useState(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let alive = true;
    streetMap().then((s) => alive && setTiles(s), () => alive && setFailed(true));
    return () => {
      alive = false;
    };
  }, []);

  const note = failed ? 'The street map could not be loaded.' : tiles && !tiles.tile_url ? 'The street map is switched off.' : null;
  return (
    <>
      {tiles?.tile_url && (
        <TileLayer
          url={tiles.tile_url}
          attribution={tiles.attribution}
          maxZoom={19}
          // Map servers want to know which site asks. They get its address, never the page.
          referrerPolicy="origin"
          eventHandlers={{ tileerror: () => setFailed(true), tileload: () => setFailed(false) }}
        />
      )}
      {note && (
        <div className="absolute right-3 top-3 z-[1000] flex items-center gap-2 rounded-md border border-line bg-surface/95 px-3 py-2 text-[12px] text-navy-600 shadow-sm">
          <WifiOff className="h-3.5 w-3.5" aria-hidden />
          {note} The pins are exact.
        </div>
      )}
    </>
  );
}
