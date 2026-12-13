"""연속지적도 필지 조회 — kr.parcel(db/06_kr_parcel.sql)과 법정동 이름표 kr.bjd(db/07_kr_bjd.sql).

필지로 답하는 세 경우
- 지오코딩, 건물 없는 땅: 지번 입력이 주소DB(건물이 있는 지번)에 없으면 그 지번의 필지로 답한다 (level=PARCEL)
- 지오코딩, 건물 여러 채: 같은 지번에 주소가 여럿이라 하나로 못 정하면 그 지번 필지의 점을 함께 준다 (level=LOT)
- 역지오코딩: 300m 안에 건물이 없으면 점이 들어 있는 필지의 지번으로 답한다

연속지적도는 측량 효력이 없는 참고용 도면이라 응답에 '참고용'을 밝힌다. 필지에는 도로명주소 관리번호가 없다.
"""
from engine.model import GeocodeResult, ParcelInfo, ParcelRef, Query

# 지번 → 필지. {where}에는 읍면동·리 조건이 들어간다(lookup이 고정된 문장 중에서 고른다).
SQL_LOT = """
SELECT p.pnu, b.sido_nm, b.sgg_nm, b.emd_nm, b.ri_nm, p.jimok, p.area_m2,
       ST_X(ST_Transform(p.pt, 4326)), ST_Y(ST_Transform(p.pt, 4326))
FROM kr.bjd b
JOIN kr.parcel p ON p.bjd_cd = b.bjd_cd AND p.san = %(san)s AND p.jb_bon = %(bon)s AND p.jb_bu = %(bu)s
WHERE {where}
"""
# 점 → 그 점이 들어 있는 필지 (경계선 위면 2개가 나올 수 있다)
SQL_AT = """
SELECT p.pnu, b.sido_nm, b.sgg_nm, b.emd_nm, b.ri_nm, p.jimok, p.area_m2, p.san, p.jb_bon, p.jb_bu
FROM kr.parcel p JOIN kr.bjd b USING (bjd_cd)
WHERE ST_Intersects(p.geom, ST_Transform(ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), %(srid)s), 5179))
LIMIT 2
"""
# 후보 주소들이 함께 쓰는 대표지번의 필지
SQL_SHARED = """
SELECT DISTINCT p.pnu, b.sido_nm, b.sgg_nm, b.emd_nm, b.ri_nm, p.jimok, p.area_m2,
       ST_X(ST_Transform(p.pt, 4326)), ST_Y(ST_Transform(p.pt, 4326)), j.san, j.jb_bon, j.jb_bu
FROM kr.jibun j
JOIN kr.parcel p ON (p.bjd_cd, p.san, p.jb_bon, p.jb_bu) = (j.bjd_cd, j.san, j.jb_bon, j.jb_bu)
JOIN kr.bjd b ON b.bjd_cd = p.bjd_cd
WHERE j.mgmt_no = ANY(%s) AND j.is_rep AND j.retired_on IS NULL
LIMIT 2
"""

NOTE = "필지 수준(참고용): 건물이 없는 땅이라 연속지적도 필지 안의 한 점으로 답함. 측량 효력 없음, 입구 아님"
NOTE_AT = "필지 수준(참고용): 주변 300m 안에 건물이 없어, 점이 들어 있는 연속지적도 필지의 지번으로 답함. 측량 효력 없음"
NOTE_LOT = ("건물 미확정(LOT): 같은 지번에 도로명주소가 여러 개라 어느 건물인지 정하지 않음. "
            "좌표는 그 지번 필지 안의 한 점(연속지적도, 참고용, 입구 아님). 건물은 후보 목록에서 고르세요")

# 지목 코드(한 글자) → 이름
JIMOK = {"대": "대지", "전": "밭", "답": "논", "임": "임야", "도": "도로", "차": "주차장", "잡": "잡종지",
         "구": "구거", "천": "하천", "공": "공원", "유": "유지", "장": "공장용지", "학": "학교용지",
         "과": "과수원", "목": "목장용지", "창": "창고용지", "주": "주유소용지", "철": "철도용지",
         "제": "제방", "종": "종교용지", "사": "사적지", "묘": "묘지", "체": "체육용지", "원": "유원지",
         "수": "양어장", "광": "광천지", "염": "염전"}


def lot_text(sido, sgg, emd, ri, san, bon, bu) -> str:
    """('경기도', '용인시 처인구', '원삼면', '사암리', True, 12, 3) → '경기도 용인시 처인구 원삼면 사암리 산12-3'"""
    num = f"{'산' if san else ''}{bon}" + (f"-{bu}" if bu else "")
    return " ".join(x for x in (sido, sgg, emd, ri, num) if x)


class ParcelStore:
    def __init__(self, cur):
        self.cur = cur

    def lookup(self, query: Query, emds: list[str] | None, ri: str | None,
               san: bool, bon: int, bu: int) -> GeocodeResult | None:
        """지번의 필지를 찾아 입력 지역으로 거른다. 없으면 None.
        emds: 읍면동 이름들(행정동이면 그 법정동들까지), ri: 리 이름(동 지번이면 None).
        1필지면 그 필지로 답하고(ok), 여러 지역에 있으면 후보 필지를 준다(ambiguous)."""
        args = {"san": san, "bon": bon, "bu": bu, "emds": emds, "ri": ri}
        if ri:
            where = "b.ri_nm = %(ri)s" + (" AND b.emd_nm = ANY(%(emds)s)" if emds else "")
        else:
            where = "b.emd_nm = ANY(%(emds)s)"
        self.cur.execute(SQL_LOT.format(where=where), args)
        rows = [r for r in self.cur.fetchall() if query.in_region(r[1], r[2])]
        if not rows:
            return None
        if len(rows) > 1:
            return GeocodeResult("ambiguous", level="PARCEL",
                                 parcels=[ParcelRef(r[0], lot_text(*r[1:5], san, bon, bu)) for r in rows],
                                 reason="같은 지번의 땅이 여러 지역에 있음(시·군·구를 넣으면 좁혀짐)")
        pnu, sido, sgg, emd, ri_nm, jimok, area, lon, lat = rows[0]
        return GeocodeResult("ok", level="PARCEL", note=NOTE,
                             parcel=ParcelInfo(pnu, lot_text(sido, sgg, emd, ri_nm, san, bon, bu),
                                               JIMOK.get(jimok, jimok), round(area), lon, lat))

    def shared_lot(self, mgmt_nos: list[str]) -> ParcelInfo | None:
        """후보 주소들이 함께 쓰는 대표지번의 필지. 필지가 없거나 하나로 안 정해지면 None."""
        self.cur.execute(SQL_SHARED, (list(mgmt_nos),))
        rows = self.cur.fetchall()
        if len(rows) != 1:
            return None
        pnu, sido, sgg, emd, ri, jimok, area, lon, lat, san, bon, bu = rows[0]
        return ParcelInfo(pnu, lot_text(sido, sgg, emd, ri, san, bon, bu), JIMOK.get(jimok, jimok), round(area), lon, lat)

    def at(self, x: float, y: float, srid: int = 4326) -> ParcelInfo | None:
        """점이 들어 있는 필지 (좌표는 비운다). 어느 필지에도 안 들거나(바다 등) 경계선 위면 None."""
        self.cur.execute(SQL_AT, {"x": x, "y": y, "srid": srid})
        rows = self.cur.fetchall()
        if len(rows) != 1:
            return None
        pnu, sido, sgg, emd, ri, jimok, area, san, bon, bu = rows[0]
        return ParcelInfo(pnu, lot_text(sido, sgg, emd, ri, san, bon, bu), JIMOK.get(jimok, jimok), round(area))
