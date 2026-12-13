"""주소DB(kr 스키마) 조회. 엔진의 SQL은 여기와 parcel.py에만 있다.

- AddressRepository : 한 번의 찾기 동안 커서 하나로 조회한다. 결과는 DB가 준 순서 그대로 돌려준다.
- admin_dong_map, road_name_index, building_name_index : 처음 한 번 읽어 두는 참조표
  (주소DB를 갱신하면 프로세스를 다시 시작해야 반영된다)
"""
from functools import cache

from engine.db import conn
from engine.fuzzy import TrigramIndex, split_road
from engine.model import DongLot, Hit, LotHit, NameHit, RiLot, RoadAddr

# 도로명주소 정확 조회 (같은 이름의 도로가 여러 지역에 있으면 모두)
SQL_ROAD = """
SELECT a.mgmt_no, a.center IS NULL AS no_center
FROM kr.addr a
JOIN (SELECT DISTINCT road_cd FROM kr.road WHERE road_nm = %s) r USING (road_cd)
WHERE a.ug = %s AND a.bon = %s AND a.bu = %s AND a.retired_on IS NULL
"""

# 리 지번. 읍·면을 썼으면(%s가 NULL이 아니면) 그것도 맞춘다.
# rep: 이 지번이 그 주소의 대표지번인가 (한 주소에 지번이 여럿이면 대표 하나 + 관련지번)
SQL_RI_LOT = """
SELECT j.mgmt_no, a.center IS NULL AS no_center, bool_or(j.is_rep) AS rep, j.bjd_cd
FROM kr.jibun j JOIN kr.addr a USING (mgmt_no)
WHERE j.ri_nm = %s AND j.ri_nm <> '' AND j.san = %s AND j.jb_bon = %s AND j.jb_bu = %s
  AND (%s::text IS NULL OR j.emd_nm = %s)
  AND j.retired_on IS NULL AND a.retired_on IS NULL
GROUP BY j.mgmt_no, a.center IS NULL, j.bjd_cd
"""

# 동 지번 (법정동 이름으로)
SQL_DONG_LOT = """
SELECT j.mgmt_no, a.center IS NULL AS no_center, bool_or(j.is_rep) AS rep, j.bjd_cd
FROM kr.jibun j JOIN kr.addr a USING (mgmt_no)
WHERE j.emd_nm = %s AND j.san = %s AND j.jb_bon = %s AND j.jb_bu = %s
  AND j.retired_on IS NULL AND a.retired_on IS NULL
GROUP BY j.mgmt_no, a.center IS NULL, j.bjd_cd
"""

# 동 지번 (행정동 → 그 행정동에 속한 법정동 여러 개로). 주소의 행정동 이름도 함께 가져와 좁히는 데 쓴다.
SQL_ADMIN_DONG_LOT = """
SELECT j.mgmt_no, a.center IS NULL AS no_center, a.hjd_nm, bool_or(j.is_rep) AS rep, j.bjd_cd
FROM kr.jibun j JOIN kr.addr a USING (mgmt_no)
WHERE j.emd_nm = ANY(%s) AND j.san = %s AND j.jb_bon = %s AND j.jb_bu = %s
  AND j.retired_on IS NULL AND a.retired_on IS NULL
GROUP BY j.mgmt_no, a.center IS NULL, a.hjd_nm, j.bjd_cd
"""

# 건물명 (이름 키 하나 / 여러 개). 일반 명칭으로 표시된 이름(is_generic)은 뺀다.
SQL_NAME = """
SELECT DISTINCT n.mgmt_no, a.center IS NULL AS no_center, r.emd_nm
FROM kr.bldg_name n
JOIN kr.addr a USING (mgmt_no)
JOIN kr.road r ON (r.road_cd, r.emd_seq) = (a.road_cd, a.emd_seq)
WHERE n.name_key = %s AND NOT n.is_generic AND a.retired_on IS NULL
"""
SQL_NAME_ANY = SQL_NAME.replace("n.name_key = %s", "n.name_key = ANY(%s)")

# 후보 주소들의 시도·시군구·읍면동
SQL_REGION = """
SELECT a.mgmt_no, r.sido_nm, coalesce(r.sgg_nm, ''), r.emd_nm
FROM kr.addr a JOIN kr.road r ON (r.road_cd, r.emd_seq) = (a.road_cd, a.emd_seq)
WHERE a.mgmt_no = ANY(%s)
"""

# 모호한 후보들의 성격: 대표지번이 몇 개인가, 대표지번이 없는 후보 수, 시군구가 몇 곳인가
SQL_AMBIGUITY = """
SELECT count(DISTINCT (j.bjd_cd, j.san, j.jb_bon, j.jb_bu)), count(*) FILTER (WHERE j.mgmt_no IS NULL),
       count(DISTINCT r.sido_nm || ' ' || coalesce(r.sgg_nm, ''))
FROM kr.addr a JOIN kr.road r ON (r.road_cd, r.emd_seq) = (a.road_cd, a.emd_seq)
LEFT JOIN kr.jibun j ON j.mgmt_no = a.mgmt_no AND j.is_rep AND j.retired_on IS NULL
WHERE a.mgmt_no = ANY(%s)
"""


class AddressRepository:
    def __init__(self, cur):
        self.cur = cur

    def _rows(self, sql, params):
        self.cur.execute(sql, params)
        return self.cur.fetchall()

    def road(self, addr: RoadAddr) -> list[Hit]:
        return [Hit(*r) for r in self._rows(SQL_ROAD, tuple(addr))]

    def ri_lot(self, lot: RiLot) -> list[LotHit]:
        params = (lot.ri, lot.san, lot.bon, lot.bu, lot.emd, lot.emd)
        return [LotHit(*r) for r in self._rows(SQL_RI_LOT, params)]

    def dong_lot(self, lot: DongLot) -> list[LotHit]:
        return [LotHit(*r) for r in self._rows(SQL_DONG_LOT, tuple(lot))]

    def admin_dong_lot(self, lot: DongLot, legal_dongs: list[str]) -> list[LotHit]:
        rows = self._rows(SQL_ADMIN_DONG_LOT, (legal_dongs, lot.san, lot.bon, lot.bu))
        return [LotHit(m, no_center, rep, bjd, hjd) for m, no_center, hjd, rep, bjd in rows]

    def by_name_key(self, key: str) -> list[NameHit]:
        return [NameHit(*r) for r in self._rows(SQL_NAME, (key,))]

    def by_name_keys(self, keys: list[str]) -> list[NameHit]:
        return [NameHit(*r) for r in self._rows(SQL_NAME_ANY, (keys,))]

    def regions_of(self, mgmt_nos: list[str]) -> list[tuple[str, str, str, str]]:
        """→ [(관리번호, 시도, 시군구, 읍면동)]"""
        return self._rows(SQL_REGION, (mgmt_nos,))

    def ambiguity(self, mgmt_nos: list[str]) -> tuple[int, int, int]:
        """→ (대표지번 수, 대표지번 없는 후보 수, 시군구 수)"""
        return self._rows(SQL_AMBIGUITY, (mgmt_nos,))[0]


@cache
def admin_dong_map() -> dict[str, list[str]]:
    """{행정동: [법정동…]}. 법정동과 이름이 같은 행정동은 들어 있지 않다(그 이름은 법정동으로 먼저 찾는다).
    db/04_kr_hjd.sql이 주소DB의 행정동 정보로 미리 만든 표다(즉석에서 모으면 첫 호출이 23초 걸렸다)."""
    with conn().cursor() as cur:
        cur.execute("SELECT hjd_nm, emd_nms FROM kr.hjd_map")
        return {h: sorted(e) for h, e in cur.fetchall()}


@cache
def road_name_index() -> TrigramIndex:
    """전국 도로명의 기본 이름(길 번호를 뗀 것: '논현로30길' → '논현로')."""
    with conn().cursor() as cur:
        cur.execute("SELECT DISTINCT road_nm FROM kr.road")
        return TrigramIndex({split_road(r[0])[0] for r in cur.fetchall()})


@cache
def building_name_index() -> TrigramIndex:
    """전국 건물명 키 (일반 명칭 제외)."""
    with conn().cursor() as cur:
        cur.execute("SELECT DISTINCT name_key FROM kr.bldg_name WHERE NOT is_generic AND name_key <> ''")
        return TrigramIndex([k for (k,) in cur.fetchall()])
