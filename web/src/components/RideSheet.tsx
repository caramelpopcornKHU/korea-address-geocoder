// 타기(흉내): 차가 옴 → 탑승 → 주행 → 도착 → 하차
// 주행 중 위쪽 판: 다음 회전 안내와 남은 거리를 크게(차 계기판처럼).
import { meters, type Route } from "../api";
import { elbow, guideMarks, minutes, pathLength, realMinutes, won, type Progress, type Speed } from "../ride";
import { pickupPoint, type Action, type State } from "../state";

type Props = { state: State; dispatch: (a: Action) => void; progress: Progress; speed: Speed; onSpeed: () => void };

// 시연용 차량 표시(실제 차량·사람이 아님)
const CAR = { robo: { name: "자율주행차 R-07", plate: "시험운행 07" }, driver: { name: "기사님 택시", plate: "서울 32바 4821" } };

const okRoute = (r: Route | null) => (r?.status === "ok" ? r : null);

export function RideSheet({ state, dispatch, progress: { f: progress, secLeft }, speed, onSpeed }: Props) {
  const o = state.origin!, d = state.dest!, kind = state.rideKind, car = CAR[kind];
  const pick = pickupPoint(o);
  const where = o.pickup === "entrance" ? `${o.label} 출입구` : `${o.label} 핀 자리`;
  const ride = okRoute(state.ride);
  const total = ride?.distance_m ?? pathLength(elbow(pick, d.pin));
  const realTime = ride?.duration_s ? minutes(ride.duration_s) : `약 ${realMinutes(total)}분`;

  if (state.step === "dispatch") {
    const ap = okRoute(state.approach);
    const apM = ap?.distance_m ?? (state.carFrom ? pathLength(elbow(state.carFrom, pick)) : 0);
    const left = Math.ceil(secLeft);
    return (
      <section className="sheet">
        <Panel kicker={`${where}로 오는 중`} big={`${left}초`} sub={`${meters(apM * (1 - progress))} 남음${ap?.duration_s ? `, 실제로는 ${minutes(ap.duration_s)}` : ""}`} progress={progress} />
        <Speedo speed={speed} onSpeed={onSpeed} />
        <Vehicle car={car} note={kind === "robo" ? "도착하면 문이 열려요" : "기사님이 승차 지점으로 오고 있어요"} />
      </section>
    );
  }

  if (state.step === "boarding") {
    return (
      <section className="sheet">
        <h2>차가 도착했어요</h2>
        <p className="muted">{where}에 서 있어요.</p>
        <Vehicle car={car} note={kind === "robo" ? "운전석은 비어 있어요. 뒷좌석에 타고 안전띠를 매 주세요." : "번호판을 확인하고 타 주세요."} />
        <div className="actions">
          <button className="primary wide" onClick={() => dispatch({ type: "board" })}>{kind === "robo" ? "탑승하고 출발" : "탔어요, 출발"}</button>
        </div>
      </section>
    );
  }

  if (state.step === "riding") {
    const done = total * progress;
    const left = Math.ceil(secLeft);
    const next = ride?.guides ? guideMarks(ride.guides).find((g) => g.at > done) : undefined;
    return (
      <section className="sheet">
        <Panel
          kicker={next ? `${meters(next.at - done)} 앞` : `${d.label}까지`}
          big={next ? next.text : meters(total - done)}
          sub={`${d.label}까지 ${meters(total - done)}, ${left}초 뒤 도착 (실제 ${realTime})`}
          progress={progress} turn={!!next} />
        <Speedo speed={speed} onSpeed={onSpeed} />
        {!ride && <p className="muted small">길찾기를 못 해서 꺾인 직선으로 움직여요.</p>}
      </section>
    );
  }

  if (state.step === "arrived") {
    return (
      <section className="sheet">
        <h2>{d.label}에 도착했어요</h2>
        <p className="muted">{kind === "robo" ? "차가 멈추면 문이 열려요. 내릴 때 뒤에서 오는 자전거를 확인하세요." : "내릴 때 뒤에서 오는 차와 자전거를 확인하세요."}</p>
        <div className="actions"><button className="primary wide" onClick={() => dispatch({ type: "getOff" })}>내리기</button></div>
      </section>
    );
  }

  // done
  return (
    <section className="sheet">
      <h2>운행이 끝났어요</h2>
      <ol className="route receipt">
        <li><span className="leg-mark origin" aria-hidden="true" /><span><strong>{o.label}</strong><span className="muted">탄 곳</span></span></li>
        <li><span className="leg-mark dest" aria-hidden="true" /><span><strong>{d.label}</strong><span className="muted">내린 곳</span></span></li>
      </ol>
      <dl className="facts">
        <div><dt>거리</dt><dd>{meters(total)}</dd></div>
        <div><dt>실제였다면</dt><dd>{realTime}</dd></div>
        <div><dt>예상 요금</dt><dd>{ride?.taxi_fare ? won(ride.taxi_fare) : "없음"}</dd></div>
      </dl>
      <p className="muted small">시연이라 요금은 받지 않아요.</p>
      <div className="actions"><button className="primary wide" onClick={() => dispatch({ type: "reset" })}>새로 부르기</button></div>
    </section>
  );
}

function Panel({ kicker, big, sub, progress, turn }: { kicker: string; big: string; sub: string; progress: number; turn?: boolean }) {
  return (
    <div className="panel" role="status">
      <div className="panel-kicker">{kicker}</div>
      <div className={`panel-big ${turn ? "turn" : ""}`}>{big}</div>
      <div className="panel-sub">{sub}</div>
      <div className="panel-bar" aria-hidden="true"><span style={{ width: `${progress * 100}%` }} /></div>
    </div>
  );
}

// 빨리감기: 누를 때마다 1 → 2 → 4 → 8배속 → 1
function Speedo({ speed, onSpeed }: { speed: Speed; onSpeed: () => void }) {
  return (
    <div className="speedo">
      <button className="ghost" onClick={onSpeed} aria-label={`빨리감기, 지금 ${speed}배속`}>
        <span aria-hidden="true">▶▶</span> {speed}배속
      </button>
      <span className="muted small">누를 때마다 빨라져요</span>
    </div>
  );
}

function Vehicle({ car, note }: { car: { name: string; plate: string }; note: string }) {
  return (
    <div className="vehicle">
      <span className="plate">{car.plate}</span>
      <span><strong>{car.name}</strong><span className="muted">{note}</span></span>
    </div>
  );
}
