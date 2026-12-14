"""엔진이 주고받는 값의 모양.

- Query            : 정규화한 입력 (normalize.py가 만든다)
- RoadAddr, DongLot, RiLot, BareAddr : 입력 본문에서 읽어 낸 주소 (parse.py가 만든다)
- Hit, LotHit, NameHit : 주소DB에서 찾은 주소 한 줄 (repo.py가 만든다)
- ParcelInfo, ParcelRef : 연속지적도 필지 (parcel.py가 만든다)
- GeocodeResult, ReverseResult : 엔진이 돌려주는 답
"""
from dataclasses import dataclass, field
from typing import NamedTuple


# ---------------------------------------------------------------- 입력
@dataclass(frozen=True)
class Query:
    """정규화한 입력.

    raw         : 사용자가 넣은 그대로
    body        : 앞의 시도·시군구와 쉼표 뒤를 떼어 낸 본문 (예: '테헤란로 152 5층')
    after_comma : 쉼표 뒤 글자 (예: '3층'). 찾는 데 쓰지 않고, 있으면 DETAIL_IGNORED 표시만 붙인다
    sido        : 입력에서 읽은 시도(주소DB의 정식 이름) 또는 None
    sgg         : 입력에서 읽은 시군구 낱말 (예: ['성남시', '분당구'])
    alts        : 지역 이름이 여러 뜻일 때 가능한 (시도, 시군구 낱말) 목록. 한 뜻이면 None
                  (예: 개편 전 이름 '인천 서구' → 서해구 또는 검단구)
    """
    raw: str
    body: str
    after_comma: str = ""
    sido: str | None = None
    sgg: list[str] = field(default_factory=list)
    alts: list[tuple[str | None, list[str]]] | None = None

    def has_region(self) -> bool:
        return bool(self.sido or self.sgg)

    def in_region(self, sido: str, sgg_nm: str | None) -> bool:
        """후보 주소의 시도·시군구가 입력 지역(여러 뜻이면 그중 하나)과 맞나. 입력에 지역이 없으면 항상 맞다."""
        words = set((sgg_nm or "").split())
        options = self.alts or [(self.sido, self.sgg)]
        return any((not want_sido or sido == want_sido) and set(want_sgg) <= words
                   for want_sido, want_sgg in options)


# ---------------------------------------------------------------- 입력에서 읽은 주소
class RoadAddr(NamedTuple):
    """도로명주소. '테헤란로 지하 152' → RoadAddr('테헤란로', 1, 152, 0)"""
    road: str   # 도로명. 띄어 쓴 길 번호는 붙인다 ('선릉로 86길' → '선릉로86길')
    ug: int     # 1이면 지하 주소 (주소DB 칸과 같은 0/1)
    bon: int    # 건물 본번
    bu: int     # 건물 부번 (없으면 0)


class DongLot(NamedTuple):
    """동 지번. '역삼동 산12-3' → DongLot('역삼동', True, 12, 3). 법정동·행정동·동N가 모두 받는다."""
    dong: str
    san: bool   # 산 지번인가
    bon: int
    bu: int


class RiLot(NamedTuple):
    """리 지번. '가평읍 읍내리 111' → RiLot('가평읍', '읍내리', False, 111, 0)"""
    emd: str | None   # 리 앞에 쓴 읍·면 (안 썼으면 None)
    ri: str
    san: bool
    bon: int
    bu: int


class BareAddr(NamedTuple):
    """'로'·'동'이 빠진 '이름 번호'. '논현 123-4' → BareAddr('논현', 123, 4, '123-4')"""
    name: str
    bon: int
    bu: int
    number: str   # 입력에 쓴 번호 그대로 (해석 설명 문장에 쓴다)


# ---------------------------------------------------------------- 주소DB 조회 결과
class Hit(NamedTuple):
    """주소DB에서 찾은 주소 하나."""
    mgmt_no: str      # 도로명주소 관리번호
    no_center: bool   # 대표점 좌표가 없는 주소인가


class LotHit(NamedTuple):
    """지번으로 찾은 주소 하나 (어느 주소를 고를지 판단하는 데 필요한 정보 포함)."""
    mgmt_no: str
    no_center: bool
    is_rep: bool                # 이 지번이 그 주소의 대표지번인가 (아니면 관련지번)
    bjd_cd: str                 # 그 지번의 법정동 코드
    hjd_nm: str | None = None   # 그 주소의 행정동 이름 (행정동으로 찾을 때만 채운다)


class NameHit(NamedTuple):
    """건물명으로 찾은 주소 하나."""
    mgmt_no: str
    no_center: bool
    emd_nm: str       # 그 주소의 읍면동 (입력 앞에 쓴 동 이름으로 좁힐 때 쓴다)


# ---------------------------------------------------------------- 필지
@dataclass(frozen=True)
class ParcelInfo:
    """연속지적도 필지 하나. lon·lat은 필지 안에 반드시 들어가는 대표점(EPSG:4326)이고, 역지오코딩에서는 비운다."""
    pnu: str
    lot: str        # 지번 주소 문자열 ('경기도 용인시 처인구 원삼면 사암리 산12-3')
    jimok: str      # 지목 ('대지', '논' …)
    area_m2: int
    lon: float | None = None
    lat: float | None = None

    def to_dict(self):
        d = {"pnu": self.pnu, "lot": self.lot, "jimok": self.jimok, "area_m2": self.area_m2}
        if self.lon is not None:
            d |= {"lon": self.lon, "lat": self.lat}
        return d


class ParcelRef(NamedTuple):
    """후보 필지 (같은 지번의 땅이 여러 지역에 있을 때)."""
    pnu: str
    lot: str


# ---------------------------------------------------------------- 답
@dataclass
class GeocodeResult:
    """주소 → 좌표 찾기의 답.

    status      : ok(하나로 확정) / no_coords(확정했지만 좌표 없는 주소) / ambiguous(후보 여럿) / not_found
    mgmt_no     : 확정한 주소의 관리번호 (ok·no_coords)
    candidates  : 모호할 때 후보 관리번호 (DB가 준 순서)
    level       : 무엇으로 찾았나 — ROAD / JIBUN / LOT(같은 지번에 건물 여러 채) / PARCEL(건물 없는 땅) / NAME
    flags       : 입력을 고쳐 읽은 표시 — UNDERGROUND, TYPO, ADMIN_DONG, RANGE, BRAND, MISSING_RO,
                  OLD_REGION, DETAIL_IGNORED
    reason_code : 하나로 답하지 못한 이유 — 모호: SAME_LOT / MULTI_REGION / SAME_REGION,
                  못 찾음: UNPARSED_TAIL / NOT_IN_DB / REGION_MISMATCH / NO_MATCH
    reason      : 못 찾은 이유 (사람이 읽는 문장)
    note        : 어떻게 해석했나 (사람이 읽는 문장)
    parcel      : 건물 없는 땅을 필지로 답할 때 그 필지 (level=PARCEL, status=ok)
    parcels     : 같은 지번의 땅이 여러 지역에 있을 때 후보 필지 (level=PARCEL, status=ambiguous)
    lot_point   : 같은 지번에 건물이 여러 채일 때 그 지번 필지의 점 (level=LOT, status=ambiguous)
    """
    status: str
    mgmt_no: str | None = None
    candidates: list[str] = field(default_factory=list)
    level: str | None = None
    flags: list[str] = field(default_factory=list)
    reason_code: str | None = None
    reason: str | None = None
    note: str | None = None
    parcel: ParcelInfo | None = None
    parcels: list[ParcelRef] = field(default_factory=list)
    lot_point: ParcelInfo | None = None

    @classmethod
    def from_hits(cls, hits: list[Hit]) -> "GeocodeResult":
        """찾은 주소 수에 따라: 0개 → not_found, 1개 → ok(좌표 없으면 no_coords), 여럿 → ambiguous."""
        if not hits:
            return cls("not_found")
        if len(hits) > 1:
            return cls("ambiguous", candidates=[h.mgmt_no for h in hits])
        return cls("no_coords" if hits[0].no_center else "ok", mgmt_no=hits[0].mgmt_no)

    def to_dict(self) -> dict:
        """딕셔너리로 (응답 지문 비교 eval/snapshot.py·디버그용). 비어 있는 칸은 넣지 않는다."""
        d = {"status": self.status, "mgmt_no": self.mgmt_no, "candidates": self.candidates, "flags": self.flags}
        for key in ("level", "reason_code", "reason", "note"):
            if getattr(self, key):
                d[key] = getattr(self, key)
        if self.parcel:
            d["parcel"] = self.parcel.to_dict()
        if self.parcels:
            d["parcels"] = [p._asdict() for p in self.parcels]
        if self.lot_point:
            d["lot_point"] = self.lot_point.to_dict()
        return d


# 역지오코딩에서 건물 주소로 답한 수준
BUILDING_LEVELS = ("BUILDING_INSIDE", "BUILDING_NEAREST")


@dataclass
class ReverseResult:
    """좌표 → 주소 찾기의 답.

    status  : ok / ambiguous(accuracy_m 안에 주소가 여럿: mgmt_no 등은 추천 1순위) / not_found
    level   : BUILDING_INSIDE(점이 들어 있는 건물의 주소) / BUILDING_NEAREST(점이 어느 건물에도 들지 않아 가장 가까운 건물) /
              PARCEL(주변에 건물이 없어 점이 들어 있는 필지)
    mgmt_no, bldg_mgmt_no, dist_m, retired : BUILDING_*일 때 주소 관리번호, 건물 관리번호, 건물 경계까지 거리(m, 안이면 0.
                                             도형이 없는 건물은 중심까지), 그 주소가 폐지되었나
    parcel  : PARCEL일 때 그 필지 (좌표는 비운다)
    candidates : ambiguous일 때 후보 [(관리번호, 거리 m)] — 추천 1순위가 맨 앞, 나머지는 가까운 순
    """
    status: str
    level: str | None = None
    mgmt_no: str | None = None
    bldg_mgmt_no: str | None = None
    dist_m: float | None = None
    retired: bool | None = None
    parcel: ParcelInfo | None = None
    reason: str | None = None
    note: str | None = None
    candidates: list[tuple[str, float]] = field(default_factory=list)

    def to_dict(self) -> dict:
        """딕셔너리로 (응답 지문 비교 eval/snapshot.py·디버그용). 수준에 맞는 칸만 넣는다."""
        d = {"status": self.status, "mgmt_no": self.mgmt_no, "bldg_mgmt_no": self.bldg_mgmt_no, "dist_m": self.dist_m}
        if self.level in BUILDING_LEVELS:
            d |= {"level": self.level, "retired": self.retired}
        elif self.level == "PARCEL":
            d |= {"level": "PARCEL", "parcel": self.parcel.to_dict(), "note": self.note}
        if self.reason:
            d["reason"] = self.reason
        if self.candidates:
            d["candidates"] = self.candidates
        return d
