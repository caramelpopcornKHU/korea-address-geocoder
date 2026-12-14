// 아래 시트: 단계마다 무엇을 보여 주고 무엇을 누르게 할지
import { useState } from "react";
import { api, distance, meters, type ReverseBody, type ReverseItem } from "../api";
import { pickupPoint, type Action, type Place, type State } from "../state";
import type { ReverseState } from "../useReverse";

type Props = { state: State; rev: ReverseState; dispatch: (a: Action) => void; onLocate: () => void };

export function Sheet({ state, rev, dispatch, onLocate }: Props) {
  switch (state.step) {
    case "origin":
    case "dest":
      return <ChoosePlace state={state} rev={rev} dispatch={dispatch} onLocate={onLocate} />;
    case "pickup":
      return <ChoosePickup state={state} dispatch={dispatch} />;
    case "summary":
      return <Summary state={state} dispatch={dispatch} />;
    case "called":
      return (
        <section className="sheet">
          <h2>택시를 불렀어요 <span className="badge">흉내</span></h2>
          <p>기사님이 <strong>{state.origin?.label}</strong> {state.origin?.pickup === "entrance" ? "출입구" : "핀 자리"}로 가요.</p>
          <p className="muted">실제 배차는 없습니다. 주소 찾기 데모예요.</p>
          <div className="actions"><button className="primary wide" onClick={() => dispatch({ type: "reset" })}>처음으로</button></div>
        </section>
      );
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
      <span className={`step-dot ${isDest ? "dest" : "origin"}`} />
      <span className="muted">{isDest ? "2/3 · 어디서 내릴까요?" : "1/3 · 어디서 탈까요?"}</span>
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
                <span className="muted">{c.road_addr} · {c.dist_m === 0 ? "건물 안" : `${meters(c.dist_m)}`}</span>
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
      <div className="sheet-head"><span className="step-dot origin" /><span className="muted">1/3 · 승차 지점</span>
        <button className="ghost small" onClick={() => dispatch({ type: "edit", which: "origin" })}>다시 고르기</button></div>
      <h2>{o.label}, 어디서 탈까요?</h2>
      {o.entrance ? (
        <div className="choices" role="radiogroup" aria-label="승차 지점">
          <label className={o.pickup === "entrance" ? "on" : ""}>
            <input type="radio" name="pickup" checked={o.pickup === "entrance"} onChange={() => dispatch({ type: "setPickup", pickup: "entrance" })} />
            <span><strong>건물 출입구</strong><span className="muted">핀에서 {meters(gap!)} · 기사님이 찾기 쉬워요</span></span>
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

// ---------------------------------------------------------------- 요약
function Summary({ state, dispatch }: { state: State; dispatch: (a: Action) => void }) {
  const o = state.origin!, d = state.dest!;
  const km = distance(pickupPoint(o), d.pin);
  return (
    <section className="sheet">
      <div className="sheet-head"><span className="step-dot" /><span className="muted">3/3 · 확인</span></div>
      <ul className="route">
        <li><button className="row" onClick={() => dispatch({ type: "edit", which: "origin" })}>
          <span className="step-dot origin" /><span><strong>{o.label}</strong>
          <span className="muted">{o.pickup === "entrance" ? "출입구에서 탑승" : "핀 자리에서 탑승"} · 바꾸기</span></span></button></li>
        <li><button className="row" onClick={() => dispatch({ type: "edit", which: "dest" })}>
          <span className="step-dot dest" /><span><strong>{d.label}</strong><span className="muted">하차 · 바꾸기</span></span></button></li>
      </ul>
      <p className="muted">직선거리 {meters(km)}</p>
      <div className="actions"><button className="primary wide" onClick={() => dispatch({ type: "call" })}>택시 부르기</button></div>
    </section>
  );
}
