"""좌표 → 주소 찾기 (역지오코딩).

    ReverseGeocoder().reverse(127.03, 37.50) → ReverseResult

답하는 순서:
1. 점이 들어 있는 지상 건물 도형(도로명주소 전자지도, kr.bldg_shape) → level BUILDING_INSIDE, 거리 0.
   여러 개면 주건물 먼저, 그다음 작은 도형 먼저(큰 도형 안에 든 작은 건물을 고르기 위해).
2. 없으면(도로·마당·빈 땅) 가장 가까운 지상 건물 도형의 경계 → level BUILDING_NEAREST, 경계까지 거리.
   지상 도형이 없는 건물(도형이 없는 0.3%와 지하·공중 건물)은 중심점으로만 잡히므로, 가장 가까운 중심점이
   그런 건물이면 그 중심점 거리와도 비교해 더 가까운 쪽으로 답한다.
3. 그 거리가 300m보다 멀면 점이 들어 있는 연속지적도 필지의 지번(PARCEL), 필지도 없으면(바다·국외) 답하지 않는다.

왜 도형인가: 가장 가까운 '중심점'으로 답하면, 큰 건물 가장자리의 점이 옆 작은 건물 중심에 더 가까워 옆 건물로 답한다.
점을 10m 옮기면 정답률이 67%, 20m면 33%로 떨어졌다(test3 dev). 전자지도 도형은 우리 건물 좌표와 같은 기본도에서
나와(기존 중심점의 99.52%가 자기 도형 안) 기준이 맞는다.
필지를 먼저 보지 않는 이유: 연속지적도 경계는 기본도와 몇 m씩 어긋나, 필지를 먼저 쓰게 했더니 모든 거리에서 나빠졌다.
지하·공중 건물은 지상 건물·도로와 겹치므로 도형으로는 보지 않고 중심점으로만 비교한다
(도형에서 통째로 뺐더니 지하 건물 안의 점이 14m 떨어진 지상 건물로 답한 경우가 있었다).
"""
from engine.db import conn
from engine.model import ReverseResult
from engine.parcel import NOTE_AT, ParcelStore

# 가장 가까운 건물이 이보다 멀면 '건물이 없는 곳'(강·산·바다)으로 본다.
# 근거: 건물 분포 안의 무작위 점 2,000개에서 가장 가까운 건물 중심까지 거리가 최대 268m였다(강남 실측).
# 도형 경계까지 거리는 중심까지 거리보다 짧으므로 같은 기준을 쓰면 건물 쪽 답이 조금 늘어난다.
MAX_DIST_M = 300

# 도형 후보를 가까운 순으로 몇 개 볼지. 점이 든 도형이 여러 개(지상 건물 겹침)일 때 고르려고 여유를 둔다.
SHAPE_CANDIDATES = 10

POINT = "ST_Transform(ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), %(srid)s), 5179)"

# 1·2단계: 가까운 지상 건물 도형 → 주소가 있는 것만 → 점이 든 것(주건물·작은 것 먼저), 없으면 가장 가까운 것.
# 후보는 공간 인덱스(<->, 도형까지 실제 거리 순)로 먼저 뽑고 나서 주소를 붙인다(붙이고 나서 뽑으면 인덱스를 못 쓴다).
SQL_SHAPE = f"""
WITH p AS (SELECT {POINT} AS g),
cand AS (
  SELECT s.bldg_mgmt_no, s.is_main, ST_Area(s.geom) AS area, ST_Distance(s.geom, p.g) AS dist
  FROM kr.bldg_shape s, p
  WHERE s.above_ground
  ORDER BY s.geom <-> p.g
  LIMIT {SHAPE_CANDIDATES}
)
SELECT b.mgmt_no, a.retired_on IS NOT NULL, c.bldg_mgmt_no, c.dist
FROM cand c
JOIN kr.building b USING (bldg_mgmt_no)
JOIN kr.addr a ON a.mgmt_no = b.mgmt_no
ORDER BY c.dist > 0, c.dist, NOT c.is_main, c.area
LIMIT 1
"""

# 2단계 보충: 가장 가까운 건물 중심점. 그 건물에 지상 도형이 없을 때(도형 없음·지하·공중)만 도형 답과 비교한다.
SQL_CENTER = f"""
SELECT b.mgmt_no, a.retired_on IS NOT NULL, b.bldg_mgmt_no,
       ST_Distance(b.center, {POINT}),
       EXISTS (SELECT 1 FROM kr.bldg_shape s WHERE s.bldg_mgmt_no = b.bldg_mgmt_no AND s.above_ground)
FROM kr.building b JOIN kr.addr a USING (mgmt_no)
WHERE b.center IS NOT NULL
ORDER BY b.center <-> {POINT}
LIMIT 1
"""


class ReverseGeocoder:
    def reverse(self, x: float, y: float, srid: int = 4326) -> ReverseResult:
        """x·y: 경도·위도(srid 4326) 또는 그 좌표계의 x·y."""
        args = {"x": x, "y": y, "srid": srid}
        with conn().cursor() as cur:
            cur.execute(SQL_SHAPE, args)
            best = cur.fetchone()                     # (mgmt_no, retired, bldg_mgmt_no, dist) 또는 None
            if best is not None and best[3] == 0:
                return self._building("BUILDING_INSIDE", best)
            cur.execute(SQL_CENTER, args)
            center = cur.fetchone()
            if center is not None and not center[4] and (best is None or center[3] < best[3]):
                best = center[:4]
            if best is None or best[3] > MAX_DIST_M:
                if parcel := ParcelStore(cur).at(x, y, srid):
                    return ReverseResult("ok", level="PARCEL", parcel=parcel, note=NOTE_AT)
                return ReverseResult("not_found", reason=f"주변 {MAX_DIST_M}m 안에 건물도, 필지도 없음(바다 등)")
        return self._building("BUILDING_NEAREST", best)

    @staticmethod
    def _building(level, row) -> ReverseResult:
        mgmt_no, retired, bldg_mgmt_no, dist = row
        return ReverseResult("ok", level=level, mgmt_no=mgmt_no, bldg_mgmt_no=bldg_mgmt_no,
                             dist_m=round(dist, 1), retired=retired)
