// 자율주행차 12대 시뮬레이터(화면 쪽).
// 상태: 대기(서 있음) / 재배치(차가 모자란 동으로 이동) / 손님 태우러(다른 손님) / 운행 중(지도에서 사라짐) / 내 차.
// 빈 차 배치: 동별 목표 대수(/zone, 건물 수 비례)에 맞춰, 남는 동 → 모자라는 동으로 가까운 차 한 대씩 옮기고 도착하면 선다.
// 모든 이동은 카카오 길찾기 경로(/route), 실패하면 'ㄱ'자 흉내. 속도는 내 차와 같은 SIM_MPS × 빨리감기.
import { useCallback, useEffect, useRef, useState } from "react";
import { api, distance, type LatLon, type Route } from "./api";
import { areaOf, randomIn, type Zone } from "./geo";
import { along, elbow, pathLength, SIM_MPS } from "./ride";

export type CarState = "idle" | "reposition" | "pickup" | "busy" | "mine";
export type FleetCar = {
  id: string; name: string; pos: LatLon; heading: number; state: CarState;
  path: LatLon[] | null; len: number; f: number;
  until: number;            // busy: 다시 나타날 시각(시뮬레이션 초)
  passenger: string | null; // pickup: 태우러 가는 손님
};
export type Passenger = { id: string; pos: LatLon; carId: string | null };

const REBALANCE_S = 6;       // 몇 초(시뮬레이션)마다 재배치를 볼지
const BUSY_S = 40;           // 다른 손님을 태우고 사라져 있는 시간(시뮬레이션 초)

const toPath = (r: Route, a: LatLon, b: LatLon): LatLon[] =>
  r.status === "ok" && r.path && r.path.length > 1 ? r.path.map(([lat, lon]) => ({ lat, lon })) : elbow(a, b);

export function useFleet(zone: Zone | null, speed: number) {
  const cars = useRef<FleetCar[]>([]);
  const pax = useRef<Passenger[]>([]);
  const clock = useRef(0);                 // 시뮬레이션 시계(초, 빨리감기 반영)
  const nextRebalance = useRef(REBALANCE_S);
  const busyRoute = useRef(false);         // 재배치 경로를 한 번에 하나만 부른다
  const spd = useRef(speed);
  spd.current = speed;
  const [, setFrame] = useState(0);        // 10fps로 다시 그리기
  const seq = useRef(0);

  // 처음 배치: 동별 목표 대수만큼 그 동 안 무작위 점에
  useEffect(() => {
    if (!zone || cars.current.length) return;
    let n = 0;
    for (const a of zone.areas) for (let k = 0; k < a.target; k++) {
      n += 1;
      cars.current.push({ id: `R-${String(n).padStart(2, "0")}`, name: `자율주행차 R-${String(n).padStart(2, "0")}`,
        pos: randomIn(a.geometry.coordinates), heading: Math.random() * 360, state: "idle", path: null, len: 0, f: 0, until: 0, passenger: null });
    }
    setFrame((x) => x + 1);
  }, [zone]);

  const send = useCallback(async (car: FleetCar, to: LatLon, state: CarState) => {
    const r = await api.route(car.pos, to);
    const path = toPath(r, car.pos, to);
    Object.assign(car, { state, path, len: Math.max(1, pathLength(path)), f: 0 });
  }, []);

  // 손님에게 가장 가까운 대기 차를 보낸다(없으면 손님은 기다리고, 다음 재배치 때 다시 본다)
  const assign = useCallback(async (p: Passenger) => {
    const idle = cars.current.filter((c) => c.state === "idle");
    if (!idle.length) return;
    const car = idle.reduce((a, b) => (distance(a.pos, p.pos) <= distance(b.pos, p.pos) ? a : b));
    car.state = "pickup"; car.passenger = p.id; p.carId = car.id;
    await send(car, p.pos, "pickup");
  }, [send]);

  // 재배치: 목표보다 많은 동의 대기 차 중, 모자라는 동에 가장 가까운 한 대
  const rebalance = useCallback(async () => {
    const waiting = pax.current.filter((p) => !p.carId);
    for (const p of waiting) await assign(p);
    if (!zone || busyRoute.current) return;
    const idle = cars.current.filter((c) => c.state === "idle");
    const have = new Map<string, FleetCar[]>();
    for (const c of idle) { const a = areaOf(c.pos, zone) ?? "?"; have.set(a, [...(have.get(a) ?? []), c]); }
    const moving = new Map<string, number>();
    for (const c of cars.current) if (c.state === "reposition" && c.path) {
      const a = areaOf(c.path[c.path.length - 1], zone); if (a) moving.set(a, (moving.get(a) ?? 0) + 1);
    }
    const short = zone.areas.filter((a) => (have.get(a.emd_cd)?.length ?? 0) + (moving.get(a.emd_cd) ?? 0) < a.target);
    const spare = idle.filter((c) => { const a = areaOf(c.pos, zone); const t = zone.areas.find((x) => x.emd_cd === a)?.target ?? 0; return (have.get(a ?? "?")?.length ?? 0) > t; });
    if (!short.length || !spare.length) return;
    let best: { car: FleetCar; to: LatLon; d: number } | null = null;
    for (const a of short) {
      const to = randomIn(a.geometry.coordinates);
      for (const c of spare) { const d = distance(c.pos, to); if (!best || d < best.d) best = { car: c, to, d }; }
    }
    if (!best) return;
    busyRoute.current = true;
    best.car.state = "reposition";
    await send(best.car, best.to, "reposition").finally(() => { busyRoute.current = false; });
  }, [zone, send, assign]);

  // 움직이기
  useEffect(() => {
    let raf = 0, prev = performance.now(), lastPaint = 0;
    const tick = (now: number) => {
      const dt = Math.min(0.1, (now - prev) / 1000) * spd.current;
      prev = now;
      clock.current += dt;
      for (const c of cars.current) {
        if (c.state === "busy" && clock.current >= c.until && zone) {
          Object.assign(c, { state: "idle", pos: randomIn(zone.geometry.coordinates), path: null });
        }
        if ((c.state === "reposition" || c.state === "pickup") && c.path) {
          c.f = Math.min(1, c.f + (dt * SIM_MPS) / c.len);
          const { at, heading } = along(c.path, c.f);
          c.pos = at; c.heading = heading;
          if (c.f >= 1) {
            if (c.state === "pickup") {
              pax.current = pax.current.filter((p) => p.id !== c.passenger);
              Object.assign(c, { state: "busy", until: clock.current + BUSY_S, path: null, passenger: null });
            } else Object.assign(c, { state: "idle", path: null });
          }
        }
      }
      if (clock.current >= nextRebalance.current) { nextRebalance.current = clock.current + REBALANCE_S; void rebalance(); }
      if (now - lastPaint > 100) { lastPaint = now; setFrame((x) => x + 1); }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [zone, rebalance]);

  // 다른 손님: 강남구 안 무작위 위치 → 가장 가까운 대기 차가 데리러 감
  const addPassenger = useCallback(async () => {
    if (!zone) return;
    const p: Passenger = { id: `P${++seq.current}`, pos: randomIn(zone.geometry.coordinates), carId: null };
    pax.current = [...pax.current, p];
    await assign(p);
    setFrame((x) => x + 1);
  }, [zone, assign]);

  // 내 호출: 직선거리로 가까운 대기 차 3대 → 카카오 도착 시간으로 가장 빨리 오는 차
  const pickForMe = useCallback(async (pickup: LatLon) => {
    const near = cars.current.filter((c) => c.state === "idle")
      .sort((a, b) => distance(a.pos, pickup) - distance(b.pos, pickup)).slice(0, 3);
    if (!near.length) return null;
    near.forEach((c) => (c.state = "mine"));                // 고르는 동안 다른 손님에게 안 가게
    const routes = await Promise.all(near.map((c) => api.route(c.pos, pickup)));
    const eta = (r: Route, c: FleetCar) => (r.status === "ok" && r.duration_s != null ? r.duration_s : distance(c.pos, pickup) / 5);
    let k = 0;
    near.forEach((c, i) => { if (eta(routes[i], c) < eta(routes[k], near[k])) k = i; });
    near.forEach((c, i) => { if (i !== k) c.state = "idle"; });
    const car = near[k];
    return { id: car.id, name: car.name, from: { ...car.pos }, route: routes[k],
             compared: near.map((c, i) => ({ name: c.name, eta_s: eta(routes[i], c) })) };
  }, []);

  // 내 운행이 끝나면 그 차는 하차 지점에 빈 차로 남는다. 호출을 취소하면 제자리로.
  const release = useCallback((id: string, at?: LatLon) => {
    const c = cars.current.find((x) => x.id === id);
    if (c) Object.assign(c, { state: "idle", path: null, ...(at ? { pos: { ...at } } : {}) });
  }, []);

  const counts = cars.current.reduce((m, c) => ({ ...m, [c.state]: (m[c.state] ?? 0) + 1 }), {} as Record<CarState, number>);
  return { cars: cars.current, passengers: pax.current, counts, addPassenger, pickForMe, release };
}

export type Fleet = ReturnType<typeof useFleet>;
