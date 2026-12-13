"""건물·단지 이름 규칙. DB는 쓰지 않는다.

- name_key        : 이름 비교용 키 (소문자, 기호·공백 제거, 끝의 '아파트' 제거)
- strip_unit      : 이름 뒤의 동·층·호를 뗀다
- brand_variants  : 아파트 브랜드의 다른 표기
- digits_explained, front_only : 오타 보정 후보로 확정해도 되는지 막는 규칙
"""
import re
import unicodedata

# 입력 맨 앞의 동 이름. 이름 전체로 못 찾으면 떼어 내고 다시 찾고, 그 동으로 후보를 좁힌다
#   ('역삼동 롯데캐슬 노블'은 먼저 통째로 찾는다: 동 이름이 건물명의 일부인 경우가 있어서)
DONG_PREFIX = re.compile(r"^([가-힣]+동)\s+")

# 단지명 뒤의 상세주소: '101동 1203호', '3층', '502호'
UNIT_TAIL = re.compile(r"(?:\s+\d+\s?동)?(?:\s*\d+\s?층)?(?:\s*\d+\s?호)?\s*$")

# 같은 브랜드의 한글·영문·흔한 오기 묶음. 정확한 이름으로 못 찾았을 때만 다른 표기로 바꿔 다시 찾는다.
# 장소 별칭(POI)은 넣지 않는다. 표기는 name_key 기준(소문자, 기호 제거).
BRANDS = [
    ("래미안", "레미안", "raemian"),
    ("아이파크", "ipark"),
    ("자이", "xi"),
    ("힐스테이트", "hillstate"),
    ("푸르지오", "prugio"),
    ("e편한세상", "이편한세상"),
    ("롯데캐슬", "lottecastle"),
    ("더샵", "thesharp"),
    ("아크로", "acro"),
    ("sk뷰", "skview", "에스케이뷰"),
]

# 건물 종류 낱말. 오타 후보 판단에서 '남은 글자'로 세지 않는다.
BLDG_WORD = re.compile(r"(빌딩|타워|맨션|빌라|오피스텔|주상복합|상가|센터|프라자|플라자)+$")


def name_key(s: str) -> str:
    """'래미안 대치팰리스 아파트' → '래미안대치팰리스'"""
    s = re.sub(r"[^0-9a-z가-힣]", "", unicodedata.normalize("NFKC", s).lower())
    return re.sub(r"아파트$", "", s)


def strip_unit(body: str) -> str:
    """'은마아파트 101동 1203호' → '은마아파트'. 떼고 나서 이름이 안 남으면 그대로 둔다."""
    m = UNIT_TAIL.search(body)
    rest = body[:m.start()].strip() if m and m.group(0).strip() else body
    if not rest or re.fullmatch(r"[\d\s동층호]+", rest):
        return body
    return rest


def brand_variants(key: str) -> list[str]:
    """key 안의 브랜드 표기를 같은 묶음의 다른 표기로 바꾼 키들 (원래 키는 빼고, 정렬해서)."""
    keys = {key}
    for group in BRANDS:
        for k in list(keys):
            for b in group:
                if b in k:
                    keys |= {k.replace(b, o) for o in group if o != b}
                    break
    keys.discard(key)
    return sorted(keys)


def digits_explained(key: str, cand: str) -> bool:
    """입력 이름의 숫자 덩어리가 모두 후보 이름에 들어 있나.
    아니면 그 후보로 확정하지 않는다 (입력의 '2교'·'11출'·'4차' 같은 번호가 없는 후보는 다른 건물이다)."""
    return all(d in cand for d in re.findall(r"\d+", key))


def front_only(key: str, cand: str) -> bool:
    """후보 이름이 입력 이름의 앞부분만 차지하고, 뒤에 건물 종류 낱말이 아닌 글자가 2자 이상 남나.
    앞부분은 보통 동네 이름이라 그것만 맞는 후보는 다른 건물이다 ('칠성삼성' → '칠성').
    맞는 보정은 보통 뒷부분이 맞는다 ('철산광복현대' → '광복현대')."""
    return key.startswith(cand) and len(BLDG_WORD.sub("", key[len(cand):])) >= 2
