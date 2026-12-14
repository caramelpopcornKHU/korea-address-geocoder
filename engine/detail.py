"""응답용 상세: 관리번호 → 도로명주소, 대표 지번주소, 지역(법정동·행정동), 좌표(EPSG:4326), 이름표.

찾기(geocoder·matchers·repo)는 주소의 좌표를 읽지 않는다. 주소 좌표는 여기서만 꺼낸다(필지 좌표는 parcel.py).
좌표는 주소정보 기본도(내비게이션용DB) 기준이다. 이 값은 localhost 응답으로만 내보낸다.
"""
from engine.db import conn

SQL_DETAIL = """
SELECT a.mgmt_no, concat_ws(' ', r.sido_nm, nullif(r.sgg_nm, '')) || ' ' AS prefix,   -- 세종은 시군구 없음
       r.road_nm, a.ug, a.bon, a.bu, a.zip, a.bldg_nm_sgg,
       j.emd_nm, j.san, j.jb_bon, j.jb_bu,
       ST_Y(ST_Transform(a.center, 4326)), ST_X(ST_Transform(a.center, 4326)),
       ST_Y(ST_Transform(a.entr,   4326)), ST_X(ST_Transform(a.entr,   4326)),
       j.bjd_cd, j.sido_nm, j.sgg_nm, j.ri_nm, a.hjd_nm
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
    for (mg, prefix, road, ug, bon, bu, zip_, bname, emd, san, jbon, jbu, clat, clon, elat, elon,
         bjd_cd, sido, sgg, ri, hjd) in rows:
        out[mg] = {
            "mgmt_no": mg,
            "road_addr": f"{prefix}{road} {'지하 ' if ug else ''}{_num(bon, bu)}",
            "jibun_addr": f"{prefix}{emd} {'산 ' if san else ''}{_num(jbon, jbu)}" if emd else None,
            "zip": zip_,
            "bldg_nm": bname or None,
            "center": _pt(clat, clon),     # 대표 건물 중심점
            "entrance": _pt(elat, elon),   # 주소(부지)의 출입구
            "short": bname or f"{road} {'지하 ' if ug else ''}{_num(bon, bu)}",   # 이름표의 바탕
            # 법정동은 대표 지번의 것(주소의 법적 단위, 잘 안 바뀜). 행정동은 참고(인구에 따라 자주 바뀜). 코드는 아직 법정동만.
            "region": {"bjd_cd": bjd_cd, "sido": sido, "sgg": sgg or None, "emd": emd, "ri": ri or None,
                       "hjd_nm": hjd} if bjd_cd else None,
        }
    return out


# 건물 밖 점에서 '○○ 앞'으로 부를 거리 상한(m). 이보다 멀면 '○○ 근처'. 30m는 대략 길 하나 건너편까지.
FRONT_M = 30


def label(d: dict, level: str, dist_m: float | None) -> str:
    """화면에 바로 띄울 짧은 이름표. 건물명이 있으면 건물명, 없으면 '도로명 건물번호'.
    점이 건물 안이면 그대로, 밖이면 거리에 따라 '앞'·'근처'를 붙인다."""
    if level == "BUILDING_INSIDE" or not dist_m:
        return d["short"]
    return f"{d['short']} {'앞' if dist_m <= FRONT_M else '근처'}"
