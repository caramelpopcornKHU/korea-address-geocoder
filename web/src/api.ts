// 우리 API(FastAPI, localhost)만 부른다. 응답 모양은 api/main.py와 맞춘다.

export type LatLon = { lat: number; lon: number };

export type Level = "BUILDING_INSIDE" | "BUILDING_NEAREST" | "PARCEL";

export type ReverseItem = {
  mgmt_no: string;
  road_addr: string;
  jibun_addr: string | null;
  bldg_nm: string | null;
  label: string;
  dist_m: number;
};

export type ReverseBody =
  | { status: "ok"; level: Level; result: ReverseItem & { retired?: boolean; lot_addr?: string } }
  | { status: "ambiguous"; level: Level; suggestion: ReverseItem; candidates: ReverseItem[]; candidate_count: number }
  | { status: "not_found"; reason?: string };

export type AddressDetail = {
  mgmt_no: string;
  road_addr: string;
  bldg_nm: string | null;
  label: string;
  center: LatLon | null;
  entrance: LatLon | null;
};

export type GeocodeCandidate = { mgmt_no?: string; road_addr?: string; bldg_nm?: string | null; lot?: string };

export type GeocodeBody = {
  status: "ok" | "no_coords" | "ambiguous" | "not_found";
  result?: { mgmt_no?: string; road_addr?: string; bldg_nm?: string | null; lot_addr?: string; center?: LatLon | null };
  candidates?: GeocodeCandidate[];
  candidate_count?: number;
  flags?: string[];
  reason?: string;
};

export type Route = {
  status: "ok" | "not_found" | "unavailable";
  reason?: string;
  distance_m?: number;
  duration_s?: number;
  taxi_fare?: number;
  path?: [number, number][];      // [위도, 경도]
  guides?: { text: string; name: string; distance_m: number }[];
};

async function get<T>(url: string, signal?: AbortSignal): Promise<T> {
  const r = await fetch(url, { signal });
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json() as Promise<T>;
}

export const api = {
  config: () => get<{ vworld_key: string | null; max_accuracy_m: number }>("/app-config"),
  reverse: (p: LatLon, accuracy: number, signal?: AbortSignal) => {
    const q = new URLSearchParams({ lat: p.lat.toFixed(7), lon: p.lon.toFixed(7) });
    if (accuracy > 0) q.set("accuracy_m", String(Math.min(Math.round(accuracy), 100)));
    return get<ReverseBody>(`/reverse?${q}`, signal);
  },
  address: (mgmtNo: string) => get<{ result: AddressDetail }>(`/address/${encodeURIComponent(mgmtNo)}`).then((b) => b.result),
  route: (a: LatLon, b: LatLon) =>
    get<Route>(`/route?${new URLSearchParams({ from_lat: a.lat.toFixed(6), from_lon: a.lon.toFixed(6), to_lat: b.lat.toFixed(6), to_lon: b.lon.toFixed(6) })}`)
      .catch((): Route => ({ status: "unavailable", reason: "서버 연결 실패" })),
  zone: () => get<import("./geo").Zone>("/zone"),
  geocode: (q: string) => get<GeocodeBody>(`/geocode?${new URLSearchParams({ q })}`),
};

// 지오코딩이 입력을 고쳐 읽었을 때 사람에게 보여 줄 말
export const FLAG_TEXT: Record<string, string> = {
  TYPO: "오타를 고쳐 읽었어요",
  ADMIN_DONG: "행정동을 법정동으로 읽었어요",
  RANGE: "지번 범위의 첫 번호로 읽었어요",
  BRAND: "아파트 브랜드 이름으로 읽었어요",
  MISSING_RO: "'로·길'이 빠진 것으로 읽었어요",
  OLD_REGION: "옛 지역 이름으로 읽었어요",
  UNDERGROUND: "지하 주소로 읽었어요",
  DETAIL_IGNORED: "동·층·호는 빼고 찾았어요",
};

export const meters = (m: number) => (m >= 1000 ? `${(m / 1000).toFixed(1)}km` : `${Math.round(m)}m`);

// 두 점 사이 거리(m, 구면 근사). 화면에는 거리만 쓰고 좌표는 쓰지 않는다.
export function distance(a: LatLon, b: LatLon): number {
  const R = 6371008.8, rad = Math.PI / 180;
  const dLat = (b.lat - a.lat) * rad, dLon = (b.lon - a.lon) * rad;
  const h = Math.sin(dLat / 2) ** 2 + Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.asin(Math.sqrt(h));
}
