// 화면 상태 하나(useReducer). 흐름: 출발지 핀 → 승차 지점 → 도착지 핀 → 요약 → 호출(흉내)
import type { LatLon } from "./api";

export type Step = "origin" | "pickup" | "dest" | "summary" | "called";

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
};

export const START: LatLon = { lat: 37.5665, lon: 126.978 };   // 서울시청 부근(공개된 일반 위치)

export const initial: State = {
  step: "origin", center: START, moving: false, accuracy: 0, located: null,
  programmatic: false, flyTo: null, origin: null, dest: null,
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
  | { type: "call" }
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
      // 요약에서 출발지만 고친 경우엔 도착지를 다시 고르지 않고 요약으로 돌아간다
      return { ...s, step: s.dest ? "summary" : "dest" };
    case "setDest":
      return { ...s, step: "summary", dest: a.place, accuracy: 0, located: null };
    case "edit": {
      const p = a.which === "origin" ? s.origin?.pin : s.dest?.pin;
      const next = { ...s, step: a.which as Step, accuracy: 0, located: null };
      return p ? reducer(next, { type: "fly", to: p }) : next;
    }
    case "call":
      return { ...s, step: "called" };
    case "reset":
      return { ...initial, center: s.center };
  }
}

// 승차 지점: 출입구를 고르면 출입구, 아니면 핀 자리
export const pickupPoint = (o: Origin): LatLon => (o.pickup === "entrance" && o.entrance ? o.entrance : o.pin);
