// 왼쪽 시연 조작판: 다른 손님 만들기, 전체 빨리감기, 차 상태 수.
import type { Zone } from "../geo";
import type { Speed } from "../ride";
import type { Fleet } from "../useFleet";

type Props = { fleet: Fleet; zone: Zone | null; speed: Speed; onSpeed: () => void };

const ROWS: [keyof Fleet["counts"], string, string][] = [
  ["idle", "대기", "#F2F4F5"],
  ["reposition", "자리 옮기는 중", "#8E979F"],
  ["pickup", "다른 손님 태우러", "#FF8A3D"],
  ["busy", "다른 손님 운행", "#4A5058"],
  ["mine", "내 차", "#3D8BFF"],
];

export function Console({ fleet, zone, speed, onSpeed }: Props) {
  const waiting = fleet.passengers.filter((p) => !p.carId).length;
  return (
    <aside className="console" aria-label="시연 조작판">
      <h1>시연 조작판</h1>
      <button className="ghost" disabled={!zone} onClick={() => void fleet.addPassenger()}>승객 추가</button>
      <button className="ghost" onClick={onSpeed} aria-label={`빨리감기, 지금 ${speed}배속`}>▶▶ {speed}배속</button>
      <p className="muted small">{zone ? `${zone.name} 안에서만 운행해요. 승객 추가를 누르면 무작위 위치에 손님이 생기고, 가까운 빈 차가 데리러 가요.` : "서비스 지역을 불러오는 중…"}</p>
      <dl>
        {ROWS.map(([k, label, color]) => (
          <div key={k} style={{ display: "contents" }}>
            <dt><span className="legend" style={{ background: color }} />{label}</dt><dd>{fleet.counts[k] ?? 0}대</dd>
          </div>
        ))}
        <dt>빈 차를 기다리는 손님</dt><dd>{waiting}명</dd>
      </dl>
    </aside>
  );
}
