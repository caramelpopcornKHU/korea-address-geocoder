"""지역(시도·시군구) 읽기 — engine/region.py, Query.in_region. 시군구 목록은 시험용으로 바꿔 넣어 DB 없이 돈다."""
import pytest

from engine.model import Query
from engine.region import SIDO_NAMES, RegionNames, parse_region, region_alts


@pytest.mark.parametrize("name,canon", [
    ("서울", "서울특별시"), ("서울시", "서울특별시"), ("강원도", "강원특별자치도"), ("전라북도", "전북특별자치도"),
    ("전북", "전북특별자치도"), ("광주광역시", "전남광주통합특별시"), ("전남", "전남광주통합특별시"), ("경기", "경기도"),
])
def test_sido_names(name, canon):
    assert SIDO_NAMES[name] == canon


def test_glued_region():
    """붙여 쓴 시도·시군구를 나눠 읽는다. 남김없이 나눠지지 않으면 손대지 않는다."""
    names = RegionNames(frozenset({"강남구", "성남시", "분당구", "중구"}), {"성남분당구": ["성남시", "분당구"]})
    assert parse_region("서울특별시강남구 테헤란로 152", names) == ("서울특별시", ["강남구"], "테헤란로 152")
    assert parse_region("서울강남구 테헤란로 152", names) == ("서울특별시", ["강남구"], "테헤란로 152")
    assert parse_region("경기도성남시분당구 판교역로 166", names) == ("경기도", ["성남시", "분당구"], "판교역로 166")
    assert parse_region("성남시분당구 판교역로 166", names) == (None, ["성남시", "분당구"], "판교역로 166")
    assert parse_region("강남대로 94", names) == (None, [], "강남대로 94")
    assert parse_region("중구로 5", names) == (None, [], "중구로 5")
    assert parse_region("강원특별자치도 춘천시 중앙로 69", names)[0] == "강원특별자치도"


def test_city_gu_without_si():
    """'시'를 빼고 붙여 쓴 시+구('천안동남구', '용인기흥구')를 [시, 구]로 읽는다."""
    names = RegionNames(frozenset({"천안시", "동남구", "용인시", "기흥구"}),
                        {"천안동남구": ["천안시", "동남구"], "용인기흥구": ["용인시", "기흥구"]})
    assert parse_region("천안동남구 재동 12", names) == (None, ["천안시", "동남구"], "재동 12")
    assert parse_region("경기도 용인기흥구 보정동 1", names) == ("경기도", ["용인시", "기흥구"], "보정동 1")
    assert parse_region("용인시 기흥구 보정동 1", names) == (None, ["용인시", "기흥구"], "보정동 1")
    assert parse_region("동남로 5", names) == (None, [], "동남로 5")


def test_region_alts_old_incheon_and_gwangju():
    """인천 개편 전 구 이름(2026-07-01)과 시도 없이 쓴 '광주시'는 여러 뜻이다."""
    assert region_alts("인천광역시", ["서구"]) == [("인천광역시", ["서해구"]), ("인천광역시", ["검단구"])]
    assert region_alts("인천광역시", ["중구"]) == [("인천광역시", ["제물포구"]), ("인천광역시", ["영종구"])]
    assert region_alts("대구광역시", ["서구"]) is None           # 다른 시도의 같은 이름은 그대로
    assert region_alts(None, ["광주시", "북구"]) == [("전남광주통합특별시", ["북구"])]
    assert region_alts(None, ["광주시"]) == [("경기도", ["광주시"]), ("전남광주통합특별시", [])]


def test_in_region():
    old_seogu = Query("", "", sido="인천광역시", sgg=["서구"], alts=region_alts("인천광역시", ["서구"]))
    assert old_seogu.in_region("인천광역시", "서해구") and not old_seogu.in_region("대구광역시", "서구")
    assert Query("", "", sido="대구광역시", sgg=["서구"]).in_region("대구광역시", "서구")
    assert Query("", "").in_region("부산광역시", "해운대구")     # 입력에 지역이 없으면 어디든 맞다
