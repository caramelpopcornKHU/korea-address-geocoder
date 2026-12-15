import { useEffect, useReducer, useState } from "react";
import { api } from "./api";
import { MapView } from "./components/MapView";
import { SearchBox } from "./components/SearchBox";
import { Sheet } from "./components/Sheet";
import { initial, reducer } from "./state";
import { useReverse } from "./useReverse";
import { nextSpeed, type Progress, type Speed } from "./ride";

export default function App() {
  const [state, dispatch] = useReducer(reducer, initial);
  const [vworldKey, setKey] = useState<string | null | undefined>(undefined);
  const [searchOpen, setSearchOpen] = useState(false);
  const [locNote, setLocNote] = useState<string | null>(null);
  const [progress, setProgress] = useState<Progress>({ f: 0, secLeft: 0 });
  const [speed, setSpeed] = useState<Speed>(1);
  const choosing = state.step === "origin" || state.step === "dest";
  const rev = useReverse(state.center, state.accuracy, choosing, state.moving);

  useEffect(() => { api.config().then((c) => setKey(c.vworld_key)).catch(() => setKey(null)); }, []);

  function locate() {
    setLocNote(null);
    if (!navigator.geolocation) return setLocNote("이 브라우저는 위치를 지원하지 않아요.");
    navigator.geolocation.getCurrentPosition(
      (p) => dispatch({ type: "fly", to: { lat: p.coords.latitude, lon: p.coords.longitude }, accuracy: p.coords.accuracy }),
      (e) => setLocNote(`현재 위치를 못 받았어요(${e.message}). 지도를 움직여 핀을 놓아 주세요.`),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  }

  // 개발용: 콘솔에서 window.__fakeLocate(위도, 경도, 정확도)로 현재 위치를 흉내 낸다(화면에는 좌표를 쓰지 않는다)
  useEffect(() => {
    (window as unknown as Record<string, unknown>).__fakeLocate = (lat: number, lon: number, acc: number) =>
      dispatch({ type: "fly", to: { lat, lon }, accuracy: acc });
  }, []);

  return (
    <div className={`app step-${state.step}`}>
      <header className="top">
        {choosing ? (
          <SearchBox key={state.step} placeholder={state.step === "dest" ? "도착지 검색 (주소·건물명)" : "출발지 검색 (주소·건물명)"}
                     onPick={(to) => dispatch({ type: "fly", to })} onOpenChange={setSearchOpen} />
        ) : (
          <div className="title"><span className="brand">택시 부르기</span><span className="muted small">주소 찾기 시연</span></div>
        )}
      </header>
      {vworldKey !== undefined && <MapView state={state} dispatch={dispatch} vworldKey={vworldKey} onProgress={setProgress} speed={speed} />}
      <div className={`sheet-wrap ${searchOpen ? "dim" : ""}`} aria-live="polite">
        {locNote && <p className="note sheet-note">{locNote}</p>}
        <Sheet state={state} rev={rev} dispatch={dispatch} onLocate={locate} progress={progress} speed={speed} onSpeed={() => setSpeed(nextSpeed)} />
      </div>
    </div>
  );
}
