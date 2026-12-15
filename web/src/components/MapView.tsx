// 지도: 브이월드 배경지도(어두운 판), 가운데 고정 핀, 정확도 원, 승차·하차 표시, 핀→출입구 점선,
// 경로 선(카카오 길찾기, 없으면 'ㄱ'자 흉내), 그 선을 따라 움직이는 차
import { memo, useEffect, useMemo, useRef } from "react";
import L from "leaflet";
import { Circle, CircleMarker, MapContainer, Marker, Polygon, Polyline, TileLayer, useMap, useMapEvents } from "react-leaflet";
import type { LatLon } from "../api";
import { along, elbow, pathLength, SIM_MPS, type Progress } from "../ride";
import { pickupPoint, routePath, type Action, type RideKind, type State } from "../state";
import { rings, type Zone } from "../geo";
import type { Fleet, FleetCar } from "../useFleet";

// 색: styles.css의 --route, --text, --lane과 같은 값
const ROUTE = "#3D8BFF", TEXT = "#F2F4F5", BLACK = "#000000", LANE = "#FFC21A";
const TILE_LAYER = "Base";       // 브이월드 WMTS 기본 배경지도(어두운 midnight은 지도가 안 보여서 뺌)

const ll = (p: LatLon): [number, number] => [p.lat, p.lon];
const tag = (cls: string, text: string) =>
  L.divIcon({ className: "", html: `<span class="tag ${cls}">${text}</span>`, iconSize: undefined, iconAnchor: [0, 30] });
const dot = (cls: string) => L.divIcon({ className: "", html: `<span class="dot ${cls}"></span>`, iconSize: [14, 14], iconAnchor: [7, 7] });

function Events({ dispatch, active }: { dispatch: (a: Action) => void; active: boolean }) {
  // 핀을 고르는 단계에서만 지도 이동을 상태로 올린다(주행 중 카메라가 따라갈 때는 매 프레임 다시 그리지 않으려고)
  const on = useRef(active);
  on.current = active;
  const map = useMapEvents({
    movestart: () => { if (on.current) dispatch({ type: "moveStart" }); },
    moveend: () => { if (on.current) { const c = map.getCenter(); dispatch({ type: "moveEnd", center: { lat: c.lat, lon: c.lng } }); } },
  });
  // 개발용: 콘솔에서 window.__panBy(가로px, 세로px)로 손으로 끈 것처럼 지도를 옮긴다(좌표 없이 시험하려고)
  useEffect(() => {
    const w = window as unknown as Record<string, unknown>;
    w.__panBy = (x: number, y: number) => map.panBy([x, y], { animate: false });
    // 지금 핀 자리를 '정확도 acc m인 현재 위치'로 다시 받은 것처럼
    w.__locateHere = (acc: number) => { const c = map.getCenter(); dispatch({ type: "fly", to: { lat: c.lat, lon: c.lng }, accuracy: acc }); };
  }, [map, dispatch]);
  return null;
}

function Fly({ state }: { state: State }) {
  const map = useMap();
  useEffect(() => {
    if (state.flyTo) map.flyTo(ll(state.flyTo.to), state.flyTo.zoom, { duration: 0.6 });
  }, [state.flyTo?.nonce]);   // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

// 단계마다 쓰는 경로
function paths(s: State) {
  const { origin, dest, carFrom } = s;
  if (!origin || !dest) return { approach: null, ride: null };
  const pick = pickupPoint(origin);
  return {
    approach: carFrom ? routePath(s.approach, carFrom, pick, elbow) : null,
    ride: routePath(s.ride, pick, dest.pin, elbow),
  };
}

function FitStep({ state }: { state: State }) {
  // 확인·호출 화면: 필요한 점·선이 다 보이게. 주행 중에는 차를 따라간다(Car가 맡음).
  const map = useMap();
  const { approach, ride } = paths(state);
  const { step, origin, dest } = state;
  useEffect(() => {
    if (!origin || !dest) return;
    const pts = step === "summary" ? ride : step === "dispatch" ? approach
      : step === "boarding" ? [pickupPoint(origin)] : step === "arrived" || step === "done" ? [dest.pin] : null;
    if (!pts || !pts.length) return;
    if (pts.length === 1) map.flyTo(ll(pts[0]), 18, { duration: 0.6 });
    else map.flyToBounds(L.latLngBounds(pts.map(ll)).pad(0.25), { duration: 0.6 });
  }, [step, state.rideFor, state.ride?.status]);   // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

// 위에서 본 차. 북쪽을 향하게 그리고 진행 방향만큼 돌린다.
const carSvg = (kind: RideKind) => `
<svg viewBox="0 0 26 44" width="26" height="44" aria-hidden="true">
  <rect x="2" y="2" width="22" height="40" rx="8" fill="${kind === "robo" ? TEXT : LANE}" stroke="${BLACK}" stroke-width="2"/>
  <path d="M6 12 Q13 7 20 12 L19 18 H7 Z" fill="${BLACK}" opacity=".85"/>
  <path d="M7 31 H19 L20 35 Q13 38 6 35 Z" fill="${BLACK}" opacity=".55"/>
  ${kind === "robo"
    ? `<circle cx="13" cy="24" r="4" fill="${BLACK}"/><circle cx="13" cy="24" r="1.6" fill="${ROUTE}"/>`
    : `<rect x="8" y="21" width="10" height="5" rx="1.5" fill="${BLACK}"/><rect x="9.5" y="22.2" width="7" height="2.6" rx="1" fill="${LANE}"/>`}
</svg>`;

// 차: 단계에 따라 경로를 따라 움직이거나 멈춰 있다. 매 프레임 React를 다시 그리지 않고 마커만 옮긴다.
type CarProps = { state: State; dispatch: (a: Action) => void; onProgress: (p: Progress) => void; speed: number };

function Car({ state, dispatch, onProgress, speed }: CarProps) {
  const map = useMap();
  const marker = useRef<L.Marker | null>(null);
  const mult = useRef(speed);      // 빨리감기를 바꿔도 처음부터 다시 달리지 않게 ref로 읽는다
  mult.current = speed;
  const { step, rideKind } = state;
  const { approach, ride } = paths(state);

  useEffect(() => {
    const m = L.marker([0, 0], { icon: L.divIcon({ className: "car", html: `<div class="car-body">${carSvg(rideKind)}</div>`,
                                                  iconSize: [26, 44], iconAnchor: [13, 22] }), interactive: false, zIndexOffset: 1000 });
    marker.current = m;
    return () => { m.remove(); marker.current = null; };
  }, [map, rideKind]);

  useEffect(() => {
    const m = marker.current;
    if (!m || !approach || !ride) { m?.remove(); return; }
    const plan =
      step === "dispatch" ? { path: approach, move: true, done: "carArrived" as const, follow: false }
      : step === "riding" ? { path: ride, move: true, done: "rideEnded" as const, follow: true }
      : step === "boarding" ? { path: approach, move: false, done: null, follow: false }
      : step === "arrived" || step === "done" ? { path: ride, move: false, done: null, follow: false }
      : null;
    if (!plan) { m.remove(); return; }
    m.addTo(map);
    if (plan.follow) map.setZoom(17, { animate: true });
    const put = (f: number) => {
      const { at, heading } = along(plan.path, f);
      m.setLatLng(ll(at));
      if (plan.follow) map.panTo(ll(at), { animate: false });   // 주행 중: 차를 화면 가운데에
      const el = m.getElement()?.querySelector<HTMLElement>(".car-body");
      if (el) el.style.transform = `rotate(${heading}deg)`;
    };
    if (!plan.move) { put(1); return; }
    const len = Math.max(1, pathLength(plan.path));
    let raf = 0, last = 0, f = 0, prev = performance.now();
    const report = () => onProgress({ f, secLeft: ((1 - f) * len) / (SIM_MPS * mult.current) });
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - prev) / 1000);   // 탭이 잠깐 멈췄다 돌아와도 순간이동하지 않게
      prev = now;
      f = Math.min(1, f + (dt * SIM_MPS * mult.current) / len);
      put(f);
      if (now - last > 100 || f === 1) { report(); last = now; }
      if (f < 1) raf = requestAnimationFrame(tick);
      else if (plan.done) dispatch({ type: plan.done });
    };
    put(0); report();
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [step, rideKind]);   // eslint-disable-line react-hooks/exhaustive-deps

  return null;
}

// 차 12대 중 다른 차: 작은 차 아이콘, 재배치 중이면 흐리게
// 상태·방향(10도 단위)이 같으면 아이콘을 다시 만들지 않는다(10fps로 다시 그려도 DOM을 갈아 끼우지 않게)
const iconCache = new Map<string, L.DivIcon>();
const fleetIcon = (c: FleetCar) => {
  const deg = Math.round(c.heading / 10) * 10, key = `${c.state}:${deg}`;
  let icon = iconCache.get(key);
  if (!icon) {
    icon = L.divIcon({ className: `car fleet ${c.state}`,
      html: `<div class="car-body" style="transform:rotate(${deg}deg)">${carSvg("robo")}</div>`, iconSize: [26, 44], iconAnchor: [13, 22] });
    iconCache.set(key, icon);
  }
  return icon;
};

// 서비스 지역 밖을 덮는 면: 아주 큰 사각형에 강남구 모양 구멍
const WORLD: [number, number][] = [[30, 120], [30, 135], [42, 135], [42, 120]];

type MapProps = { state: State; dispatch: (a: Action) => void; vworldKey: string | null; onProgress: (p: Progress) => void;
                  speed: number; zone: Zone | null; fleet: Fleet };

// 서비스 지역 밖은 어둡게, 경계는 점선. 경계가 바뀔 때만 다시 그린다.
const ZoneOverlay = memo(function ZoneOverlay({ rings: r }: { rings: [number, number][][] }) {
  return (
    <>
      <Polygon positions={[WORLD, ...r]} interactive={false} pathOptions={{ stroke: false, fillColor: "#000", fillOpacity: 0.38 }} />
      <Polygon positions={r} interactive={false} pathOptions={{ color: ROUTE, weight: 2, dashArray: "6 6", fill: false }} />
    </>
  );
});

export function MapView({ state, dispatch, vworldKey, onProgress, speed, zone, fleet }: MapProps) {
  const zoneRings = useMemo(() => (zone ? rings(zone.geometry.coordinates) : null), [zone]);
  const { step, origin, dest } = state;
  const choosing = step === "origin" || step === "dest";
  const riding = step === "dispatch" || step === "boarding" || step === "riding" || step === "arrived" || step === "done";
  const showOrigin = origin && step !== "origin";
  const showDest = dest && step !== "dest";
  const { approach, ride } = paths(state);
  return (
    <div className="map-wrap">
      <MapContainer center={ll(state.center)} zoom={15} minZoom={12} maxZoom={19} zoomControl={false}
                    attributionControl className="map">
        {vworldKey && (
          // 브이월드 WMTS 배경지도(확대 6~19). 약관상 브이월드 지도로 만든 것임을 표기한다.
          <TileLayer url={`https://api.vworld.kr/req/wmts/1.0.0/${vworldKey}/${TILE_LAYER}/{z}/{y}/{x}.png`}
                     minZoom={6} maxZoom={19}
                     attribution="배경지도 © 브이월드 | 주소 © 행정안전부 | 경로 © 카카오모빌리티" />
        )}
        {zoneRings && <ZoneOverlay rings={zoneRings} />}
        {fleet.passengers.map((p) => (
          <CircleMarker key={p.id} center={ll(p.pos)} radius={7} interactive={false}
                        pathOptions={{ color: "#fff", weight: 3, fillColor: "#FF8A3D", fillOpacity: 1 }} />
        ))}
        {fleet.cars.filter((c) => c.state !== "busy" && c.state !== "mine" && !(c.id === state.carId && riding)).map((c) => (
          <Marker key={c.id} position={ll(c.pos)} icon={fleetIcon(c)} interactive={false} />
        ))}
        <Events dispatch={dispatch} active={choosing} />
        <Fly state={state} />
        <FitStep state={state} />
        <Car state={state} dispatch={dispatch} onProgress={onProgress} speed={speed} />
        {state.located && state.accuracy > 0 && choosing && (
          <Circle center={ll(state.located)} radius={state.accuracy}
                  pathOptions={{ color: ROUTE, weight: 1, fillColor: ROUTE, fillOpacity: 0.12 }} />
        )}
        {showOrigin && origin.entrance && step === "pickup" && (
          <>
            <Polyline positions={[ll(origin.pin), ll(origin.entrance)]} pathOptions={{ color: TEXT, dashArray: "2 7", weight: 3, lineCap: "round" }} />
            <Marker position={ll(origin.pin)} icon={dot("pin-dot")} />
          </>
        )}
        {(step === "summary" || riding) && ride && (
          // 경로: 어두운 지도 위 파란 선, 바깥에 번지는 빛
          <>
            <Polyline positions={ride.map(ll)} pathOptions={{ color: ROUTE, weight: 12, opacity: .18 }} />
            <Polyline positions={ride.map(ll)} pathOptions={{ color: ROUTE, weight: 4.5 }} />
          </>
        )}
        {step === "dispatch" && approach && (
          <Polyline positions={approach.map(ll)} pathOptions={{ color: TEXT, weight: 3, dashArray: "1 8", lineCap: "round", opacity: .8 }} />
        )}
        {showOrigin && step !== "riding" && step !== "arrived" && step !== "done" && <Marker position={ll(pickupPoint(origin))} icon={tag("pickup", "승차")} />}
        {showDest && <Marker position={ll(dest.pin)} icon={tag("dropoff", "하차")} />}
      </MapContainer>
      {!vworldKey && <div className="no-tiles">배경지도 없음: .env에 VWORLD_API_KEY가 없습니다</div>}
      {choosing && (
        <div className={`pin ${step === "dest" ? "pin-dest" : "pin-origin"} ${state.moving ? "lifted" : ""}`} aria-hidden="true">
          <span className="pin-head">{step === "dest" ? "하차" : "승차"}</span>
          <span className="pin-stem" />
          <span className="pin-shadow" />
        </div>
      )}
    </div>
  );
}
