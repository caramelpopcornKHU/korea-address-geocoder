"""역지오코딩 테스트. 좌표는 DB에서 꺼내 엔진에 넘기기만 하고 출력하지 않는다.
(assert에는 좌표가 든 값을 넣지 않는다: 실패 메시지에 찍히기 때문)
"""
from engine.db import conn
from engine.reverse import ReverseGeocoder

reverse = ReverseGeocoder().reverse


def _one(sql):
    with conn().cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()


def test_building_center_returns_its_address():
    """중심점이 자기 건물 도형 안에 있는 건물(전국 99.5%)은 그 건물 안의 점으로 답한다."""
    x, y, mgmt_no = _one("""SELECT ST_X(b.center), ST_Y(b.center), b.mgmt_no
                            FROM kr.building b JOIN kr.bldg_shape s USING (bldg_mgmt_no)
                            WHERE b.center IS NOT NULL AND b.is_rep AND b.mgmt_no LIKE '11680%'
                              AND s.above_ground AND ST_Intersects(s.geom, b.center)
                              AND NOT EXISTS (SELECT 1 FROM kr.bldg_shape o
                                              WHERE o.above_ground AND o.bldg_mgmt_no <> s.bldg_mgmt_no
                                                AND ST_Intersects(o.geom, b.center))
                            ORDER BY b.bldg_mgmt_no LIMIT 1""")
    res = reverse(x, y, 5179)
    ok = res.status == "ok" and res.level == "BUILDING_INSIDE" and res.mgmt_no == mgmt_no and res.dist_m == 0
    assert ok


def test_point_inside_big_building_beats_closer_neighbor_center():
    """건물 안의 점인데 옆 건물 중심이 더 가까운 경우: 중심점 방식은 옆 건물로 답했지만 도형으로는 그 건물이다.
    점은 건물 도형을 1m 안으로 줄인 모양에서 이웃 건물 중심에 가장 가까운 점(강남구에서 하나 찾음)."""
    x, y, mgmt_no = _one("""
        SELECT ST_X(q), ST_Y(q), mgmt_no FROM (
          SELECT b.mgmt_no, ST_ClosestPoint(ST_Buffer(s.geom, -1), n.center) AS q, b.center AS own
          FROM kr.bldg_shape s
          JOIN kr.building b USING (bldg_mgmt_no)
          CROSS JOIN LATERAL (SELECT k.center, k.mgmt_no FROM kr.building k
                              WHERE k.center IS NOT NULL AND k.mgmt_no <> b.mgmt_no
                              ORDER BY k.center <-> b.center LIMIT 1) n
          WHERE s.above_ground AND s.is_main AND b.center IS NOT NULL AND b.mgmt_no LIKE '11680%'
            AND ST_Area(s.geom) > 2000
        ) t
        WHERE NOT ST_IsEmpty(q)
          AND ST_Distance(q, (SELECT k.center FROM kr.building k WHERE k.center IS NOT NULL AND k.mgmt_no <> t.mgmt_no
                              ORDER BY k.center <-> q LIMIT 1)) < ST_Distance(q, own)
          AND (SELECT count(*) FROM kr.bldg_shape o WHERE o.above_ground AND ST_Intersects(o.geom, q)) = 1
        ORDER BY mgmt_no LIMIT 1""")
    res = reverse(x, y, 5179)
    ok = res.status == "ok" and res.level == "BUILDING_INSIDE" and res.mgmt_no == mgmt_no
    assert ok


def test_point_outside_buildings_answers_nearest_edge():
    """어느 건물에도 들지 않는 점(건물 바깥 3m)은 가장 가까운 건물로, 경계까지 거리와 함께 답한다."""
    x, y = _one("""
        SELECT ST_X(q), ST_Y(q) FROM (
          SELECT ST_PointN(ST_ExteriorRing(ST_GeometryN(ST_Buffer(s.geom, 3), 1)), 1) AS q
          FROM kr.bldg_shape s JOIN kr.building b USING (bldg_mgmt_no)
          WHERE s.above_ground AND b.mgmt_no LIKE '11680%'
          ORDER BY s.bldg_mgmt_no LIMIT 200
        ) t
        WHERE NOT EXISTS (SELECT 1 FROM kr.bldg_shape o WHERE ST_DWithin(o.geom, q, 2.5))
        LIMIT 1""")
    res = reverse(x, y, 5179)
    ok = res.status == "ok" and res.level == "BUILDING_NEAREST" and 2.5 < res.dist_m <= 3.1
    assert ok


def test_other_region_building_answers():
    """강남구 버전에서는 '범위 밖'이던 다른 구 건물도 전국 엔진은 그 주소로 답한다."""
    x, y, mgmt_no = _one("""SELECT ST_X(center), ST_Y(center), mgmt_no FROM kr.building
                            WHERE center IS NOT NULL AND is_rep AND mgmt_no LIKE '11440%'
                            ORDER BY bldg_mgmt_no LIMIT 1""")   # 마포구
    res = reverse(x, y, 5179)
    ok = res.status == "ok" and res.mgmt_no == mgmt_no
    assert ok


def test_sea_is_not_found():
    res = reverse(130.5, 37.0, 4326)          # 동해 한가운데: 건물도 필지도 없다
    assert res.status == "not_found"
    assert "건물도, 필지도 없음" in res.reason


# ---------------------------------------------------------------- accuracy_m (점이 얼마나 불확실한가)
# 점이 자기 건물 안이고(겹친 건물이 없는 곳은 앞 테스트가 본다), 10m 안에 다른 주소의 건물 경계가 있는 강남구 건물 중심
SQL_CROWDED = """
SELECT ST_X(b.center), ST_Y(b.center), b.mgmt_no
FROM kr.building b JOIN kr.bldg_shape s USING (bldg_mgmt_no)
WHERE b.is_rep AND b.mgmt_no LIKE '11680%' AND s.above_ground AND ST_Intersects(s.geom, b.center)
  AND EXISTS (SELECT 1 FROM kr.bldg_shape o JOIN kr.building k USING (bldg_mgmt_no)
              WHERE o.above_ground AND k.mgmt_no <> b.mgmt_no AND ST_DWithin(o.geom, b.center, 10))
ORDER BY b.bldg_mgmt_no LIMIT 1"""


def test_accuracy_zero_is_unchanged():
    """accuracy_m=0(손으로 찍은 핀)은 예전 답과 똑같다."""
    x, y, _ = _one(SQL_CROWDED)
    assert reverse(x, y, 5179, accuracy_m=0).to_dict() == reverse(x, y, 5179).to_dict()


def test_accuracy_crowded_point_is_ambiguous_with_suggestion_first():
    """정확도 20m(68% 반경)인 점 주변에 주소가 여럿이면 ambiguous. 추천 1순위는 핀 답과 같고 후보 맨 앞에 온다."""
    x, y, mgmt_no = _one(SQL_CROWDED)
    res = reverse(x, y, 5179, accuracy_m=20)
    ids = [m for m, _ in res.candidates]
    assert res.status == "ambiguous" and res.mgmt_no == mgmt_no and res.level == "BUILDING_INSIDE"
    assert ids[0] == mgmt_no and len(ids) == len(set(ids)) >= 2
    assert all(d <= 20 * 1.62 for _, d in res.candidates)    # 95% 반경까지 본다


def test_accuracy_lonely_point_stays_ok():
    """95% 반경(정확도 10m × 1.62) 안에 다른 주소의 건물이 없으면 그대로 ok."""
    x, y, mgmt_no = _one("""
        SELECT ST_X(b.center), ST_Y(b.center), b.mgmt_no
        FROM kr.building b JOIN kr.bldg_shape s USING (bldg_mgmt_no)
        WHERE b.is_rep AND b.mgmt_no LIKE '11680%' AND s.above_ground AND ST_Intersects(s.geom, b.center)
          AND NOT EXISTS (SELECT 1 FROM kr.building k WHERE k.mgmt_no <> b.mgmt_no AND ST_DWithin(k.center, b.center, 40))
          AND NOT EXISTS (SELECT 1 FROM kr.bldg_shape o JOIN kr.building k USING (bldg_mgmt_no)
                          WHERE k.mgmt_no <> b.mgmt_no AND ST_DWithin(o.geom, b.center, 25))
        ORDER BY b.bldg_mgmt_no LIMIT 1""")
    res = reverse(x, y, 5179, accuracy_m=10)
    assert res.status == "ok" and res.mgmt_no == mgmt_no and not res.candidates
