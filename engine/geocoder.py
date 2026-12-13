"""주소 → 좌표 찾기 (지오코딩).

    Geocoder().geocode("서울 강남구 테헤란로 152") → GeocodeResult

찾는 순서와 각 단계의 규칙은 matchers.py에 있다. 여기서는 단계를 차례로 시도하고,
답에 표시(level·flags·reason_code)를 한 곳에서 붙인다. 좌표는 여기서 꺼내지 않는다(detail.py).
"""
from engine.db import conn
from engine.matchers import STEPS, Found, Search
from engine.model import GeocodeResult
from engine.normalize import normalize
from engine.parcel import NOTE_LOT, ParcelStore
from engine.parse import RANGE
from engine.repo import AddressRepository


class Geocoder:
    def __init__(self, steps=STEPS):
        self.steps = steps

    def geocode(self, text: str) -> GeocodeResult:
        query = normalize(text)
        with conn().cursor() as cur:
            search = Search(query, AddressRepository(cur), ParcelStore(cur))
            for step in self.steps:
                if (found := step.run(search)) is not None:
                    break
            result = self._label(search, found)
        if RANGE.search(query.body) and result.status != "not_found":
            # 지번 범위('642-15~20', '536 외 6필지')는 첫 번호로 찾았다. 뒤의 범위는 '상세 무시'가 아니라 RANGE
            result.note = "; ".join(x for x in (result.note, "지번 범위 표현: 첫 지번으로 찾음") if x)
            result.flags = [f for f in result.flags if f != "DETAIL_IGNORED"] + ["RANGE"]
        return result

    @staticmethod
    def _label(search: Search, found: Found) -> GeocodeResult:
        """단계가 낸 답에 표시를 붙인다.
        - flags: 단계의 표시 + 지역 이름이 여러 뜻이었으면 OLD_REGION + 상세를 안 썼으면 DETAIL_IGNORED
        - 모호하면 이유를 정한다. 후보가 모두 같은 대표지번이면 LOT(같은 지번에 건물 여러 채)로 보고
          그 지번 필지의 점을 함께 준다(상태는 ambiguous 그대로). 아니면 시군구가 여럿인지로 MULTI/SAME_REGION
        - 못 찾았으면 level을 지우고 '고쳐 읽은' 표시도 지운다(의미가 없으므로). 이유가 없으면
          후보가 지역 때문에 빠졌는지로 REGION_MISMATCH / NO_MATCH"""
        result, level, reason = found.result, found.level, found.reason_code
        flags = list(found.flags)
        if search.query.alts:
            flags.append("OLD_REGION")
        if found.detail or search.query.after_comma:
            flags.append("DETAIL_IGNORED")
        if result.status == "ambiguous" and result.candidates:
            lots, no_rep, regions = search.repo.ambiguity(result.candidates)
            if lots == 1 and not no_rep:
                level, reason = "LOT", "SAME_LOT"
                if point := search.parcels.shared_lot(result.candidates):
                    result.lot_point, result.note = point, NOTE_LOT
            else:
                reason = "MULTI_REGION" if regions > 1 else "SAME_REGION"
        if result.status == "not_found":
            level = None
            flags = [f for f in flags if f in ("OLD_REGION", "DETAIL_IGNORED")]
            if reason is None:
                reason = "REGION_MISMATCH" if search.region_dropped else "NO_MATCH"
        result.flags = flags
        if level and result.level is None:          # 필지 답처럼 단계가 이미 정한 level은 그대로
            result.level = level
        if reason and not result.reason_code:
            result.reason_code = reason
        return result
