// 화면 상태 하나(useReducer).
// 흐름: 출발지 핀 → 승차 지점 → 도착지 핀 → 확인 → 차가 옴 → 탑승 → 주행 → 도착 → 하차
import type { LatLon, Route } from "./api";

export type Step =
  | "origin" | "pickup" | "dest" | "summary"            // 고르기
  | "dispatch" | "boarding" | "riding" | "arrived" | "done";  // 타기(흉내)

export type RideKind = "robo" | "driver";   // 자율주행 / 기사님

export type Place = {
  mgmtNo: string | null;      // 주소 관리번호(필지·바다면 없음)
  label: string;              // 이름표('강남파이낸스센터', '테헤란로 152 앞')
  roadAddr: string;
  pin: LatLon;                // 사용자가 고른 핀 자리
};

export type Origin = Place & {
  entrance: LatLon | null;    // 그 주소의 출입구(승차 지점 후보)
  pickup: "entrance" | "pin"; // 어디서 탈지
};

export type FlyTo = { to: LatLon; zoom: number; nonce: number };

export type State = {
  step: Step;
  center: LatLon;             // 지금 지도 가운데(= 핀)
  moving: boolean;            // 지도를 움직이는 중(핀을 들어 올림)
  accuracy: number;           // 현재 위치로 왔을 때의 정확도(m). 손으로 옮기면 0
  located: LatLon | null;     // 정확도 원의 중심
  programmatic: boolean;      // 코드가 옮긴 이동(검색·현재 위치·후보 선택)인가
  flyTo: FlyTo | null;
  origin: Origin | null;
  dest: Place | null;
  rideKind: RideKind;
  carFrom: LatLon | null;     // 호출 때 차가 출발한 곳(지도에만 그린다)
  carId: string | null;       // 배차된 차(차 12대 중 하나)
  approach: Route | null;     // 차 → 승차 지점 경로(카카오, 없으면 'ㄱ'자 흉내)
  ride: Route | null;         // 승차 지점 → 하차 지점 경로
  rideFor: string | null;     // ride 경로가 어떤 승차·하차 쌍의 것인지
};

export const START: LatLon = { lat: 37.5006, lon: 127.0364 };   // 역삼역 근처(공개된 일반 위치, 강남구 안)

export const initial: State = {
  step: "origin", center: START, moving: false, accuracy: 0, located: null,
  programmatic: false, flyTo: null, origin: null, dest: null, rideKind: "robo", carFrom: null, carId: null,
  approach: null, ride: null, rideFor: null,
};

export type Action =
  | { type: "moveStart" }
  | { type: "moveEnd"; center: LatLon }
  | { type: "fly"; to: LatLon; zoom?: number; accuracy?: number }
  | { type: "setOrigin"; place: Place; entrance: LatLon | null }
  | { type: "setPickup"; pickup: "entrance" | "pin" }
  | { type: "toDest" }
  | { type: "setDest"; place: Place }
  | { type: "edit"; which: "origin" | "dest" }
  | { type: "setRideKind"; kind: RideKind }
  | { type: "setRide"; route: Route; key: string }
  | { type: "call"; carFrom: LatLon; approach: Route; carId: string }
  | { type: "carArrived" }
  | { type: "board" }
  | { type: "rideEnded" }
  | { type: "getOff" }
  | { type: "reset" };

let nonce = 0;

export function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "moveStart":
      return { ...s, moving: true };
    case "moveEnd":
      // 사용자가 손으로 옮겼으면 핀은 정확하다고 보고 정확도 원을 지운다
      return s.programmatic
        ? { ...s, moving: false, center: a.center, programmatic: false }
        : { ...s, moving: false, center: a.center, accuracy: 0, located: null };
    case "fly": {
      const acc = a.accuracy ?? 0;
      return { ...s, programmatic: true, accuracy: acc, located: acc > 0 ? a.to : null,
               flyTo: { to: a.to, zoom: a.zoom ?? 18, nonce: ++nonce } };
    }
    case "setOrigin":
      return { ...s, step: "pickup", accuracy: 0, located: null,
               origin: { ...a.place, entrance: a.entrance, pickup: a.entrance ? "entrance" : "pin" } };
    case "setPickup":
      return s.origin ? { ...s, origin: { ...s.origin, pickup: a.pickup } } : s;
    case "toDest":
      // 확인 화면에서 출발지만 고친 경우엔 도착지를 다시 고르지 않고 확인 화면으로 돌아간다
      return { ...s, step: s.dest ? "summary" : "dest" };
    case "setDest":
      return { ...s, step: "summary", dest: a.place, accuracy: 0, located: null };
    case "edit": {
      const p = a.which === "origin" ? s.origin?.pin : s.dest?.pin;
      const next = { ...s, step: a.which as Step, accuracy: 0, located: null };
      return p ? reducer(next, { type: "fly", to: p }) : next;
    }
    case "setRideKind":
      return { ...s, rideKind: a.kind };
    case "setRide":
      return { ...s, ride: a.route, rideFor: a.key };
    case "call":
      return { ...s, step: "dispatch", carFrom: a.carFrom, approach: a.approach, carId: a.carId };
    case "carArrived":
      return s.step === "dispatch" ? { ...s, step: "boarding" } : s;
    case "board":
      return { ...s, step: "riding" };
    case "rideEnded":
      return s.step === "riding" ? { ...s, step: "arrived" } : s;
    case "getOff":
      return { ...s, step: "done" };
    case "reset": {
      // 내린 곳에서 다시 시작. 주행 중 카메라가 움직였으니 지도도 그 자리로 옮긴다.
      const here = s.dest?.pin ?? s.center;
      return reducer({ ...initial, center: here, rideKind: s.rideKind }, { type: "fly", to: here });
    }
  }
}

// 승차 지점: 출입구를 고르면 출입구, 아니면 핀 자리
export const pickupPoint = (o: Origin): LatLon => (o.pickup === "entrance" && o.entrance ? o.entrance : o.pin);

// 경로 선: 카카오 경로가 있으면 그것, 없으면 'ㄱ'자 흉내
export const rideKey = (o: Origin, d: Place) => { const p = pickupPoint(o); return [p.lat, p.lon, d.pin.lat, d.pin.lon].map((v) => v.toFixed(6)).join(","); };
export const routePath = (r: Route | null, a: LatLon, b: LatLon, fallback: (a: LatLon, b: LatLon) => LatLon[]): LatLon[] =>
  r?.status === "ok" && r.path && r.path.length > 1 ? r.path.map(([lat, lon]) => ({ lat, lon })) : fallback(a, b);
