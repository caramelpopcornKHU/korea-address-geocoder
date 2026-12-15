"""API 테스트. 좌표 값은 출력하지 않는다 — 범위 안에 있는지 여부(bool)만 검사한다.
(assert에 좌표가 든 식을 직접 쓰지 않는다: 실패 메시지에 값이 찍히기 때문)
"""
import pytest
from fastapi.testclient import TestClient

from api.main import app
from engine.db import conn

client = TestClient(app)


def in_gangnam(pt):
    return pt is not None and 127.01 <= pt["lon"] <= 127.14 and 37.45 <= pt["lat"] <= 37.54


def test_ok_road():
    r = client.get("/geocode", params={"q": "서울특별시 강남구 테헤란로 152, 3층"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    res = body["result"]
    assert res["mgmt_no"] == "1168010100107370000023659"
    assert res["road_addr"] == "서울특별시 강남구 테헤란로 152"
    assert res["jibun_addr"] == "서울특별시 강남구 역삼동 737"
    center_ok = in_gangnam(res["center"])
    entr_ok = res["entrance"] is None or in_gangnam(res["entrance"])
    assert center_ok
    assert entr_ok


def test_ambiguous_has_no_coords():
    body = client.get("/geocode", params={"q": "현대아파트"}).json()
    assert body["status"] == "ambiguous"
    assert body["candidate_count"] > 1
    assert "result" not in body
    no_coord_keys = all("center" not in c and "entrance" not in c for c in body["candidates"])
    assert no_coord_keys


def test_other_region_answers():
    """강남구 버전에서는 '범위 밖'이던 주소도 전국 엔진은 답한다."""
    body = client.get("/geocode", params={"q": "서울특별시 서초구 강남대로 373"}).json()
    assert body["status"] == "ok"
    assert body["level"] == "ROAD"
    assert body["result"]["road_addr"] == "서울특별시 서초구 강남대로 373"


def test_empty_query_rejected():
    assert client.get("/geocode", params={"q": ""}).status_code == 422


def _lonlat(sql):
    """DB에서 점 하나를 4326으로 꺼낸다(출력하지 않음)."""
    with conn().cursor() as cur:
        cur.execute(sql)
        return cur.fetchone()


def test_reverse_ok_returns_address_without_coords():
    lon, lat, mgmt_no = _lonlat("""SELECT ST_X(ST_Transform(center, 4326)), ST_Y(ST_Transform(center, 4326)), mgmt_no
                                   FROM kr.addr WHERE center IS NOT NULL AND retired_on IS NULL
                                     AND mgmt_no LIKE '11680%%' ORDER BY mgmt_no LIMIT 1""")
    r = client.get("/reverse", params={"lat": lat, "lon": lon})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    res = body["result"]
    same_addr = res["mgmt_no"] == mgmt_no
    assert same_addr
    assert res["road_addr"].startswith("서울특별시 강남구 ")
    assert res["dist_m"] < 1
    assert res["retired"] is False
    no_coord_keys = "center" not in res and "entrance" not in res
    assert no_coord_keys


def test_reverse_other_region_answers():
    lon, lat = _lonlat("""SELECT ST_X(ST_Transform(center, 4326)), ST_Y(ST_Transform(center, 4326))
                          FROM kr.addr WHERE center IS NOT NULL AND retired_on IS NULL
                            AND mgmt_no LIKE '11440%%' ORDER BY mgmt_no LIMIT 1""")   # 마포구
    body = client.get("/reverse", params={"lat": lat, "lon": lon}).json()
    assert body["status"] == "ok"
    assert body["level"] in ("BUILDING_INSIDE", "BUILDING_NEAREST")
    assert body["result"]["road_addr"].startswith("서울특별시 마포구 ")


def test_reverse_sea_not_found():
    body = client.get("/reverse", params={"lat": 37.0, "lon": 130.5}).json()   # 동해 한가운데
    assert body["status"] == "not_found"
    assert "result" not in body


def test_reverse_rejects_out_of_korea():
    assert client.get("/reverse", params={"lat": 51.5, "lon": -0.1}).status_code == 422


def test_no_coords_address():
    """대표 건물에 좌표가 없는 주소 하나를 DB에서 골라 'no_coords'와 빈 좌표를 확인한다."""
    with conn().cursor() as cur:
        cur.execute("""SELECT concat_ws(' ', r.sido_nm, nullif(r.sgg_nm, '')), r.road_nm, a.ug, a.bon, a.bu
                       FROM kr.addr a JOIN kr.road r ON (r.road_cd, r.emd_seq) = (a.road_cd, a.emd_seq)
                       WHERE a.center IS NULL AND a.retired_on IS NULL LIMIT 1""")
        row = cur.fetchone()
    if row is None:
        pytest.skip("좌표 없는 주소 없음")
    region, road, ug, bon, bu = row
    q = f"{region} {road} {'지하 ' if ug else ''}{bon}{f'-{bu}' if bu else ''}"
    body = client.get("/geocode", params={"q": q}).json()
    assert body["status"] == "no_coords"
    center_empty = body["result"]["center"] is None
    assert center_empty


def test_same_lot_gives_lot_point():
    """같은 지번에 건물 여러 채 → 상태는 모호, result에 그 지번 필지 점(건물 미확정), 후보 목록."""
    b = client.get("/geocode", params={"q": "서울특별시 강남구 일원동621"}).json()
    assert b["status"] == "ambiguous" and b["level"] == "LOT" and b["reason_code"] == "SAME_LOT"
    assert b["result"]["center"] and b["result"]["building"] is None
    assert b["result"]["lot_addr"].endswith("일원동 621")
    assert b["candidate_count"] >= 2 and all("center" not in c for c in b["candidates"])


def test_multi_region_has_no_point():
    b = client.get("/geocode", params={"q": "중앙로 1"}).json()
    assert b["status"] == "ambiguous" and b["reason_code"] == "MULTI_REGION" and not b.get("result")


def test_reverse_accuracy_gives_suggestion_and_candidates():
    """현재 위치처럼 불확실한 점: 추천 1순위(suggestion)와 후보(candidates)를 이름표와 함께 주고, 좌표는 주지 않는다."""
    lon, lat = _lonlat("""
        SELECT ST_X(ST_Transform(b.center, 4326)), ST_Y(ST_Transform(b.center, 4326))
        FROM kr.building b JOIN kr.bldg_shape s USING (bldg_mgmt_no)
        WHERE b.is_rep AND b.mgmt_no LIKE '11680%%' AND s.above_ground AND ST_Intersects(s.geom, b.center)
          AND EXISTS (SELECT 1 FROM kr.bldg_shape o JOIN kr.building k USING (bldg_mgmt_no)
                      WHERE o.above_ground AND k.mgmt_no <> b.mgmt_no AND ST_DWithin(o.geom, b.center, 10))
        ORDER BY b.bldg_mgmt_no LIMIT 1""")
    body = client.get("/reverse", params={"lat": lat, "lon": lon, "accuracy_m": 20}).json()
    assert body["status"] == "ambiguous" and "result" not in body
    sug, cands = body["suggestion"], body["candidates"]
    assert sug["label"] and len(sug["region"]["bjd_cd"]) == 10 and sug["region"]["sgg"] == "강남구"
    assert cands[0]["mgmt_no"] == sug["mgmt_no"] and body["candidate_count"] >= 2
    no_coords = all("center" not in c and "entrance" not in c and c["label"] for c in [sug, *cands])
    assert no_coords


def test_reverse_accuracy_out_of_range_rejected():
    assert client.get("/reverse", params={"lat": 37.5, "lon": 127.03, "accuracy_m": 500}).status_code == 422


def test_address_gives_entrance_and_region():
    (mgmt_no,) = _lonlat("""SELECT mgmt_no FROM kr.addr WHERE entr IS NOT NULL AND retired_on IS NULL
                            AND mgmt_no LIKE '11680%%' ORDER BY mgmt_no LIMIT 1""")
    body = client.get(f"/address/{mgmt_no}").json()
    res = body["result"]
    has = res["mgmt_no"] == mgmt_no and res["entrance"] is not None and res["label"] and res["region"]["bjd_cd"]
    assert has


def test_address_unknown_is_404():
    assert client.get("/address/0000000000000000000000000").status_code == 404


def test_demo_page_is_served():
    """택시 호출 데모 화면과 그 설정이 뜬다(키 값은 확인하지 않는다)."""
    page = client.get("/app/")
    assert page.status_code == 200 and "택시 호출 데모" in page.text
    # React 빌드 결과(web/ → npm run build → api/static/assets)가 들어 있어야 화면이 뜬다
    import re
    js = re.search(r'src="/app/(assets/[^"]+\.js)"', page.text)
    assert js and client.get(f"/app/{js.group(1)}").status_code == 200
    cfg = client.get("/app-config").json()
    assert set(cfg) == {"vworld_key", "max_accuracy_m"}


def test_route_parses_kakao_shape_without_network(monkeypatch):
    """/route: 카카오 응답 모양을 화면용으로 줄인다(네트워크 없이, 가짜 응답으로)."""
    from api import route as r
    body = {"routes": [{"result_code": 0, "summary": {"distance": 300, "duration": 60, "fare": {"taxi": 4800, "toll": 0}},
            "sections": [{"roads": [{"vertexes": [127.0, 37.0, 127.001, 37.0]}, {"vertexes": [127.001, 37.0, 127.001, 37.001]}],
                          "guides": [{"type": 100, "guidance": "출발지", "distance": 0},
                                     {"type": 2, "guidance": "우회전", "name": "", "distance": 90},
                                     {"type": 101, "guidance": "목적지", "distance": 110}]}]}]}
    out = r.parse(body)
    assert out["status"] == "ok" and out["distance_m"] == 300 and out["taxi_fare"] == 4800
    assert out["path"] == [[37.0, 127.0], [37.0, 127.001], [37.001, 127.001]]      # 이음매 점은 한 번만
    assert [g["text"] for g in out["guides"]] == ["우회전"]
    assert r.parse({"routes": [{"result_code": 104, "result_msg": "출발지와 도착지가 5 m 이내"}]})["status"] == "not_found"
    monkeypatch.delenv("KAKAO_REST_API_KEY", raising=False)
    assert client.get("/route", params={"from_lat": 37.5, "from_lon": 127.0, "to_lat": 37.51, "to_lon": 127.01}).json()["status"] == "unavailable"
    assert client.get("/route", params={"from_lat": 10, "from_lon": 127.0, "to_lat": 37.51, "to_lon": 127.01}).status_code == 422


def test_zone_split_and_api():
    """/zone: 강남구 경계와 법정동별 목표 대수(합 = 차 대수). 좌표는 보지 않고 모양만 확인."""
    from api.zone import split
    assert split([5, 3, 2], 10) == [5, 3, 2]
    assert sum(split([4936, 4455, 190, 280], 12)) == 12
    assert split([0, 0], 3) == [0, 0]
    z = client.get("/zone").json()
    assert z["name"] == "강남구" and z["geometry"]["type"] == "MultiPolygon"
    assert len(z["areas"]) == 14 and sum(a["target"] for a in z["areas"]) == 12
    top = max(z["areas"], key=lambda a: a["n_bldg"])
    assert top["name"] == "역삼동" and top["target"] >= 2
    # 도로 위 대기 지점: 동마다 있고, 모두 경위도 범위 안(좌표 값 자체는 보지 않음)
    assert all(len(a["spots"]) > 0 for a in z["areas"])
    assert all(len(p) == 2 and 124 < p[0] < 132 and 33 < p[1] < 39 for a in z["areas"] for p in a["spots"])
    assert client.get("/zone", params={"zone_id": "nowhere"}).status_code == 404
