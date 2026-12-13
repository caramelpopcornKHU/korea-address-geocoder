"""연속지적도 필지 조회 — engine/parcel.py.

- 기대값은 지번 문자열·지목·상태뿐. 좌표는 넣지 않는다(역지오코딩 시험 점은 DB의 필지 대표점에서 읽는다).
- 실행: python -m pytest -q tests/test_parcel.py   (DB가 떠 있어야 한다. kr.parcel·kr.bjd 필요)
"""
import pytest

from engine.db import conn
from engine.model import Query
from engine.normalize import normalize
from engine.parcel import ParcelStore, lot_text

# 무작위 표본에서 고른, 주소DB에 지번이 없는(건물 없는) 땅
LAND = [
    ("전남광주통합특별시 나주시 노안면 영평리 560", "논"),
    ("전남광주통합특별시 나주시 노안면 영평리 563-10", "목장용지"),
    ("전남광주통합특별시 나주시 노안면 영평리 563-11", "도로"),
]


def test_lot_text():
    assert lot_text("경기도", "용인시 처인구", "원삼면", "사암리", True, 12, 3) == "경기도 용인시 처인구 원삼면 사암리 산12-3"
    assert lot_text("세종특별자치시", "", "반곡동", "", False, 7, 0) == "세종특별자치시 반곡동 7"


@pytest.mark.parametrize("text, jimok", LAND)
def test_lookup_land(text, jimok):
    *_, emd, ri, num = text.split()
    bon, _, bu = num.partition("-")
    with conn().cursor() as cur:
        r = ParcelStore(cur).lookup(normalize(text), [emd], ri, False, int(bon), int(bu or 0))
    assert r.status == "ok" and r.level == "PARCEL" and r.mgmt_no is None
    assert r.parcel.lot == text and r.parcel.jimok == jimok


def test_lookup_wrong_region_is_none():
    # 지역이 맞지 않으면 다른 곳 필지로 답하지 않는다
    with conn().cursor() as cur:
        assert ParcelStore(cur).lookup(Query("", "", sido="서울특별시"), ["노안면"], "영평리", False, 560, 0) is None


def test_lookup_missing_lot_is_none():
    with conn().cursor() as cur:
        assert ParcelStore(cur).lookup(Query("", ""), ["노안면"], "영평리", False, 9999, 99) is None


@pytest.mark.parametrize("text, _", LAND)
def test_at_returns_containing_parcel(text, _):
    with conn().cursor() as cur:
        cur.execute("SELECT p.pnu, ST_X(p.pt), ST_Y(p.pt) FROM kr.parcel p JOIN kr.bjd b USING (bjd_cd) "
                    "WHERE b.ri_nm = '영평리' AND b.emd_nm = '노안면' AND NOT p.san AND p.jb_bon = %s AND p.jb_bu = %s",
                    (int(text.split()[-1].partition("-")[0]), int(text.split()[-1].partition("-")[2] or 0)))
        pnu, x, y = cur.fetchone()
        hit = ParcelStore(cur).at(x, y, 5179)
    assert hit.pnu == pnu and hit.lot == text
