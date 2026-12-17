import React, { useEffect } from 'react';
import { MapContainer, TileLayer, Marker, Popup, useMap } from 'react-leaflet';
import MarkerClusterGroup from 'react-leaflet-cluster';
import L from 'leaflet';
import 'leaflet/dist/leaflet.css';
import { Client } from '../types';
import { formatLocation } from '../utils/formatters';

// Fix for default marker icons in Leaflet. The images are served from this app
// (frontend/public/leaflet) instead of a CDN, so they need no SRI and no
// third-party origin at runtime.
delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: '/leaflet/marker-icon-2x.png',
  iconUrl: '/leaflet/marker-icon.png',
  shadowUrl: '/leaflet/marker-shadow.png',
});

interface MapViewerProps {
  clients: Client[];
}

function MapCenter({ clients }: { clients: Client[] }) {
  const map = useMap();

  useEffect(() => {
    if (clients.length === 0) return;

    const validClients = clients.filter(
      (c): c is Client & { location: { lat: number; lon: number } } =>
        c.location != null && c.location.lat != null && c.location.lon != null
    );
    if (validClients.length === 0) return;

    const bounds = L.latLngBounds(
      validClients.map((c) => [c.location.lat, c.location.lon])
    );
    map.fitBounds(bounds, { padding: [50, 50] });
  }, [clients, map]);

  return null;
}

export function MapViewer({ clients }: MapViewerProps) {
  const validClients = clients.filter(
    (c): c is Client & { location: { lat: number; lon: number } } =>
      c.location != null && c.location.lat != null && c.location.lon != null
  );

  if (validClients.length === 0) {
    return (
      <div style={{ height: '500px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        <div style={{ textAlign: 'center', maxWidth: '450px' }}>
          <p style={{ fontWeight: 500, marginBottom: '8px' }}>No clients with geolocation data available</p>
          <p style={{ fontSize: '0.85rem', color: '#888' }}>
            Geolocation is resolved locally against a MaxMind database (.mmdb); no client IP
            leaves the network. If the map stays empty, the database is missing: check the
            backend warning at startup and GEOIP_DB_PATH. Private IPs (10.x, 172.16-31.x,
            192.168.x) cannot be geolocated.
          </p>
        </div>
      </div>
    );
  }

  return (
    <MapErrorBoundary>
    <MapContainer
      center={[0, 0]}
      zoom={2}
      style={{ height: '500px', width: '100%' }}
    >
      <TileLayer
        attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
        url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
      />
      <MapCenter clients={clients} />
      <MarkerClusterGroup
        chunkedLoading
        spiderfyOnMaxZoom
        maxClusterRadius={60}
      >
      {validClients.map((client) => (
        <Marker
          key={client.common_name}
          position={[client.location.lat, client.location.lon]}
        >
          <Popup>
            <div>
              <strong>{client.common_name}</strong>
              <br />
              <em>{client.real_address}</em>
              <br />
              {formatLocation(client.location)}
              <br />
              {client.location?.isp && <span>ISP: {client.location.isp}</span>}
            </div>
          </Popup>
        </Marker>
      ))}
      </MarkerClusterGroup>
    </MapContainer>
    </MapErrorBoundary>
  );
}

class MapErrorBoundary extends React.Component<{ children: React.ReactNode; fallback?: React.ReactNode }, { hasError: boolean }> {
  constructor(props: { children: React.ReactNode; fallback?: React.ReactNode }) {
    super(props);
    this.state = { hasError: false };
  }
  static getDerivedStateFromError(): { hasError: boolean } {
    return { hasError: true };
  }
  render() {
    if (this.state.hasError) {
      return this.props.fallback || <div style={{ height: '500px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}><p>Map failed to load. Please refresh the page.</p></div>;
    }
    return this.props.children;
  }
}
