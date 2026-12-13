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
    x, y, mgmt_no = _one("""SELECT ST_X(center), ST_Y(center), mgmt_no FROM kr.building
                            WHERE center IS NOT NULL AND is_rep AND mgmt_no LIKE '11680%'
                            ORDER BY bldg_mgmt_no LIMIT 1""")
    res = reverse(x, y, 5179)
    ok = res.status == "ok" and res.level == "BUILDING" and res.mgmt_no == mgmt_no and res.dist_m == 0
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
