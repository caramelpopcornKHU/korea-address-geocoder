// 지도: 브이월드 배경지도, 가운데 고정 핀, 정확도 원, 승차 지점·하차 표시, 핀→출입구 점선
import { useEffect } from "react";
import L from "leaflet";
import { Circle, MapContainer, Marker, Polyline, TileLayer, useMap, useMapEvents } from "react-leaflet";
import type { LatLon } from "../api";
import { pickupPoint, type Action, type State } from "../state";

const ll = (p: LatLon): [number, number] => [p.lat, p.lon];
const tag = (cls: string, text: string) =>
  L.divIcon({ className: "", html: `<span class="tag ${cls}">${text}</span>`, iconSize: undefined, iconAnchor: [0, 28] });
const dot = (cls: string) => L.divIcon({ className: "", html: `<span class="dot ${cls}"></span>`, iconSize: [14, 14], iconAnchor: [7, 7] });

function Events({ dispatch }: { dispatch: (a: Action) => void }) {
  const map = useMapEvents({
    movestart: () => dispatch({ type: "moveStart" }),
    moveend: () => { const c = map.getCenter(); dispatch({ type: "moveEnd", center: { lat: c.lat, lon: c.lng } }); },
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

function FitSummary({ state }: { state: State }) {
  // 요약 화면: 승차 지점과 하차 지점이 함께 보이게
  const map = useMap();
  useEffect(() => {
    if (state.step !== "summary" || !state.origin || !state.dest) return;
    map.fitBounds(L.latLngBounds([ll(pickupPoint(state.origin)), ll(state.dest.pin)]).pad(0.35), { animate: true });
  }, [state.step]);   // eslint-disable-line react-hooks/exhaustive-deps
  return null;
}

export function MapView({ state, dispatch, vworldKey }: { state: State; dispatch: (a: Action) => void; vworldKey: string | null }) {
  const { step, origin, dest } = state;
  const choosing = step === "origin" || step === "dest";
  const showOrigin = origin && step !== "origin";
  const showDest = dest && step !== "dest";
  return (
    <div className="map-wrap">
      <MapContainer center={ll(state.center)} zoom={17} minZoom={6} maxZoom={19} zoomControl={false}
                    attributionControl className="map">
        {vworldKey && (
          // 브이월드 WMTS 배경지도(확대 6~19). 약관상 브이월드 지도로 만든 것임을 표기한다.
          <TileLayer url={`https://api.vworld.kr/req/wmts/1.0.0/${vworldKey}/Base/{z}/{y}/{x}.png`}
                     minZoom={6} maxZoom={19}
                     attribution="배경지도 © 브이월드(국토교통부) | 주소 © 행정안전부 주소DB·도로명주소 전자지도" />
        )}
        <Events dispatch={dispatch} />
        <Fly state={state} />
        <FitSummary state={state} />
        {state.located && state.accuracy > 0 && choosing && (
          <Circle center={ll(state.located)} radius={state.accuracy}
                  pathOptions={{ color: "#c79500", weight: 1, fillColor: "#f5b800", fillOpacity: 0.12 }} />
        )}
        {showOrigin && origin.entrance && step === "pickup" && (
          <>
            <Polyline positions={[ll(origin.pin), ll(origin.entrance)]} pathOptions={{ color: "#1b7f3b", dashArray: "4 6", weight: 3 }} />
            <Marker position={ll(origin.pin)} icon={dot("pin-dot")} />
          </>
        )}
        {showOrigin && <Marker position={ll(pickupPoint(origin))} icon={tag("pickup", "승차")} />}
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
