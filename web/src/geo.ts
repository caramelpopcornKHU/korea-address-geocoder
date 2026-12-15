// 서비스 지역 도구: 점이 경계 안인지, 경계 안 무작위 점. GeoJSON 좌표는 [경도, 위도].
import type { LatLon } from "./api";

export type Multi = number[][][][];   // MultiPolygon coordinates

export type Area = { emd_cd: string; name: string; n_bldg: number; target: number; geometry: { type: string; coordinates: Multi };
                     spots: [number, number][] };   // spots: 도로 위 대기 지점 [경도, 위도]
export type Zone = { zone_id: string; name: string; cars: number; geometry: { type: string; coordinates: Multi }; areas: Area[] };

function inRing(p: LatLon, ring: number[][]): boolean {
  let inside = false;
  for (let i = 0, j = ring.length - 1; i < ring.length; j = i++) {
    const [xi, yi] = ring[i], [xj, yj] = ring[j];
    if ((yi > p.lat) !== (yj > p.lat) && p.lon < ((xj - xi) * (p.lat - yi)) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

// 다각형 안 = 바깥 고리 안이고 구멍 안이 아님
export const inMulti = (p: LatLon, m: Multi) =>
  m.some(([outer, ...holes]) => inRing(p, outer) && !holes.some((h) => inRing(p, h)));

function bbox(m: Multi) {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity;
  for (const poly of m) for (const [x, y] of poly[0]) { w = Math.min(w, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y); }
  return { w, s, e, n };
}

// 경계 안 무작위 점(상자 안에서 뽑아 안에 든 것만)
export function randomIn(m: Multi): LatLon {
  const b = bbox(m);
  for (let k = 0; k < 500; k++) {
    const p = { lat: b.s + Math.random() * (b.n - b.s), lon: b.w + Math.random() * (b.e - b.w) };
    if (inMulti(p, m)) return p;
  }
  const [x, y] = m[0][0][0];
  return { lat: y, lon: x };
}

// 도로 위 대기 지점 하나(없으면 경계 안 무작위 점). area를 주면 그 동 안에서, 없으면 강남구 전체에서.
export function randomSpot(z: Zone, area?: Area): LatLon {
  const pool = area ? area.spots : z.areas.flatMap((a) => a.spots);
  if (!pool.length) return randomIn(area ? area.geometry.coordinates : z.geometry.coordinates);
  const [x, y] = pool[Math.floor(Math.random() * pool.length)];
  return { lat: y, lon: x };
}

export const areaOf = (p: LatLon, z: Zone) => z.areas.find((a) => inMulti(p, a.geometry.coordinates))?.emd_cd ?? null;

// 지도용: [위도, 경도] 고리들
export const rings = (m: Multi): [number, number][][] => m.flatMap((poly) => poly.map((r) => r.map(([x, y]) => [y, x] as [number, number])));
