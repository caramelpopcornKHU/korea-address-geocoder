"""찾기 단계. Geocoder가 아래 순서로 단계를 시도하고, 처음으로 답(Found)을 낸 단계에서 멈춘다.

  1 RoadMatcher      도로명주소 정확히
  2 LotMatcher       지번(리 지번 또는 동 지번) 정확히
  3 RoadTypoMatcher  도로명 모양인데 정확히 없으면 도로 이름 오타로 (지번 모양이 아닐 때만, 여기서 끝)
  4 ParcelMatcher    지번 모양인데 주소DB에 없으면 연속지적도 필지로 (지번 모양일 때, 여기서 끝)
  5 BareMatcher      '로·동'이 빠진 '이름 번호'
  6 NameMatcher      건물·단지 이름 (마지막 단계라 항상 답을 낸다)

단계마다 후보를 입력의 시도·시군구로 좁힌다(Search.narrow). 좁혀서 0개가 되면 그 단계는 못 찾은 것으로 보고
다음 단계로 간다. 다른 지역의 주소로 확정하지 않기 위해서다.
"""
from dataclasses import dataclass

from engine.model import DongLot, GeocodeResult, Hit, LotHit, Query, RoadAddr
from engine.names import DONG_PREFIX, brand_variants, digits_explained, front_only, name_key, strip_unit
from engine.parcel import ParcelStore
from engine.parse import BARE, DONG_LOT, RI_LOT, ROAD
from engine.region import leading_emd
from engine.repo import AddressRepository, admin_dong_map, building_name_index, road_name_index
from engine.fuzzy import split_road

ROAD_T = 0.4        # 도로명 오타 유사도 기준. dev에서 0.3과 0.4가 같은 성적이라 더 엄격한 0.4
NAME_T = 0.5        # 건물명 오타 유사도 기준. dev에서 0.4와 0.5가 같은 성적이라 더 엄격한 0.5
NAME_MARGIN = 0.1   # 건물명 오타 후보 중 1등과 점수 차가 이보다 작은 후보는 모두 1등권으로 본다


class Search:
    """한 번의 찾기에서 단계들이 함께 쓰는 것: 입력, 입력에서 읽은 주소, DB 조회기, 지역으로 걸러진 기록."""

    def __init__(self, query: Query, repo: AddressRepository, parcels: ParcelStore):
        self.query = query
        self.body = query.body
        self.repo = repo
        self.parcels = parcels
        self.road = ROAD.parse(self.body)
        self.ri = RI_LOT.parse(self.body)
        self.dong = None if self.ri else DONG_LOT.parse(self.body)   # 리 지번으로 읽히면 동 지번은 보지 않는다
        self.region_dropped = False   # 후보가 있었는데 입력 지역과 안 맞아 모두 빠진 적이 있나

    @property
    def lot(self):
        """지번 모양으로 읽혔으면 그 지번 (리 지번 우선)."""
        return self.ri or self.dong

    @property
    def admin_flags(self) -> tuple[str, ...]:
        """동 이름이 법정동이 아니라 행정동이면 ADMIN_DONG (예: 역삼1동)."""
        return ("ADMIN_DONG",) if self.dong and self.dong.dong in admin_dong_map() else ()

    def narrow(self, hits: list) -> list:
        """후보를 입력의 시도·시군구로 거른다. 본문 맨 앞에 읍·면·동을 썼으면 그것으로 한 번 더 좁힌다
        (그때 다 빠지면 좁히기 전으로 둔다). 입력에 지역이 없으면 그대로."""
        emd = leading_emd(self.body)
        if not hits or not (self.query.has_region() or emd):
            return hits
        regions = self.repo.regions_of([h.mgmt_no for h in hits])
        ok = {m for m, sido, sgg, _ in regions if self.query.in_region(sido, sgg)}
        out = [h for h in hits if h.mgmt_no in ok]
        if emd and len(out) > 1:
            same = {m for m, _, _, e in regions if e == emd}
            out = [h for h in out if h.mgmt_no in same] or out
        if not out:
            self.region_dropped = True
        return out


@dataclass
class Found:
    """단계 하나가 낸 답. level·flags·reason_code는 Geocoder가 마지막에 한 곳에서 정리한다."""
    result: GeocodeResult
    level: str | None = None
    flags: tuple[str, ...] = ()
    detail: bool = False            # 번호 뒤의 상세(층·호·건물명)를 쓰지 않고 넘겼나
    reason_code: str | None = None


def not_found(reason: str | None = None, reason_code: str | None = None) -> Found:
    return Found(GeocodeResult("not_found", reason=reason), reason_code=reason_code)


# ---------------------------------------------------------------- 단계들이 함께 쓰는 찾기
def find_road(s: Search, addr: RoadAddr) -> tuple[list[Hit], bool]:
    """도로명 정확 조회 → (후보, 지하 주소로 찾았나).
    입력에 '지하'가 없고 그 번호의 지상 주소가 없으면 같은 도로·번호의 지하 주소로 찾는다
    (대전역 = 중앙로 지하 218, 삼성역 = 테헤란로 지하 538). 지상 주소가 있으면 입력대로 지상으로 답한다
    (카카오·행안부 주소API·브이월드도 같다, 207곳 확인)."""
    hits = s.narrow(s.repo.road(addr))
    if hits or addr.ug:
        return hits, False
    hits = s.narrow(s.repo.road(addr._replace(ug=1)))
    return hits, bool(hits)


def prefer_rep(hits: list[LotHit]) -> list[Hit]:
    """같은 땅(같은 법정동의 같은 지번)에 주소가 여럿이고, 그 땅을 대표지번으로 쓰는 주소가 정확히 1개면 그것을 고른다.
    나머지는 다른 곳의 시설이 이 땅을 관련지번으로 가진 것이다.
    대표가 2개 이상(한 땅에 건물 여러 채)·0개이거나 법정동이 여럿 섞이면 그대로 둔다(모호)."""
    if len(hits) > 1 and len({h.bjd_cd for h in hits}) == 1:
        reps = [h for h in hits if h.is_rep]
        if len(reps) == 1:
            hits = reps
    return [Hit(h.mgmt_no, h.no_center) for h in hits]


def find_dong_lot(repo: AddressRepository, lot: DongLot) -> list[Hit]:
    """동 지번 조회. 법정동이 아닌 행정동(역삼1동·일원본동)이면 그 행정동에 속한 법정동들에서 찾고,
    후보가 여럿이면 입력한 행정동에 있는 주소만 남긴다(다 빠지면 그대로)."""
    legal = admin_dong_map().get(lot.dong)
    if legal is None:
        return prefer_rep(repo.dong_lot(lot))
    hits = repo.admin_dong_lot(lot, legal)
    if len(hits) > 1:
        hits = [h for h in hits if h.hjd_nm == lot.dong] or hits
    return prefer_rep(hits)


def find_road_typo(repo: AddressRepository, addr: RoadAddr) -> list[Hit]:
    """도로 기본 이름만 비슷한 이름으로 바꿔 보고, 길 번호·건물번호는 정확히 맞아야 한다.
    입력한 이름이 실제로 있는 도로면 오타가 아니므로(다른 지역 주소일 뿐) 바꾸지 않는다.
    비슷한 도로 둘 이상에서 맞으면 후보가 여럿이 되어 모호로 끝난다."""
    base, gil = split_road(addr.road)
    index = road_name_index()
    if base in index.names:
        return []
    hits = []
    for _, cand in index.similar(base, ROAD_T):
        hits += repo.road(addr._replace(road=cand + gil))
    return hits


def find_by_name(repo: AddressRepository, text: str, expand) -> list[Hit]:
    """이름으로 조회. expand는 이름 키 → 찾아볼 키 목록 (정확히: [키], 브랜드 표기: brand_variants).
    입력 전체를 이름으로 먼저 찾고('역삼동 롯데캐슬 노블'처럼 동 이름이 건물명의 일부일 수 있다),
    못 찾으면 맨 앞의 동 이름을 떼어 다시 찾은 뒤 그 동으로 후보를 좁힌다."""
    if not (key := name_key(text)) or not (keys := expand(key)):
        return []
    rows = repo.by_name_keys(keys)
    if not rows and (m := DONG_PREFIX.match(text)):
        dong = m[1]
        if (key := name_key(text[m.end():])) and (keys := expand(key)):
            rows = repo.by_name_keys(keys)
            if len(rows) > 1:
                rows = [r for r in rows if r.emd_nm == dong] or rows
    return [Hit(r.mgmt_no, r.no_center) for r in dict.fromkeys(rows)]


def find_name_typo(repo: AddressRepository, text: str) -> list[Hit]:
    """건물명 오타 보정. 1등과 비슷한 점수의 후보를 모두 모으되, 아래면 확정하지 않는다.
    - 입력 이름의 숫자가 후보에 없다 (digits_explained)
    - 1등권 후보 하나라도 입력 이름의 앞부분(동네 이름 자리)만 맞는다 (front_only).
      그런 후보만 빼고 나머지로 확정하면 근거 없이 하나가 남으므로('작전유호' → '작전역') 통째로 보류한다."""
    if not (key := name_key(text)):
        return []
    cands = building_name_index().similar(key, NAME_T)
    if not cands:
        return []
    top = [k for score, k in cands if cands[0][0] - score < NAME_MARGIN]
    top = [k for k in top if digits_explained(key, k)]
    if any(front_only(key, k) for k in top):
        return []
    hits = []
    for k in top:
        hits += [Hit(r.mgmt_no, r.no_center) for r in repo.by_name_key(k)]
    return list(dict.fromkeys(hits))


# ---------------------------------------------------------------- 단계
class Matcher:
    def run(self, s: Search) -> Found | None:
        """답을 냈으면 Found, 이 단계가 다룰 입력이 아니거나 못 찾았으면 None (다음 단계로)."""
        raise NotImplementedError


class RoadMatcher(Matcher):
    def run(self, s):
        if not s.road:
            return None
        if ROAD.has_unread_number(s.body):
            return not_found("도로명 뒤 해석 못 한 숫자", "UNPARSED_TAIL")
        hits, underground = find_road(s, s.road)
        if not hits:
            return None
        return Found(GeocodeResult.from_hits(hits), "ROAD", ("UNDERGROUND",) if underground else (),
                     ROAD.has_detail(s.body))


class LotMatcher(Matcher):
    def run(self, s):
        if s.ri:
            form, flags = RI_LOT, ()
            find = lambda: prefer_rep(s.repo.ri_lot(s.ri))
        elif s.dong:
            form, flags = DONG_LOT, s.admin_flags
            find = lambda: find_dong_lot(s.repo, s.dong)
        else:
            return None
        if form.has_unread_number(s.body):
            return not_found("지번 뒤 해석 못 한 숫자", "UNPARSED_TAIL")
        hits = s.narrow(find())
        if not hits:
            return None
        return Found(GeocodeResult.from_hits(hits), "JIBUN", flags, form.has_detail(s.body))


class RoadTypoMatcher(Matcher):
    def run(self, s):
        if not s.road or s.lot:
            return None
        hits = s.narrow(find_road_typo(s.repo, s.road))
        return Found(GeocodeResult.from_hits(hits), "ROAD", ("TYPO",), ROAD.has_detail(s.body))


class ParcelMatcher(Matcher):
    """지번 모양인데 주소DB(건물이 있는 지번)에 없을 때: 연속지적도에 그 땅이 있으면 필지로 답한다.
    없으면, 도로명으로도 읽히는 입력('사거리 665-12': '사거리'는 리 이름이자 도로명)은 도로명 오타로 한 번 더 본다."""

    def run(self, s):
        if not s.lot:
            return None
        if s.ri:
            emd, ri, san, bon, bu = s.ri
            hit = s.parcels.lookup(s.query, [emd] if emd else None, ri, san, bon, bu)
            form, flags = RI_LOT, ()
        else:
            dong, san, bon, bu = s.dong
            hit = s.parcels.lookup(s.query, [dong] + admin_dong_map().get(dong, []), None, san, bon, bu)
            form, flags = DONG_LOT, s.admin_flags
        if hit:
            return Found(hit, "PARCEL", flags, form.has_detail(s.body),
                         "MULTI_REGION" if hit.status == "ambiguous" else None)
        if s.road and (hits := s.narrow(find_road_typo(s.repo, s.road))):
            return Found(GeocodeResult.from_hits(hits), "ROAD", ("TYPO",), ROAD.has_detail(s.body))
        return not_found(reason_code="REGION_MISMATCH" if s.region_dropped else "NOT_IN_DB")


class BareMatcher(Matcher):
    """'이름+로 번호'(도로명)와 '이름+동 번호'(지번)를 둘 다 찾아 합친다. 하나면 확정하고 어떻게 읽었는지 적는다.
    여럿이면 모호, 0개면 다음 단계로. 오타 보정은 하지 않는다."""

    def run(self, s):
        bare = BARE.parse(s.body)
        if not bare:
            return None
        road_hits, _ = find_road(s, RoadAddr(bare.name + "로", 0, bare.bon, bare.bu))
        lot_hits = s.narrow(find_dong_lot(s.repo, DongLot(bare.name + "동", False, bare.bon, bare.bu)))
        hits = list({h.mgmt_no: h for h in road_hits + lot_hits}.values())
        if not hits:
            return None
        result = GeocodeResult.from_hits(hits)
        if len(hits) > 1:
            return Found(result)
        how = f"{bare.name}{'로' if road_hits else '동'} {bare.number}"
        result.note = f"'로·동'이 빠진 주소를 '{how}'(으)로 읽음"
        return Found(result, "ROAD" if road_hits else "JIBUN", ("MISSING_RO",))


class NameMatcher(Matcher):
    """건물·단지 이름: 이름 뒤 동·층·호를 떼고 정확한 이름 → 브랜드 다른 표기 → 이름 오타 순서로 찾는다."""

    def run(self, s):
        name = strip_unit(s.body)
        if exact := find_by_name(s.repo, name, lambda k: [k]):
            hits, flags = s.narrow(exact), ()
        else:
            hits = s.narrow(find_by_name(s.repo, name, brand_variants))
            flags = ("BRAND",) if hits else ()
        if not hits:
            hits, flags = s.narrow(find_name_typo(s.repo, name)), ("TYPO",)
        return Found(GeocodeResult.from_hits(hits), "NAME", flags if hits else (), name != s.body)


STEPS = (RoadMatcher(), LotMatcher(), RoadTypoMatcher(), ParcelMatcher(), BareMatcher(), NameMatcher())
