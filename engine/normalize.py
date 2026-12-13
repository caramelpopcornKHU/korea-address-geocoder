"""입력 정규화: 글자 모양을 고르고, 쉼표 뒤를 떼고, 앞의 시도·시군구를 읽어 Query로 만든다."""
import re
import unicodedata

from engine.model import Query
from engine.region import RegionNames, default_region_names, parse_region, region_alts

# 여러 가지 줄표·빼기표 → '-' ('84‐15', '84－15', '84−15')
DASH = re.compile(r"[‐-―−﹣－]")


def normalize(text: str, names: RegionNames | None = None) -> Query:
    """'서울특별시 강남구 테헤란로 152, 3층' → Query(body='테헤란로 152', after_comma='3층', sido='서울특별시', sgg=['강남구'])
    names: 시군구 이름 목록 (시험에서 바꿔 넣을 때만. 보통은 주소DB에서 읽은 것)"""
    s = unicodedata.normalize("NFKC", text)      # 전각 글자를 반각으로 ('１５２' → '152', '～' → '~')
    s = DASH.sub("-", s)
    s = re.sub(r"\s+", " ", s).strip()           # 공백·탭 여러 개를 공백 하나로
    body, _, after = s.partition(",")            # 쉼표 뒤(보통 층·호)는 찾는 데 쓰지 않는다
    sido, sgg, body = parse_region(body.strip(), names or default_region_names())
    return Query(raw=text, body=body, after_comma=after.strip(), sido=sido, sgg=sgg, alts=region_alts(sido, sgg))
