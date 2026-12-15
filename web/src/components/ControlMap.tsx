// 관제 화면: 강남구 전체에서 지금 돌아가는 상황만 본다.
// 차 12대(상태별 모양), 다른 손님, 이용자(오른쪽 화면)의 승차·하차와 배차된 차. 조작은 왼쪽 조작판에서.
import { memo, useEffect, useMemo } from "react";
import L from "leaflet";
import { CircleMarker, MapContainer, Marker, Polygon, Polyline, TileLayer, useMap } from "react-leaflet";
import { rings, type Zone } from "../geo";
import { elbow, type Progress } from "../ride";
import { pickupPoint, routePath, type State } from "../state";
import type { Fleet } from "../useFleet";
import { carSvg, fleetIcon, ll, ROUTE, tag, TILE_LAYER, ZoneOverlay } from "./MapView";

type Props = { state: State; zone: Zone | null; fleet: Fleet; progress: Progress; vworldKey: string | null };

// 처음 한 번 강남구 전체가 보이게
function FitZone({ zone }: { zone: Zone }) {
  const map = useMap();
  useEffect(() => {
    const b = L.latLngBounds(rings(zone.geometry.coordinates).flat());
    map.fitBounds(b, { padding: [16, 16] });
  }, [map, zone]);
  return null;
}

// 동 경계(얇은 선): 구역별 목표 대수를 나눈 단위
const AreaLines = memo(function AreaLines({ zone }: { zone: Zone }) {
  return <>{zone.areas.map((a) => (
    <Polygon key={a.emd_cd} positions={rings(a.geometry.coordinates)} interactive={false}
             pathOptions={{ color: "#5A6470", weight: 1, opacity: .7, fill: false }} />
  ))}</>;
});

const myIcon = (heading: number) => L.divIcon({ className: "car fleet mine-ctl",
  html: `<div class="car-body" style="transform:rotate(${Math.round(heading / 10) * 10}deg)">${carSvg("robo")}</div>`, iconSize: [26, 44], iconAnchor: [13, 22] });

export function ControlMap({ state, zone, fleet, progress, vworldKey }: Props) {
  const zoneRings = useMemo(() => (zone ? rings(zone.geometry.coordinates) : null), [zone]);
  const { step, origin, dest } = state;
  const live = step === "dispatch" || step === "boarding" || step === "riding" || step === "arrived";
  const ride = origin && dest ? routePath(state.ride, pickupPoint(origin), dest.pin, elbow) : null;
  return (
    <section className="control" aria-label="관제 화면">
      <header className="control-head"><h2>관제</h2><span className="muted small">{zone ? `${zone.name} · 차 ${zone.cars}대` : "불러오는 중…"}</span></header>
      <div className="control-map">
        <MapContainer center={[37.4959, 127.0664]} zoom={13} minZoom={11} maxZoom={18} zoomControl={false} attributionControl className="map">
          {vworldKey && <TileLayer url={`https://api.vworld.kr/req/wmts/1.0.0/${vworldKey}/${TILE_LAYER}/{z}/{y}/{x}.png`}
                                   minZoom={6} maxZoom={19} attribution="배경지도 © 브이월드 | 경로 © 카카오모빌리티" />}
          {zone && <FitZone zone={zone} />}
          {zone && <AreaLines zone={zone} />}
          {zoneRings && <ZoneOverlay rings={zoneRings} />}
          {live && ride && <Polyline positions={ride.map(ll)} pathOptions={{ color: ROUTE, weight: 3, opacity: .5 }} />}
          {fleet.passengers.map((p) => (
            <CircleMarker key={p.id} center={ll(p.pos)} radius={6} interactive={false}
                          pathOptions={{ color: "#fff", weight: 2, fillColor: "#FF8A3D", fillOpacity: 1 }} />
          ))}
          {fleet.cars.filter((c) => c.state !== "busy" && c.state !== "mine").map((c) => (
            <Marker key={c.id} position={ll(c.pos)} icon={fleetIcon(c)} interactive={false} />
          ))}
          {origin && (step === "summary" || live) && <Marker position={ll(pickupPoint(origin))} icon={tag("pickup", "이용자 승차")} />}
          {dest && (step === "summary" || live) && <Marker position={ll(dest.pin)} icon={tag("dropoff", "하차")} />}
          {live && progress.at && <Marker position={ll(progress.at)} icon={myIcon(progress.heading ?? 0)} interactive={false} zIndexOffset={1000} />}
        </MapContainer>
      </div>
    </section>
  );
}
