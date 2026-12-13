"""입력 앞의 지역(시도·시군구)을 읽는다.

시도 이름은 아래 표로, 시군구 이름은 주소DB에서 읽은 목록(RegionNames)으로 알아본다.
후보를 이 지역으로 좁히는 일은 matchers.Search.narrow가 한다(Query.in_region 사용).
"""
import re
from dataclasses import dataclass
from functools import cache

from engine.db import conn

# 시도 표기(정식·줄임·옛 이름) → 주소DB의 시도 이름
SIDO_NAMES = {}
for _canon, _names in {
    "서울특별시": "서울특별시 서울시 서울",
    "부산광역시": "부산광역시 부산시 부산",
    "대구광역시": "대구광역시 대구시 대구",
    "인천광역시": "인천광역시 인천시 인천",
    "대전광역시": "대전광역시 대전시 대전",
    "울산광역시": "울산광역시 울산시 울산",
    "세종특별자치시": "세종특별자치시 세종시 세종",
    "경기도": "경기도 경기",
    "강원특별자치도": "강원특별자치도 강원도 강원",
    "충청북도": "충청북도 충북",
    "충청남도": "충청남도 충남",
    "전북특별자치도": "전북특별자치도 전라북도 전북",
    "경상북도": "경상북도 경북",
    "경상남도": "경상남도 경남",
    "제주특별자치도": "제주특별자치도 제주도 제주",
    # 광주·전남 통합(2026). 시도 없이 쓴 '광주시'는 경기 광주시일 수도 있어 region_alts에서 따로 본다
    "전남광주통합특별시": "전남광주통합특별시 광주광역시 광주 전라남도 전남",
}.items():
    for _n in _names.split():
        SIDO_NAMES[_n] = _canon

# 개편으로 없어진 시군구 이름 → 새 이름 후보 (주소DB에는 새 이름만 있다)
#   인천 2026-07-01 개편: 중구·동구 → 제물포구·영종구, 서구 → 서해구·검단구
OLD_SGG = {("인천광역시", "중구"): ["제물포구", "영종구"], ("인천광역시", "동구"): ["제물포구", "영종구"],
           ("인천광역시", "서구"): ["서해구", "검단구"]}
GWANGJU_GU = {"동구", "서구", "남구", "북구", "광산구"}   # 옛 광주광역시의 구


@dataclass(frozen=True)
class RegionNames:
    """주소DB에서 읽은 시군구 이름들.

    sgg_words : 시군구 이름의 낱말 ('성남시 분당구' → 성남시, 분당구)
    city_gu   : '시'를 빼고 붙여 쓴 시+구 → [시, 구] ('천안동남구' → ['천안시', '동남구'])
    """
    sgg_words: frozenset[str]
    city_gu: dict[str, list[str]]

    @classmethod
    def from_db(cls, cur) -> "RegionNames":
        cur.execute("SELECT DISTINCT sgg_nm FROM kr.road WHERE sgg_nm IS NOT NULL")
        words = frozenset(w for (s,) in cur.fetchall() for w in s.split())
        # '○○시 ○○구' 39개. 시군구·읍면동·도로명 이름과 겹치는 것은 없다(확인함)
        cur.execute("SELECT DISTINCT sgg_nm FROM kr.road WHERE sgg_nm LIKE '%시 %구'")
        city_gu = {x[:-1] + y: [x, y] for x, y in (r[0].split() for r in cur.fetchall())}
        return cls(words, city_gu)


@cache
def default_region_names() -> RegionNames:
    """처음 한 번 DB에서 읽어 둔다 (주소DB를 갱신하면 프로세스를 다시 시작해야 반영된다)."""
    with conn().cursor() as cur:
        return RegionNames.from_db(cur)


def split_glued(tok: str, names: RegionNames) -> list[str] | None:
    """붙여 쓴 지역 낱말 하나('서울특별시강남구', '경기도성남시분당구', '성남시분당구')를
    [시도] + 시군구 낱말(최대 2개)로 남김없이 나눌 수 있을 때만 나눈다. 글자가 남으면 None.
    (도로명·읍면동 이름 가운데 이렇게 통째로 나눠지는 것은 없다 — 확인함)"""
    for s in sorted((x for x in SIDO_NAMES if tok.startswith(x)), key=len, reverse=True) + [""]:
        rest, parts = tok[len(s):], [s] if s else []
        for _ in range(2):
            m = [a for a in names.sgg_words if rest.startswith(a)]
            if not m:
                break
            a = max(m, key=len)
            parts.append(a)
            rest = rest[len(a):]
        if rest == "" and len(parts) >= 2:
            return parts
    return None


def parse_region(body: str, names: RegionNames) -> tuple[str | None, list[str], str]:
    """앞에서 시도·시군구 낱말을 읽어 떼어 낸다 → (시도, [시군구 낱말], 나머지 본문).
    '서울 강남구 테헤란로 152' → ('서울특별시', ['강남구'], '테헤란로 152')"""
    toks = body.split(" ")
    if toks and (parts := split_glued(toks[0], names)):
        toks = parts + toks[1:]
    sido, sgg, i = None, [], 0
    # 같은 시도를 두 번 써도 받는다 ('세종특별자치시 세종특별자치시 …': 상가정보 원본의 표기)
    while i < len(toks) and toks[i] in SIDO_NAMES and (sido is None or SIDO_NAMES[toks[i]] == sido):
        sido = SIDO_NAMES[toks[i]]
        i += 1
    if i < len(toks) and toks[i] in names.city_gu:
        sgg = list(names.city_gu[toks[i]])
        i += 1
    while i < len(toks) and toks[i] in names.sgg_words and len(sgg) < 2:
        sgg.append(toks[i])
        i += 1
    return sido, sgg, " ".join(toks[i:])


def region_alts(sido: str | None, sgg: list[str]) -> list[tuple[str | None, list[str]]] | None:
    """입력 지역이 여러 뜻일 때 가능한 (시도, [시군구 낱말]) 목록. 한 뜻이면 None.
    - 개편 전 이름: '인천 서구' → 서해구 또는 검단구
    - 시도 없는 '광주시': 경기 광주시 또는 옛 광주광역시. 뒤에 광주의 구 이름이 오면 옛 광주광역시"""
    if sido and sgg and (sido, sgg[0]) in OLD_SGG:
        return [(sido, [new] + sgg[1:]) for new in OLD_SGG[(sido, sgg[0])]]
    if sido is None and sgg and sgg[0] == "광주시":
        if len(sgg) > 1 and sgg[1] in GWANGJU_GU:
            return [("전남광주통합특별시", sgg[1:])]
        return [("경기도", sgg), ("전남광주통합특별시", sgg[1:])]
    return None


# 본문 맨 앞의 읍·면·동 낱말 ('역삼동 테헤란로 152'). 후보가 여럿일 때 이것으로 한 번 더 좁힌다.
LEADING_EMD = re.compile(r"^([가-힣]+\d*(?:읍|면|동))\s")


def leading_emd(body: str) -> str | None:
    return m[1] if (m := LEADING_EMD.match(body)) else None
