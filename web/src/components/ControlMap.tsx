// 관제 화면: 강남구 전체에서 지금 돌아가는 상황만 본다.
// 차 12대(상태별 모양)와 기다리는 손님. 차를 누르면 그 차가 맡은 손님의 승차·하차와 남은 경로가 보인다
// (오른쪽 이용자에게 배차된 차도 같은 방식). 조작은 왼쪽 조작판에서.
import { memo, useEffect, useMemo, useState } from "react";
import L from "leaflet";
import { CircleMarker, MapContainer, Marker, Polygon, Polyline, TileLayer, useMap, useMapEvents } from "react-leaflet";
import { areaOf, rings, type Zone } from "../geo";
import type { LatLon } from "../api";
import { elbow, type Progress } from "../ride";
import { pickupPoint, routePath, type State } from "../state";
import type { CarState, Fleet } from "../useFleet";
import { fleetIcon, ll, ROUTE, tag, TILE_LAYER, ZoneOverlay } from "./MapView";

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

// 빈 곳을 누르면 선택을 푼다
function ClearOnClick({ onClear }: { onClear: () => void }) {
  useMapEvents({ click: onClear });
  return null;
}

const STATE_LABEL: Record<CarState, string> = {
  idle: "빈 차, 대기 중", reposition: "빈 차, 자리 옮기는 중", pickup: "손님 태우러 가는 중", busy: "손님 태우고 운행 중", mine: "이용자 배차",
};


export function ControlMap({ state, zone, fleet, progress, vworldKey }: Props) {
  const zoneRings = useMemo(() => (zone ? rings(zone.geometry.coordinates) : null), [zone]);
  const { step, origin, dest } = state;
  const live = step === "dispatch" || step === "boarding" || step === "riding" || step === "arrived";
  const ride = origin && dest ? routePath(state.ride, pickupPoint(origin), dest.pin, elbow) : null;
  const [sel, setSel] = useState<string | null>(null);
  const car = fleet.cars.find((c) => c.id === sel) ?? null;
  // 고른 차의 운행 정보: 이용자에게 배차된 차는 이용자 화면의 승차·하차, 다른 차는 맡은 손님의 것
  const isMine = !!car && car.id === state.carId && live;
  const trip: { pickup: LatLon; dropoff: LatLon } | null =
    isMine && origin && dest ? { pickup: pickupPoint(origin), dropoff: dest.pin } : car?.trip ?? null;
  const leg = isMine ? (step === "riding" || step === "arrived" ? ride : null) : car?.path ?? null;
  const dong = (p: LatLon) => (zone ? zone.areas.find((a) => a.emd_cd === areaOf(p, zone))?.name ?? "강남구" : "");
  // 관제는 객관적으로: 이용자에게 배차된 차도 다른 차와 같은 말로
  const label = car ? (isMine ? (step === "riding" ? STATE_LABEL.busy : step === "arrived" ? "손님 내리는 중" : step === "boarding" ? "손님 태우는 중" : STATE_LABEL.pickup)
                             : STATE_LABEL[car.state === "mine" ? "pickup" : car.state]) : "";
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
          <ClearOnClick onClear={() => setSel(null)} />
          {leg && <Polyline positions={leg.map(ll)} pathOptions={{ color: ROUTE, weight: 4, opacity: .85 }} />}
          {fleet.passengers.map((p) => (
            <CircleMarker key={p.id} center={ll(p.pos)} radius={6} interactive={false}
                          pathOptions={{ color: "#fff", weight: 2, fillColor: "#FF8A3D", fillOpacity: 1 }} />
          ))}
          {/* 관제는 12대를 항상 같은 모양으로 그린다. 이용자에게 배차된 차도 다른 손님 차와 구분하지 않는다
              (위치만 이용자 화면의 주행에서 받아 오고, 상태는 태우러 감 / 운행 중으로 똑같이 보인다). */}
          {fleet.cars.map((c) => {
            const mine = live && c.id === state.carId && progress.at;
            const shown = mine ? { ...c, pos: progress.at!, heading: progress.heading ?? c.heading,
                                   state: (step === "riding" || step === "arrived" ? "busy" : "pickup") as CarState }
                        : c.state === "mine" ? { ...c, state: "pickup" as CarState } : c;
            return <Marker key={c.id} position={ll(shown.pos)} icon={fleetIcon(shown, c.id === sel)} zIndexOffset={c.id === sel ? 900 : 0}
                           eventHandlers={{ click: () => setSel(c.id) }} />;
          })}
          {trip && <Marker position={ll(trip.pickup)} icon={tag("pickup", "승차")} interactive={false} />}
          {trip && <Marker position={ll(trip.dropoff)} icon={tag("dropoff", "하차")} interactive={false} />}
        </MapContainer>
        {car ? (
          <div className="control-card" role="status">
            <strong>{car.name}</strong>
            <span>{label}</span>
            {trip ? <span className="muted">승차 {dong(trip.pickup)} → 하차 {dong(trip.dropoff)}</span>
                  : <span className="muted">맡은 손님 없음 · 지금 {dong(car.pos)}</span>}
            <button className="ghost small" onClick={() => setSel(null)}>닫기</button>
          </div>
        ) : (
          <div className="control-card hint muted small">차를 누르면 그 차의 승차·하차 지점과 남은 경로가 보여요</div>
        )}
      </div>
    </section>
  );
}
