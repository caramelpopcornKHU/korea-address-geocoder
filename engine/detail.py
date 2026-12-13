"""응답용 상세: 관리번호 → 도로명주소, 대표 지번주소, 좌표(EPSG:4326).

찾기(geocoder·matchers·repo)는 주소의 좌표를 읽지 않는다. 주소 좌표는 여기서만 꺼낸다(필지 좌표는 parcel.py).
좌표는 주소정보 기본도(내비게이션용DB) 기준이다. 이 값은 localhost 응답으로만 내보낸다.
"""
from engine.db import conn

SQL_DETAIL = """
SELECT a.mgmt_no, concat_ws(' ', r.sido_nm, nullif(r.sgg_nm, '')) || ' ' AS prefix,   -- 세종은 시군구 없음
       r.road_nm, a.ug, a.bon, a.bu, a.zip, a.bldg_nm_sgg,
       j.emd_nm, j.san, j.jb_bon, j.jb_bu,
       ST_Y(ST_Transform(a.center, 4326)), ST_X(ST_Transform(a.center, 4326)),
       ST_Y(ST_Transform(a.entr,   4326)), ST_X(ST_Transform(a.entr,   4326))
FROM kr.addr a
JOIN kr.road r ON (r.road_cd, r.emd_seq) = (a.road_cd, a.emd_seq)
LEFT JOIN kr.jibun j ON j.mgmt_no = a.mgmt_no AND j.is_rep AND j.retired_on IS NULL
WHERE a.mgmt_no = ANY(%s)
"""


def _num(bon, bu):
    return f"{bon}-{bu}" if bu else f"{bon}"


def _pt(lat, lon):
    return None if lat is None else {"lat": round(lat, 7), "lon": round(lon, 7)}


def details(mgmt_nos):
    """{관리번호: 상세} — 폐지 여부와 관계없이 조회한다(엔진이 이미 걸렀다)."""
    if not mgmt_nos:
        return {}
    with conn().cursor() as cur:
        cur.execute(SQL_DETAIL, (list(mgmt_nos),))
        rows = cur.fetchall()
    out = {}
    for (mg, prefix, road, ug, bon, bu, zip_, bname, emd, san, jbon, jbu, clat, clon, elat, elon) in rows:
        out[mg] = {
            "mgmt_no": mg,
            "road_addr": f"{prefix}{road} {'지하 ' if ug else ''}{_num(bon, bu)}",
            "jibun_addr": f"{prefix}{emd} {'산 ' if san else ''}{_num(jbon, jbu)}" if emd else None,
            "zip": zip_,
            "bldg_nm": bname or None,
            "center": _pt(clat, clon),     # 대표 건물 중심점
            "entrance": _pt(elat, elon),   # 주소(부지)의 출입구
        }
    return out
