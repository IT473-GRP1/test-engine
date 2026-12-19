import { MapContainer, Marker, Polyline, Popup, TileLayer } from 'react-leaflet';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';

// Colored numbered pin built from an HTML div icon (avoids Leaflet's default
// marker image paths, which break under bundlers).
function numberIcon(label, color) {
  return L.divIcon({
    className: 'map-pin-wrapper',
    html: `<div class="map-pin" style="background:${color}">${label}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
    popupAnchor: [0, -14],
  });
}

const DRIVER_COLORS = ['#2f7d4f', '#e8833a', '#3a62a3', '#9c4a8a', '#b3402f'];

// `routes`: [{ key, label, color?, stops: [{ orderNumber, customerName, address, lat, lng, position, status }] }]
export default function RouteMap({ warehouse, routes, height = 360 }) {
  const allPoints = [
    [warehouse.lat, warehouse.lng],
    ...routes.flatMap((r) => r.stops.map((s) => [s.lat, s.lng])),
  ];
  const bounds = L.latLngBounds(allPoints).pad(0.15);

  return (
    <MapContainer bounds={bounds} style={{ height }} className="route-map" scrollWheelZoom={false}>
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <Marker position={[warehouse.lat, warehouse.lng]} icon={numberIcon('🏭', '#333')}>
        <Popup>{warehouse.name}</Popup>
      </Marker>
      {routes.map((route, idx) => {
        const color = route.color ?? DRIVER_COLORS[idx % DRIVER_COLORS.length];
        const line = [[warehouse.lat, warehouse.lng], ...route.stops.map((s) => [s.lat, s.lng])];
        return (
          <span key={route.key}>
            {route.stops.length > 0 && (
              <Polyline positions={line} pathOptions={{ color, weight: 4, opacity: 0.7 }} />
            )}
            {route.stops.map((s) => (
              <Marker key={s.orderNumber} position={[s.lat, s.lng]} icon={numberIcon(s.position, color)}>
                <Popup>
                  <strong>
                    {route.label}: stop {s.position}
                  </strong>
                  <br />
                  {s.customerName}
                  <br />
                  {s.address}
                  <br />
                  <em>{s.status}</em>
                </Popup>
              </Marker>
            ))}
          </span>
        );
      })}
    </MapContainer>
  );
}

export { DRIVER_COLORS };
