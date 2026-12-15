"""택시 데모의 서비스 지역(kr.zone)과 구역별 빈 차 목표 대수(kr.zone_emd, db/09_kr_zone.sql).

- 경계는 화면용으로 단순화한 것(약 5m)을 GeoJSON으로 준다. localhost 화면에만 그린다.
- 대기 지점: 동별 도로 위 점(약 50m 간격). 빈 차·손님은 이 점에서만.
- 목표 대수: 동별 지상 주건물 수(수요 대신 쓰는 값)에 비례해 n대를 나눈다(최대 나머지 방식).
"""
import json
from functools import lru_cache

from engine.db import conn


def split(counts: list[int], n: int) -> list[int]:
    """n대를 counts 비율로 정수 배분(최대 나머지 방식). 합은 항상 n."""
    total = sum(counts)
    if total <= 0 or n <= 0:
        return [0] * len(counts)
    raw = [c * n / total for c in counts]
    out = [int(r) for r in raw]
    order = sorted(range(len(counts)), key=lambda i: (raw[i] - out[i], counts[i]), reverse=True)
    for i in order[: n - sum(out)]:
        out[i] += 1
    return out


@lru_cache(maxsize=4)
def _load(zone_id: str):
    with conn().cursor() as cur:
        cur.execute("SELECT name, ST_AsGeoJSON(geom_view, 6) FROM kr.zone WHERE zone_id = %s", (zone_id,))
        row = cur.fetchone()
        if row is None:
            return None
        cur.execute("""SELECT emd_cd, name, n_bldg, ST_AsGeoJSON(geom_view, 6)
                       FROM kr.zone_emd WHERE zone_id = %s ORDER BY emd_cd""", (zone_id,))
        emds = cur.fetchall()
        # 도로 위 대기 지점(db/10_kr_zone_road.sql): 동별 [경도, 위도] 목록. 테이블이 없으면 빈 목록.
        spots: dict[str, list] = {}
        cur.execute("SELECT to_regclass('kr.zone_spot') IS NOT NULL")
        if cur.fetchone()[0]:
            cur.execute("""SELECT emd_cd, json_agg(json_build_array(round(ST_X(geom_view)::numeric, 6), round(ST_Y(geom_view)::numeric, 6)))
                           FROM kr.zone_spot WHERE zone_id = %s GROUP BY emd_cd""", (zone_id,))
            spots = {c: [[float(x), float(y)] for x, y in pts] for c, pts in cur.fetchall()}
    return row[0], json.loads(row[1]), [(c, nm, nb, json.loads(g), spots.get(c, [])) for c, nm, nb, g in emds]


def zone(zone_id: str = "gangnam", cars: int = 12) -> dict | None:
    got = _load(zone_id)
    if got is None:
        return None
    name, geom, emds = got
    targets = split([nb for _, _, nb, _, _ in emds], cars)
    return {
        "zone_id": zone_id, "name": name, "cars": cars, "geometry": geom,
        "areas": [{"emd_cd": c, "name": nm, "n_bldg": nb, "target": t, "geometry": g, "spots": sp}
                  for (c, nm, nb, g, sp), t in zip(emds, targets)],
    }
