// 주행 흉내: 길 찾기 엔진이 없으니 'ㄱ'자 경로(가로 먼저, 세로 나중)로 움직인다.
// 실제 도로가 아니라는 것은 화면에도 적는다.
import { distance, type LatLon } from "./api";

// 화면 속 차는 거리와 상관없이 같은 속도로 움직인다(가까우면 빨리 끝나고, 멀면 오래 간다).
// 빨리감기는 이 속도에 배수를 곱한다.
export const SIM_MPS = 50;                 // 1배속: 초당 50m(실제 도심 속도의 약 7~9배)
export const SPEEDS = [1, 2, 4, 8] as const;
export type Speed = (typeof SPEEDS)[number];
export const nextSpeed = (s: Speed): Speed => SPEEDS[(SPEEDS.indexOf(s) + 1) % SPEEDS.length];
export type Progress = { f: number; secLeft: number; at?: { lat: number; lon: number }; heading?: number };   // at: 내 차 위치(관제 화면용)
export const CITY_KMH = 20;        // '실제로는 몇 분' 계산에 쓰는 도심 평균 속도(가정)

export const elbow = (a: LatLon, b: LatLon): LatLon[] => [a, { lat: a.lat, lon: b.lon }, b];

export function pathLength(p: LatLon[]): number {
  let m = 0;
  for (let i = 1; i < p.length; i++) m += distance(p[i - 1], p[i]);
  return m;
}

// 경로 위 f(0~1) 지점과 그 구간의 방향(도, 북=0 시계방향)
export function along(p: LatLon[], f: number): { at: LatLon; heading: number } {
  const total = pathLength(p);
  let left = Math.max(0, Math.min(1, f)) * total;
  for (let i = 1; i < p.length; i++) {
    const seg = distance(p[i - 1], p[i]);
    if (left <= seg || i === p.length - 1) {
      const t = seg === 0 ? 1 : Math.min(1, left / seg);
      const a = p[i - 1], b = p[i];
      return { at: { lat: a.lat + (b.lat - a.lat) * t, lon: a.lon + (b.lon - a.lon) * t }, heading: bearing(a, b) };
    }
    left -= seg;
  }
  return { at: p[p.length - 1], heading: 0 };
}

function bearing(a: LatLon, b: LatLon): number {
  const dx = (b.lon - a.lon) * Math.cos((a.lat * Math.PI) / 180);
  const dy = b.lat - a.lat;
  if (dx === 0 && dy === 0) return 0;
  return (Math.atan2(dx, dy) * 180) / Math.PI;
}

// 차가 처음 있던 곳: 승차 지점에서 600m쯤 떨어진 아무 방향
export function carStart(pickup: LatLon): LatLon {
  const ang = Math.random() * Math.PI * 2;
  const dLat = (600 / 111_320) * Math.cos(ang);
  const dLon = (600 / (111_320 * Math.cos((pickup.lat * Math.PI) / 180))) * Math.sin(ang);
  return { lat: pickup.lat + dLat, lon: pickup.lon + dLon };
}

export const realMinutes = (m: number) => Math.max(1, Math.round(m / ((CITY_KMH * 1000) / 60)));

export const minutes = (sec: number) => `${Math.max(1, Math.round(sec / 60))}분`;
export const won = (n: number) => `${n.toLocaleString("ko-KR")}원`;

// 경로 위 각 회전 안내가 출발점에서 몇 m 지점인지(카카오 안내의 distance는 앞 안내에서부터의 거리)
export function guideMarks(guides: { text: string; name: string; distance_m: number }[]) {
  let acc = 0;
  return guides.map((g) => ({ ...g, at: (acc += g.distance_m) }));
}
