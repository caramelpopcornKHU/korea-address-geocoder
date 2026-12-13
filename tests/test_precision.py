"""답에 붙는 표시(level·flags·reason_code).

실행: python -m pytest -q tests/test_precision.py   (DB가 떠 있어야 한다)
- 입력은 공개 주소 문자열, 기대값은 상태·코드뿐. 좌표는 넣지 않는다.
"""
import pytest

from engine.geocoder import Geocoder

geocoder = Geocoder()

@pytest.mark.parametrize("text, status, level, flags", [
    ("서울특별시 강남구 테헤란로 152", "ok", "ROAD", []),
    ("테헤란로 152 5층", "ok", "ROAD", ["DETAIL_IGNORED"]),
    ("테헤란 152", "ok", "ROAD", ["MISSING_RO"]),
    ("서울특별시 강남구 테혜란로 152", "ok", "ROAD", ["TYPO"]),
    ("테헤란로 538", "ok", "ROAD", ["UNDERGROUND"]),
    ("역삼1동 737", "ok", "JIBUN", ["ADMIN_DONG"]),
    ("서울특별시 강남구 역삼동 642-15 외 2필지", "ok", "JIBUN", ["RANGE"]),
    ("인천광역시 서구 가좌동 30-67", "ok", "JIBUN", ["OLD_REGION"]),
    ("역삼동 737, 3층", "ok", "JIBUN", ["DETAIL_IGNORED"]),
    ("전남광주통합특별시 나주시 노안면 영평리 560", "ok", "PARCEL", []),
])
def test_answer_level_and_flags(text, status, level, flags):
    r = geocoder.geocode(text)
    assert (r.status, r.level, r.flags) == (status, level, flags)
    assert r.reason_code is None


@pytest.mark.parametrize("text, status, reason", [
    ("테헤란로 152 4", "not_found", "UNPARSED_TAIL"),
    ("역삼동 9999-99", "not_found", "NOT_IN_DB"),
    ("부산광역시 테헤란로 152", "not_found", "REGION_MISMATCH"),
    ("중앙로 1", "ambiguous", "MULTI_REGION"),
])
def test_reason_code(text, status, reason):
    r = geocoder.geocode(text)
    assert (r.status, r.reason_code) == (status, reason)
    if status == "not_found":
        assert r.level is None and r.flags == []
