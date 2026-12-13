"""좌표 → 주소 찾기 (역지오코딩).

    ReverseGeocoder().reverse(127.03, 37.50) → ReverseResult

입력 점에서 가장 가까운 건물(전국 건물 중심점)의 주소로 답한다. 가장 가까운 건물이 300m보다 멀면
점이 들어 있는 연속지적도 필지의 지번으로 답하고, 필지도 없으면(바다·국외) 답하지 않는다.

필지를 먼저 보지 않는 이유: 건물 위치(주소 기본도)와 연속지적도 경계가 어긋나 점이 이웃 필지에 들어가는
경우가 많다. 필지를 먼저 쓰게 해 보았더니 dev 0m 정답률이 98.4%에서 95.4%로 떨어져 되돌렸다.
"""
from engine.db import conn
from engine.model import ReverseResult
from engine.parcel import NOTE_AT, ParcelStore

# 가장 가까운 건물이 이보다 멀면 '건물이 없는 곳'(강·산·바다)으로 본다.
# 근거: 건물 분포 안의 무작위 점 2,000개에서 가장 가까운 건물까지 거리가 최대 268m였다(강남 실측).
MAX_DIST_M = 300

SQL_NEAREST = """
SELECT b.mgmt_no, a.retired_on IS NOT NULL, b.bldg_mgmt_no,
       ST_Distance(b.center, ST_Transform(ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), %(srid)s), 5179))
FROM kr.building b JOIN kr.addr a USING (mgmt_no)
WHERE b.center IS NOT NULL
ORDER BY b.center <-> ST_Transform(ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), %(srid)s), 5179)
LIMIT 1
"""


class ReverseGeocoder:
    def reverse(self, x: float, y: float, srid: int = 4326) -> ReverseResult:
        """x·y: 경도·위도(srid 4326) 또는 그 좌표계의 x·y."""
        with conn().cursor() as cur:
            cur.execute(SQL_NEAREST, {"x": x, "y": y, "srid": srid})
            row = cur.fetchone()
            if row is None or row[3] > MAX_DIST_M:
                if parcel := ParcelStore(cur).at(x, y, srid):
                    return ReverseResult("ok", level="PARCEL", parcel=parcel, note=NOTE_AT)
                return ReverseResult("not_found", reason=f"주변 {MAX_DIST_M}m 안에 건물도, 필지도 없음(바다 등)")
        mgmt_no, retired, bldg_mgmt_no, dist = row
        return ReverseResult("ok", level="BUILDING", mgmt_no=mgmt_no, bldg_mgmt_no=bldg_mgmt_no,
                             dist_m=round(dist, 1), retired=retired)
