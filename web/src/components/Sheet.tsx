// 아래 시트: 단계마다 무엇을 보여 주고 무엇을 누르게 할지
import { useEffect, useState } from "react";
import { api, distance, meters, type ReverseBody, type ReverseItem } from "../api";
import { pickupPoint, rideKey, type Action, type Place, type State } from "../state";
import type { ReverseState } from "../useReverse";
import { carStart, pathLength, elbow, realMinutes, won, minutes, type Progress, type Speed } from "../ride";
import { RideSheet } from "./RideSheet";

type Props = { state: State; rev: ReverseState; dispatch: (a: Action) => void; onLocate: () => void;
               progress: Progress; speed: Speed; onSpeed: () => void };

export function Sheet({ state, rev, dispatch, onLocate, progress, speed, onSpeed }: Props) {
  switch (state.step) {
    case "origin":
    case "dest":
      return <ChoosePlace state={state} rev={rev} dispatch={dispatch} onLocate={onLocate} progress={progress} speed={speed} onSpeed={onSpeed} />;
    case "pickup":
      return <ChoosePickup state={state} dispatch={dispatch} />;
    case "summary":
      return <Summary state={state} dispatch={dispatch} />;
    default:
      return <RideSheet state={state} dispatch={dispatch} progress={progress} speed={speed} onSpeed={onSpeed} />;
  }
}

// ---------------------------------------------------------------- 출발지·도착지 핀
function ChoosePlace({ state, rev, dispatch, onLocate }: Props) {
  const isDest = state.step === "dest";
  const verb = isDest ? "내릴게요" : "탈게요";
  const [busy, setBusy] = useState(false);

  async function confirm(item: ReverseItem | null, label: string, roadAddr: string) {
    const place: Place = { mgmtNo: item?.mgmt_no ?? null, label, roadAddr, pin: state.center };
    if (isDest) return dispatch({ type: "setDest", place });
    setBusy(true);
    try {
      const a = item ? await api.address(item.mgmt_no) : null;
      dispatch({ type: "setOrigin", place, entrance: a?.entrance ?? null });
    } finally { setBusy(false); }
  }

  const head = (
    <div className="sheet-head">
      <span className="muted">{isDest ? "2/3 어디서 내릴까요?" : "1/3 어디서 탈까요?"}</span>
      {!isDest && <button className="ghost small" onClick={onLocate}>현재 위치</button>}
      {isDest && <button className="ghost small" onClick={() => dispatch({ type: "edit", which: "origin" })}>출발지 바꾸기</button>}
    </div>
  );

  // 도착지 단계 처음: 핀이 아직 출발지 자리에 있으면 '여기서 내릴게요'를 보여 주지 않고 고르라고 안내한다
  if (isDest && state.origin && !state.dest && distance(state.center, state.origin.pin) < 1 && !state.moving) {
    return <section className="sheet">{head}<h2>어디서 내릴까요?</h2>
      <p className="muted">지도를 움직여 하차 핀을 놓거나, 위 검색창에 도착지를 입력하세요.</p></section>;
  }
  if (state.moving || rev.kind === "loading" || rev.kind === "idle") {
    return <section className="sheet">{head}<div className="skeleton" aria-busy="true"><span /><span /></div>
      <p className="muted">{state.moving ? "지도를 움직이는 중… 멈추면 주소를 찾아요" : "주소를 찾는 중…"}</p></section>;
  }
  if (rev.kind === "error") {
    return <section className="sheet">{head}<p className="note">주소를 찾지 못했어요({rev.message}). 서버가 켜져 있는지 확인해 주세요.</p></section>;
  }
  const b: ReverseBody = rev.body;
  if (b.status === "not_found") {
    return <section className="sheet">{head}<h2>여기는 {isDest ? "내릴" : "탈"} 수 없어요</h2>
      <p className="muted">주변 300m 안에 건물도 땅 지번도 없어요. 핀을 길가로 옮겨 주세요.</p></section>;
  }
  if (b.status === "ambiguous") {
    return (
      <section className="sheet">
        {head}
        <h2>이 중 어디인가요?</h2>
        <p className="muted">현재 위치가 정확하지 않아요(정확도 {meters(state.accuracy)}). 고르면 핀이 그 건물로 가요.</p>
        <ul className="list">
          {b.candidates.slice(0, 5).map((c, i) => (
            <li key={c.mgmt_no}>
              <button className={`row ${i === 0 ? "top" : ""}`} onClick={async () => {
                const a = await api.address(c.mgmt_no);
                if (a.center) dispatch({ type: "fly", to: a.center, zoom: 18 });
              }}>
                <strong>{c.label}{i === 0 && <span className="badge">추천</span>}</strong>
                <span className="muted">{c.road_addr}</span><span className="dist">{c.dist_m === 0 ? "건물 안" : meters(c.dist_m)}</span>
              </button>
            </li>
          ))}
        </ul>
        <p className="muted small">목록에 없으면 지도를 움직여 핀을 직접 놓으세요.</p>
      </section>
    );
  }
  const r = b.result;
  const parcel = b.level === "PARCEL";
  const label = r.label;
  return (
    <section className="sheet">
      {head}
      <h2>{label}에서 {verb}</h2>
      <p className="addr">
        {b.level === "BUILDING_INSIDE" && <span className="badge ok">건물 안</span>}
        {b.level === "BUILDING_NEAREST" && <span className="badge warn">{r.dist_m < 1 ? "건물 바로 앞" : `건물에서 ${meters(r.dist_m)}`}</span>}
        {parcel && <span className="badge warn">건물 없는 땅</span>}
        {r.road_addr ?? r.lot_addr}
      </p>
      {r.retired && <p className="note">폐지된 주소예요</p>}
      {state.accuracy > 0 && <p className="muted small">현재 위치 정확도 {meters(state.accuracy)} 안에 이 주소 하나뿐이에요</p>}
      <div className="actions">
        <button className="primary wide" disabled={busy}
                onClick={() => confirm(parcel ? null : r, label, r.road_addr ?? r.lot_addr ?? label)}>
          {isDest ? "도착지로 설정" : "출발지로 설정"}
        </button>
      </div>
    </section>
  );
}

// ---------------------------------------------------------------- 승차 지점
function ChoosePickup({ state, dispatch }: { state: State; dispatch: (a: Action) => void }) {
  const o = state.origin!;
  const gap = o.entrance ? distance(o.pin, o.entrance) : null;
  return (
    <section className="sheet">
      <div className="sheet-head"><span className="muted">1/3 승차 지점</span>
        <button className="ghost small" onClick={() => dispatch({ type: "edit", which: "origin" })}>다시 고르기</button></div>
      <h2>{o.label}, 어디서 탈까요?</h2>
      {o.entrance ? (
        <div className="choices" role="radiogroup" aria-label="승차 지점">
          <label className={o.pickup === "entrance" ? "on" : ""}>
            <input type="radio" name="pickup" checked={o.pickup === "entrance"} onChange={() => dispatch({ type: "setPickup", pickup: "entrance" })} />
            <span><strong>건물 출입구</strong><span className="muted">핀에서 {meters(gap!)}, 차가 찾기 쉬워요</span></span>
          </label>
          <label className={o.pickup === "pin" ? "on" : ""}>
            <input type="radio" name="pickup" checked={o.pickup === "pin"} onChange={() => dispatch({ type: "setPickup", pickup: "pin" })} />
            <span><strong>핀 자리</strong><span className="muted">지금 찍은 곳 그대로</span></span>
          </label>
        </div>
      ) : (
        <p className="muted">이 주소는 출입구 정보가 없어 핀 자리에서 타요.</p>
      )}
      <div className="actions"><button className="primary wide" onClick={() => dispatch({ type: "toDest" })}>다음: 도착지 고르기</button></div>
    </section>
  );
}

// ---------------------------------------------------------------- 확인
function Summary({ state, dispatch }: { state: State; dispatch: (a: Action) => void }) {
  const o = state.origin!, d = state.dest!;
  const pick = pickupPoint(o);
  const key = rideKey(o, d);
  const [calling, setCalling] = useState(false);

  // 승차 → 하차 경로(카카오). 같은 쌍이면 다시 부르지 않는다.
  useEffect(() => {
    if (state.rideFor === key) return;
    let live = true;
    api.route(pick, d.pin).then((route) => { if (live) dispatch({ type: "setRide", route, key }); });
    return () => { live = false; };
  }, [key]);   // eslint-disable-line react-hooks/exhaustive-deps

  const r = state.rideFor === key ? state.ride : null;
  const ok = r?.status === "ok";
  const fallbackM = pathLength(elbow(pick, d.pin));

  async function call() {
    setCalling(true);
    const from = carStart(pick);
    const approach = await api.route(from, pick);   // 차가 오는 길도 실제 도로로
    setCalling(false);
    dispatch({ type: "call", carFrom: from, approach });
  }

  return (
    <section className="sheet">
      <div className="sheet-head"><span className="muted">3/3 확인</span></div>
      <ol className="route">
        <li><button className="leg" onClick={() => dispatch({ type: "edit", which: "origin" })}>
          <span className="leg-mark origin" aria-hidden="true" />
          <span><strong>{o.label}</strong><span className="muted">{o.pickup === "entrance" ? "출입구에서 타요" : "핀 자리에서 타요"}</span></span>
          <span className="leg-edit">바꾸기</span></button></li>
        <li><button className="leg" onClick={() => dispatch({ type: "edit", which: "dest" })}>
          <span className="leg-mark dest" aria-hidden="true" />
          <span><strong>{d.label}</strong><span className="muted">핀 자리에서 내려요</span></span>
          <span className="leg-edit">바꾸기</span></button></li>
      </ol>
      <dl className="facts" aria-live="polite">
        <div><dt>거리</dt><dd>{ok ? meters(r!.distance_m!) : r ? meters(fallbackM) : "…"}</dd></div>
        <div><dt>예상 시간</dt><dd>{ok ? minutes(r!.duration_s!) : r ? `약 ${realMinutes(fallbackM)}분` : "…"}</dd></div>
        <div><dt>예상 요금</dt><dd>{ok && r!.taxi_fare ? won(r!.taxi_fare) : r ? "없음" : "…"}</dd></div>
      </dl>
      <div className="kind" role="radiogroup" aria-label="차량 종류">
        {([["robo", "자율주행", "운전석이 비어 있어요"], ["driver", "기사님 택시", "기사님이 운전해요"]] as const).map(([k, name, sub]) => (
          <label key={k} className={state.rideKind === k ? "on" : ""}>
            <input type="radio" name="kind" checked={state.rideKind === k} onChange={() => dispatch({ type: "setRideKind", kind: k })} />
            <strong>{name}</strong><span className="muted">{sub}</span>
          </label>
        ))}
      </div>
      <p className="muted small">
        {ok ? "경로·시간·요금은 카카오모빌리티 길찾기 결과예요. 시연에서는 빠르게 움직이고, 빨리감기로 더 빠르게 할 수 있어요."
            : r ? `길찾기를 못 해서(${r.reason ?? r.status}) 꺾인 직선으로 보여 드려요.` : "경로를 찾는 중…"}
      </p>
      <div className="actions">
        <button className="primary wide" disabled={calling} onClick={call}>
          {calling ? "차를 찾는 중…" : state.rideKind === "robo" ? "자율주행차 부르기" : "택시 부르기"}
        </button>
      </div>
    </section>
  );
}
