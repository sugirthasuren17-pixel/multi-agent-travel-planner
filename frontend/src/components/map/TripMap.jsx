import { useEffect, useMemo, useRef, useState } from "react";
import { CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, ZoomControl, useMap } from "react-leaflet";
import L from "leaflet";
import { dayColor, formatDuration, formatKm, midpoint } from "../../lib/mapUtils";

const TILE_PROVIDERS = [
  {
    url: "https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}",
    attribution: "Tiles &copy; Esri",
    subdomains: "",
  },
  {
    url: "https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",
    attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    subdomains: "abc",
  },
];

const stopIcon = (order, color, active) =>
  L.divIcon({
    className: "stop-marker",
    html: `<span class="${active ? "active" : ""}" style="--c:${color}">${Number(order)}</span>`,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
    popupAnchor: [0, -18],
  });

const pinIcon = (label, tone) =>
  L.divIcon({
    className: "pin-marker",
    html: `<span class="${tone}">${label}</span>`,
    iconSize: [0, 0],
    iconAnchor: [0, 0],
  });

const legIcon = (text) =>
  L.divIcon({ className: "leg-label", html: `<span>${text}</span>`, iconSize: [0, 0], iconAnchor: [0, 0] });

function Focus({ focus }) {
  const map = useMap();
  useEffect(() => {
    if (!focus || !focus.points || !focus.points.length) return;
    map.invalidateSize();
    const size = map.getSize();
    if (!size.x || !size.y) return;
    if (focus.points.length === 1) {
      map.flyTo(focus.points[0], focus.zoom ?? 15, { duration: 0.8 });
    } else {
      map.flyToBounds(L.latLngBounds(focus.points), { padding: [70, 70], maxZoom: 15, duration: 0.8 });
    }
  }, [focus, map]);
  return null;
}

function StopMarker({ stop, dayNumber, active, onSelect }) {
  const ref = useRef(null);
  const color = dayColor(dayNumber);
  const icon = useMemo(() => stopIcon(stop.order, color, active), [stop.order, color, active]);

  useEffect(() => {
    if (active && ref.current) ref.current.openPopup();
  }, [active]);

  return (
    <Marker
      ref={ref}
      position={[stop.latitude, stop.longitude]}
      icon={icon}
      zIndexOffset={active ? 1000 : 0}
      eventHandlers={{ click: () => onSelect(dayNumber, stop.order) }}
    >
      <Popup>
        <p className="popup-kicker" style={{ color }}>
          Day {dayNumber} · stop {stop.order} · {stop.time_slot}
        </p>
        <p className="popup-title">{stop.title}</p>
        <p className="popup-meta">
          {stop.duration_hours ? `${stop.duration_hours} h · ` : ""}
          {stop.cost_per_person > 0 ? `about ${Math.round(stop.cost_per_person)} per person (estimate)` : "free (estimate)"}
          {stop.indoor ? " · indoor" : " · outdoor"}
        </p>
        {stop.place_name && <p className="popup-verified">Real place on OpenStreetMap</p>}
      </Popup>
    </Marker>
  );
}

export default function TripMap({ data, selectedDay, activeStop, layers, focus, onSelectStop }) {
  const [providerIdx, setProviderIdx] = useState(0);
  const errorCountRef = useRef(0);

  const days = selectedDay == null ? data.days : data.days.filter((d) => d.day_number === selectedDay);
  const start = data.destination ? [data.destination.latitude, data.destination.longitude] : [20.5, 78.9];
  const provider = TILE_PROVIDERS[providerIdx] ?? TILE_PROVIDERS[0];

  const handleTileError = () => {
    errorCountRef.current += 1;
    if (errorCountRef.current >= 4 && providerIdx < TILE_PROVIDERS.length - 1) {
      errorCountRef.current = 0;
      setProviderIdx((i) => i + 1);
    }
  };

  return (
    <MapContainer center={start} zoom={12} zoomControl={false} className="h-full w-full">
      <TileLayer
        key={provider.url}
        url={provider.url}
        attribution={provider.attribution}
        maxZoom={19}
        eventHandlers={{ tileerror: handleTileError }}
      />
      <ZoomControl position="bottomright" />
      <Focus focus={focus} />

      {layers.route && data.trip_route && (
        <Polyline positions={data.trip_route.coordinates} pathOptions={{ color: "#ffb347", weight: 3, opacity: 0.85, className: "trip-route" }} />
      )}
      {data.origin && (
        <Marker position={[data.origin.latitude, data.origin.longitude]} icon={pinIcon(data.origin.name.split(",")[0], "origin")} />
      )}
      {data.destination && (
        <Marker position={[data.destination.latitude, data.destination.longitude]} icon={pinIcon(data.destination.name.split(",")[0], "destination")} />
      )}

      {layers.attractions &&
        data.attractions.map((p) => (
          <CircleMarker key={`a-${p.name}`} center={[p.latitude, p.longitude]} radius={5} pathOptions={{ color: "#e9dcc3", weight: 1, fillColor: "#b9a888", fillOpacity: 0.7 }}>
            <Tooltip direction="top">{p.name} (attraction)</Tooltip>
          </CircleMarker>
        ))}
      {layers.lodging &&
        data.lodging.map((p) => (
          <CircleMarker key={`l-${p.name}`} center={[p.latitude, p.longitude]} radius={6} pathOptions={{ color: "#7dd3fc", weight: 2, fillColor: "#0b1220", fillOpacity: 1 }}>
            <Tooltip direction="top">{p.name} (lodging, location only: no prices or availability)</Tooltip>
          </CircleMarker>
        ))}

      {days.map(
        (day) =>
          day.route && (
            <Polyline
              key={`route-${day.day_number}`}
              positions={day.route.coordinates}
              pathOptions={{
                color: dayColor(day.day_number),
                weight: selectedDay === day.day_number ? 5 : 3,
                opacity: selectedDay === day.day_number ? 0.95 : 0.6,
                dashArray: day.route.data_quality === "estimate" ? "6 8" : undefined,
                className: "day-route",
              }}
            />
          ),
      )}

      {layers.legs &&
        selectedDay != null &&
        days.map((day) =>
          day.route
            ? day.route.legs.map((leg, i) => {
                const a = day.stops[i];
                const b = day.stops[i + 1];
                if (!a || !b) return null;
                return (
                  <Marker
                    key={`leg-${day.day_number}-${i}`}
                    position={midpoint([a.latitude, a.longitude], [b.latitude, b.longitude])}
                    icon={legIcon(`${formatKm(leg.distance_km)} · ${formatDuration(leg.duration_min)}`)}
                    interactive={false}
                  />
                );
              })
            : null,
        )}

      {days.map((day) =>
        day.stops.map((stop) => (
          <StopMarker
            key={`stop-${day.day_number}-${stop.order}`}
            stop={stop}
            dayNumber={day.day_number}
            active={!!activeStop && activeStop.day === day.day_number && activeStop.order === stop.order}
            onSelect={onSelectStop}
          />
        )),
      )}
    </MapContainer>
  );
}