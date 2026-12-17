import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { useEffect, useRef, useState } from 'react';
import { t } from '@/i18n';
import { COUNTRY, type Place } from './place';

// Another server of map pictures needs a change in deploy/nginx.conf as well.
const TILES = 'https://tile.openstreetmap.org/{z}/{x}/{y}.png';
const SOURCE =
  '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a>';
const STREET = 16;
const DISTRICT = 12;
const REGION = 6;

export type Branch = Place & { id: string; name: string };
export type Dot = Place & {
  id: string;
  title: string;
  note?: string;
  /** Deserves attention. */
  isMarked?: boolean;
};
export type Area = Place & { students: number; title: string };

const at = ({ latitude, longitude }: Place): L.LatLngTuple => [latitude, longitude];

/** Names are typed by people: they go into the page as text, never as HTML. */
function element(tag: string, text: string, className = ''): HTMLElement {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

/**
 * An empty map: it asks for pictures only after somebody has told it what to show.
 * They come from outside, so they may be missing.
 */
function useMap() {
  const box = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<L.Map | null>(null);
  const [note, setNote] = useState<'map.loading' | 'map.blank' | null>('map.loading');

  useEffect(() => {
    if (!box.current) return;
    const created = L.map(box.current, { zoomControl: false, preferCanvas: true });
    created.attributionControl.setPrefix(false);
    L.control
      .zoom({ zoomInTitle: t('map.zoomIn'), zoomOutTitle: t('map.zoomOut') })
      .addTo(created);
    L.tileLayer(TILES, { maxZoom: 19, attribution: SOURCE })
      .on('loading', () => setNote('map.loading'))
      .on('tileerror', () => setNote('map.blank'))
      .on('tileload', () => setNote(null))
      .addTo(created);
    // In a dialog the map gets its size a moment later.
    const watcher = new ResizeObserver(() => created.invalidateSize());
    watcher.observe(box.current);
    setMap(created);
    return () => {
      watcher.disconnect();
      created.remove();
    };
  }, []);

  return { box, map, note: note && <p className="map__note">{t(note)}</p> };
}

function addBranch(layer: L.LayerGroup, branch: Branch): void {
  const icon = L.divIcon({
    className: 'map-branch',
    html: element('span', branch.name),
    iconSize: undefined,
  });
  L.marker(at(branch), { icon, keyboard: false, interactive: false, zIndexOffset: 1000 }).addTo(
    layer,
  );
}

export function StudentsMap({
  label,
  branches,
  dots,
  areas,
  onOpen,
}: {
  label: string;
  branches: Branch[];
  dots: Dot[];
  areas: Area[];
  onOpen: (id: string) => void;
}) {
  const { box, map, note } = useMap();
  const open = useRef(onOpen);
  open.current = onOpen;

  useEffect(() => {
    if (!map) return;
    const layer = L.layerGroup().addTo(map);
    for (const area of areas)
      L.circleMarker(at(area), {
        radius: 10 + Math.min(22, Math.sqrt(area.students) * 3),
        weight: 2,
        color: '#fff',
        fillColor: '#3264de',
        fillOpacity: 0.75,
      })
        .bindTooltip(element('span', area.title))
        .addTo(layer);
    // Those that deserve attention lie above the others.
    for (const dot of dots.toSorted((a, b) => Number(a.isMarked) - Number(b.isMarked))) {
      const more = element('div', '', 'map-card');
      const link = element('button', dot.title, 'map-card__name');
      link.addEventListener('click', () => open.current(dot.id));
      more.append(link, element('span', dot.note ?? ''));
      L.circleMarker(at(dot), {
        radius: 7,
        weight: 2,
        color: '#fff',
        fillColor: dot.isMarked ? '#c9780a' : '#3264de',
        fillOpacity: 1,
      })
        .bindPopup(more, { closeButton: false })
        .addTo(layer);
    }
    for (const branch of branches) addBranch(layer, branch);

    const all = [...dots, ...areas, ...branches].map(at);
    if (all.length) map.fitBounds(L.latLngBounds(all), { padding: [36, 36], maxZoom: 14 });
    else map.setView(at(COUNTRY), REGION);
    return () => {
      layer.remove();
    };
  }, [map, branches, dots, areas]);

  return (
    <div className="map-box">
      <div ref={box} className="map map--large" role="region" aria-label={label} />
      {note}
    </div>
  );
}

/** One point: shown, or chosen by pressing the map and by moving the pin. */
export function PlaceMap({
  place,
  around,
  branch,
  onChange,
}: {
  place: Place | null;
  /** What to show while there is no point yet. */
  around?: Place | null;
  branch?: Branch;
  onChange?: (place: Place) => void;
}) {
  const { box, map, note } = useMap();
  const change = useRef(onChange);
  change.current = onChange;
  const start = useRef({ place, around });
  const canChange = Boolean(onChange);

  useEffect(() => {
    if (!map) return;
    const { place: first, around: near } = start.current;
    if (first) map.setView(at(first), STREET);
    else if (near) map.setView(at(near), DISTRICT);
    else map.setView(at(COUNTRY), REGION);
    map.on('click', ({ latlng }) => {
      const { lat, lng } = latlng.wrap();
      change.current?.({ latitude: lat, longitude: lng });
    });
  }, [map]);

  useEffect(() => {
    if (!map || !branch) return;
    const layer = L.layerGroup().addTo(map);
    addBranch(layer, branch);
    return () => {
      layer.remove();
    };
  }, [map, branch]);

  useEffect(() => {
    if (!map || !place) return;
    const pin = L.marker(at(place), {
      draggable: canChange,
      icon: L.divIcon({
        className: 'map-pin',
        html: '<i></i>',
        iconSize: [30, 30],
        iconAnchor: [15, 30],
      }),
      alt: t('place.chosen'),
    }).addTo(map);
    pin.on('dragend', () => {
      const { lat, lng } = pin.getLatLng().wrap();
      change.current?.({ latitude: lat, longitude: lng });
    });
    // A point pressed on the map is already in view.
    if (map.getZoom() < DISTRICT || !map.getBounds().contains(at(place)))
      map.setView(at(place), STREET);
    return () => {
      pin.remove();
    };
  }, [map, place, canChange]);

  return (
    <div className="map-box">
      <div
        ref={box}
        className="map"
        data-choose={canChange || undefined}
        role="region"
        aria-label={t('map.title')}
      />
      {note}
    </div>
  );
}
