"""외부가 돌려준 주소 문자열 → 우리 주소DB의 관리번호·필지.

외부 좌표는 쓰지 않는다. 주소 글자를 우리 후보 주소와 맞춰 보고, 안 맞으면 그 주소를 우리 엔진으로 찾는다.
"""
import re

from engine.db import conn
from engine.detail import details
from engine.geocoder import Geocoder

_geocoder = Geocoder()

# 시도 표기가 갈리는 곳: '전라북도'·'전북특별자치도'는 같은 곳
SIDO_KEY = {"전라북도": "전북", "전북특별자치도": "전북", "전라남도": "전남", "경상북도": "경북", "경상남도": "경남",
            "충청북도": "충북", "충청남도": "충남", "강원도": "강원", "강원특별자치도": "강원"}


def key(addr):
    """주소 비교용 열쇠. 괄호를 빼고, 시도는 앞 두 글자(카카오 '대구' = 우리 '대구광역시')로 맞춘다.
    시도를 버리면 대구 중구와 울산 중구가 같아지므로 버리지 않는다.
    마지막 번호 뒤(네이버가 붙이는 건물 이름)와 읍·면(외부는 도로명 주소에도 넣고 우리는 뺀다)은 뗀다."""
    if not addr:
        return None
    a = re.sub(r"\(.*?\)", "", addr).split()
    nums = [i for i, t in enumerate(a) if re.fullmatch(r"\d+(?:-\d+)?", t)]
    if nums:
        a = a[:nums[-1] + 1]
    sido = SIDO_KEY.get(a[0], a[0][:2])
    return sido + "".join(t for t in a[1:] if not re.fullmatch(r"[가-힣]+(?:읍|면)", t))


def candidate_keys(mgmt_nos) -> dict:
    """우리 후보 관리번호 → {도로명 열쇠, 지번 열쇠}."""
    d = details(mgmt_nos)
    return {m: {key(d[m]["road_addr"]), key(d[m].get("jibun_addr"))} for m in mgmt_nos if m in d}


def _by_key(addr, cand_keys):
    k = key(addr)
    hits = [m for m, ks in cand_keys.items() if k and k in ks]
    return hits[0] if len(hits) == 1 else None


def match_one(addr, cand_keys, lot) -> str | None:
    """외부 주소 → 우리 관리번호 하나. 후보 주소와 글자로 맞으면 그것.
    안 맞으면 그 주소를 우리 엔진으로 찾아 후보·정답 지번(lot) 안에서 하나로 좁혀지면 그것,
    전부 정답 지번 안이면 'LOT'(같은 지번의 여러 건물 중 하나를 특정하지 않음)."""
    if not addr:
        return None
    if hit := _by_key(addr, cand_keys):
        return hit
    res = _geocoder.geocode(addr)
    found = set(res.candidates) or ({res.mgmt_no} if res.mgmt_no else set())
    found &= set(cand_keys) | lot
    if len(found) == 1:
        return found.pop()
    if found and found <= lot:
        return "LOT"
    return None


def match_set(addr, cand_keys) -> set | None:
    """외부 주소 → 우리 관리번호 집합 (후보와 글자로 맞으면 그것, 아니면 우리 엔진의 답 또는 후보 전부)."""
    if not addr:
        return None
    if hit := _by_key(addr, cand_keys):
        return {hit}
    res = _geocoder.geocode(addr)
    if res.mgmt_no:
        return {res.mgmt_no}
    return set(res.candidates)


def bldg_to_mgmt(bldg_mgmt_no) -> str | None:
    """건물관리번호(주소API의 bdMgtSn) → 주소 관리번호 (대표 건물이면 같은 값)."""
    with conn().cursor() as cur:
        cur.execute("SELECT mgmt_no FROM kr.building WHERE bldg_mgmt_no = %s", (bldg_mgmt_no,))
        row = cur.fetchone()
    return row[0] if row else None


SQL_REP_PNU = """SELECT bjd_cd || CASE WHEN san THEN '2' ELSE '1' END || lpad(jb_bon::text, 4, '0') || lpad(jb_bu::text, 4, '0')
FROM kr.jibun WHERE mgmt_no = %s AND is_rep AND retired_on IS NULL"""


def pnu_of(addr) -> str | None:
    """외부 주소 → 그 땅의 고유번호(PNU). 필지로 읽히면 그 필지, 건물 주소면 그 건물의 대표지번."""
    if not addr:
        return None
    res = _geocoder.geocode(addr)
    if res.parcel:
        return res.parcel.pnu
    if res.mgmt_no:
        with conn().cursor() as cur:
            cur.execute(SQL_REP_PNU, (res.mgmt_no,))
            row = cur.fetchone()
        return row[0] if row else None
    return None
