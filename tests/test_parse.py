"""주소 모양 읽기(engine/parse.py)와 이름 규칙(engine/names.py). DB가 필요한 것은 normalize의 시군구 목록뿐이다."""
import pytest

from engine.names import brand_variants, digits_explained, name_key, strip_unit
from engine.normalize import normalize
from engine.parse import BARE, DONG_LOT, RANGE, RI_LOT, ROAD


def body(text):
    return normalize(text).body


# ---------------------------------------------------------------- 도로명
@pytest.mark.parametrize("text, expected", [
    ("서울특별시 강남구 테헤란로 152", ("테헤란로", 0, 152, 0)),
    ("테헤란로152", ("테헤란로", 0, 152, 0)),
    ("테헤란로　１５２", ("테헤란로", 0, 152, 0)),               # 전각 공백·숫자
    ("서울특별시강남구 테헤란로 152", ("테헤란로", 0, 152, 0)),
    ("서울 강남 도산대로1길 26-5", ("도산대로1길", 0, 26, 5)),
    ("강남대로 396", ("강남대로", 0, 396, 0)),                   # '강남'을 지역으로 떼면 안 된다
    ("선릉로 86길 28", ("선릉로86길", 0, 28, 0)),
    ("테헤란로 322번지", ("테헤란로", 0, 322, 0)),
    ("논현로95길 34, 2층 (역삼동)", ("논현로95길", 0, 34, 0)),
    ("테헤란로 지하 152", ("테헤란로", 1, 152, 0)),              # 지하 도로명주소
    ("테헤란로 152 지하1층", ("테헤란로", 0, 152, 0)),           # 지하층은 지하 주소가 아니다
    ("역삼동 737", None),                                       # 지번
])
def test_road(text, expected):
    assert ROAD.parse(body(text)) == expected


@pytest.mark.parametrize("text,expected", [                     # 길 번호·숫자가 든 도로명
    ("서울특별시 송파구 성내천로43가길 8-1", ("성내천로43가길", 0, 8, 1)),
    ("대전광역시 유성구 은구비로155번안길 71", ("은구비로155번안길", 0, 71, 0)),
    ("서울특별시 동작구 사당로2차길 49", ("사당로2차길", 0, 49, 0)),
    ("경기도 용인시 기흥구 흥덕2로75번길 9", ("흥덕2로75번길", 0, 9, 0)),
    ("부산광역시 강서구 명지오션시티8로22번길 21", ("명지오션시티8로22번길", 0, 21, 0)),
    ("충청북도 청주시 흥덕구 1순환로225번길 5", ("1순환로225번길", 0, 5, 0)),
    ("대구광역시 수성구 동대구로38안길 28", ("동대구로38안길", 0, 28, 0)),
    ("선릉로 86길 10", ("선릉로86길", 0, 10, 0)),
    ("테헤란로152", ("테헤란로", 0, 152, 0)),
    ("대구광역시 중구 종로2가 63", None),                       # 동N가 지번
    ("부산광역시 중구 보수동2가 95", None),
])
def test_road_numbered_names(text, expected):
    assert ROAD.parse(body(text)) == expected


@pytest.mark.parametrize("text,expected", [                     # 숫자·점으로 시작하거나 '거리'로 끝나는 도로명
    ("제주특별자치도 제주시 1100로 2933-20", ("1100로", 0, 2933, 20)),
    ("서울특별시 영등포구 63로 50", ("63로", 0, 50, 0)),
    ("서울특별시 강북구 4.19로8길 12", ("4.19로8길", 0, 12, 0)),
    ("경상남도 창원시 마산합포구 315대로 16-1", ("315대로", 0, 16, 1)),
    ("장곡3.1로 5", ("장곡3.1로", 0, 5, 0)),
    ("울산광역시 중구 젊음의거리 95-1", ("젊음의거리", 0, 95, 1)),
    ("시계탑거리 17 2층", ("시계탑거리", 0, 17, 0)),
    ("3·15대로 100", ("3·15대로", 0, 100, 0)),
    ("APEC로 30", ("APEC로", 0, 30, 0)),
    ("테헤란로 152", ("테헤란로", 0, 152, 0)),
    ("거리 5", None),                                           # 이름 없이 '거리'만
    ("종로2가 63", None),
])
def test_road_digits_and_street(text, expected):
    assert ROAD.parse(body(text)) == expected


@pytest.mark.parametrize("text, expected", [
    ("테헤란로 152 4", True),                                   # 152-4일 수도 있다 → 확정 금지
    ("논현로95길 12 3", True),
    ("테헤란로 152", False),
    ("테헤란로 152 1203호", False),                              # 호수
    ("테헤란로 152 강남파이낸스센터 15층", False),
    ("압구정로 지하172(신사동)", False),
    ("강남대로 492-2(논현동) 논현역", False),
])
def test_road_unread_number(text, expected):
    assert ROAD.has_unread_number(body(text)) == expected


# ---------------------------------------------------------------- 동 지번
@pytest.mark.parametrize("text, expected", [
    ("서울특별시 강남구 삼성동 152-4", ("삼성동", False, 152, 4)),
    ("역삼동 737번지", ("역삼동", False, 737, 0)),
    ("역삼동 산12-3번지", ("역삼동", True, 12, 3)),
    ("논현동 181-4 지상1층 101호", ("논현동", False, 181, 4)),
    ("역삼1동 737", ("역삼1동", False, 737, 0)),                # 행정동 (찾을 때 법정동으로 바꾼다)
    ("서울 강남구 일원본동 12-3", ("일원본동", False, 12, 3)),
    ("로뎀빌B 104동 201호", None),                             # 아파트 동은 지번이 아니다
    ("서울 강남구 청담동 84의15", ("청담동", False, 84, 15)),     # 번지 표기 변형
    ("청담동 84의 15", ("청담동", False, 84, 15)),
    ("청담동 37번지 4호", ("청담동", False, 37, 4)),
    ("강남구 수서동 450번지8호", ("수서동", False, 450, 8)),
    ("논현동 195-1호", ("논현동", False, 195, 1)),
    ("논현동 195-1번지", ("논현동", False, 195, 1)),
    ("테헤란로 152", None),
    ("서울특별시 종로구 종로2가 63", ("종로2가", False, 63, 0)),    # 동N가
    ("전북특별자치도 전주시 완산구 삼천동1가 734-1", ("삼천동1가", False, 734, 1)),
    ("서울특별시 중구 충무로1가 24-2", ("충무로1가", False, 24, 2)),
])
def test_dong_lot(text, expected):
    assert DONG_LOT.parse(body(text)) == expected


@pytest.mark.parametrize("text, expected", [
    ("청담동 37번지 4", True),             # 본번만 읽고 확정하면 오답 → 확정 금지
    ("청담동 37 4호", True),
    ("역삼동 123 4", True),
    ("청담동 37번지 4호", False),
    ("논현동 181-4 지상1층 101호", False),
    ("역삼동 123 2층", False),
    ("개포동 12 101동 1203호", False),
    ("역삼동 737", False),
    ("가좌동 476-16 102호", False),        # 부번까지 읽었으면 뒤의 '○호'는 호수
    ("가좌동 476-16 102", True),           # 호 없는 숫자는 여전히 막는다
    ("가좌동 476 102호", True),            # 본번만 읽었으면 막는다 (476-102일 수 있다)
])
def test_dong_lot_unread_number(text, expected):
    assert DONG_LOT.has_unread_number(body(text)) == expected


# ---------------------------------------------------------------- 리 지번
@pytest.mark.parametrize("text,expected", [
    ("경기도 가평군 가평읍 읍내리 111", ("가평읍", "읍내리", False, 111, 0)),
    ("읍내리 111-3", (None, "읍내리", False, 111, 3)),
    ("강원특별자치도 평창군 봉평면 창동리 산 12", ("봉평면", "창동리", True, 12, 0)),
    ("충청남도 예산군 덕산면 사동리 230번지", ("덕산면", "사동리", False, 230, 0)),
    ("역삼동 737", None),
    ("테헤란로 152", None),
])
def test_ri_lot(text, expected):
    assert RI_LOT.parse(body(text)) == expected


@pytest.mark.parametrize("text, expected", [
    ("구지면 예현리 256-1 2호", False),     # 리 지번도 부번까지 읽었으면 '○호' 허용
    ("구지면 예현리 256 2호", True),
])
def test_ri_lot_unread_number(text, expected):
    assert RI_LOT.has_unread_number(body(text)) == expected


# ---------------------------------------------------------------- 범위 표현, '로·동' 빠짐
def test_range():
    for s in ["역삼동 642-15~20", "주례동 536 외 6필지", "시흥동983-1외 2필지", "전포동 산65-3 일원", "강일동156-7일원"]:
        assert RANGE.search(s), s
    for s in ["일원동 672", "일원1동 662-4", "테헤란로 152, 101~103호"[:12], "역삼동 642-15"]:
        assert not RANGE.search(s), s            # '일원동'은 지명


def test_bare():
    assert BARE.parse("논현 123").name == "논현"
    assert BARE.parse("테헤란152").bon == 152
    assert BARE.parse("동면 소양강 304").name == "소양강"
    assert BARE.parse("단구 381 1층").bon == 381
    assert BARE.parse("논현 123-4").number == "123-4"
    for s in ["논현 123 4", "포스코센터", "논현로 123 외", "논현 123 현대빌딩", "논현로 123"]:
        assert BARE.parse(s) is None, s


# ---------------------------------------------------------------- 이름 규칙
@pytest.mark.parametrize("text, expected", [
    ("역삼동 로뎀빌B 104동 201호", "역삼동 로뎀빌B"),
    ("대치동 스톤빌리지 대치4차 101동 502호", "대치동 스톤빌리지 대치4차"),
    ("논현동 논현2628 114동 502호", "논현동 논현2628"),
    ("타워팰리스 3층", "타워팰리스"),
    ("래미안 502호", "래미안"),
    ("은마아파트", "은마아파트"),
    ("101동 1203호", "101동 1203호"),          # 이름이 하나도 안 남으면 그대로
])
def test_strip_unit(text, expected):
    assert strip_unit(text) == expected


@pytest.mark.parametrize("key, cand, expected", [
    ("강남역11출", "강남역", False),
    ("충현교회2교", "충현교회", False),
    ("스톤빌리지대치4차", "스톤빌리지대치4차", True),
    ("타워펠리스", "타워팰리스", True),
])
def test_digits_explained(key, cand, expected):
    assert digits_explained(key, cand) == expected


@pytest.mark.parametrize("text, must_include", [
    ("청담 XI 아파트", "청담자이"),
    ("삼성동센트럴 I-PARK", "삼성동센트럴아이파크"),
    ("레미안 강남힐즈", "래미안강남힐즈"),
    ("대치 LOTTE CASTLE 리베", "대치롯데캐슬리베"),
    ("청담4차 이편한세상", "청담4차e편한세상"),
])
def test_brand_variants(text, must_include):
    assert must_include in brand_variants(name_key(text))


def test_brand_variants_none_without_brand():
    assert brand_variants(name_key("타워팰리스")) == []
