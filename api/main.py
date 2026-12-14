"""전국 지오코더 API (localhost 전용).

실행 (conda geo, 프로젝트 루트):  python -m api.main
→ http://127.0.0.1:8000/geocode?q=테헤란로 152
→ http://127.0.0.1:8000/reverse?lat=37.5&lon=127.03   /   문서: http://127.0.0.1:8000/docs

내비게이션용DB 이용 조건(좌표 표시·국외 반출 금지) 때문에 127.0.0.1에만 바인딩한다.
0.0.0.0으로 바꾸거나 외부에 배포하지 않는다.
엔진은 처음 쓸 때 참조표(행정동 대응표·시군구 이름·오타 보정용 이름 목록)를 읽어 둔다.
주소DB를 갱신했으면 API를 다시 시작해야 반영된다.
"""
from fastapi import FastAPI, Query
from fastapi.responses import JSONResponse

from engine.detail import details
from engine.geocoder import Geocoder
from engine.model import BUILDING_LEVELS, GeocodeResult, ParcelInfo, ReverseResult
from engine.reverse import MAX_DIST_M, ReverseGeocoder

HOST, PORT = "127.0.0.1", 8000
MAX_CANDIDATES = 10          # 응답에 담는 후보 수 (전체 수는 candidate_count)
SCOPE = "전국 (주소DB 2026-11)"


class UTF8JSONResponse(JSONResponse):
    # charset을 밝혀 둔다. 없으면 Windows PowerShell 5.1 등 일부 클라이언트가 한글을 깨뜨린다.
    media_type = "application/json; charset=utf-8"


app = FastAPI(title="전국 지오코더 (localhost 전용)", version="0.2", default_response_class=UTF8JSONResponse)
geocoder = Geocoder()
reverse_geocoder = ReverseGeocoder()

NOTE = {
    "scope": SCOPE + ". 상세주소(동·층·호)는 찾지 않는다. 건물과 연결되지 않은 땅(빈 땅·논밭·산)의 지번은 연속지적도 필지로 답한다(level=PARCEL, 참고용).",
    "center": "대표 건물 중심점(지도 표시용), EPSG:4326, 주소정보 기본도 기준",
    "entrance": "주소(부지)의 출입구(길 안내용). 건물마다가 아니라 주소마다 1개. 전국 주소의 1.8%는 대표점과 50m 넘게 떨어짐",
    "status": "ok / no_coords(주소는 찾았지만 좌표 없음) / ambiguous(후보 여럿) / not_found",
    "level": "ROAD(도로명으로 확정) / JIBUN(지번으로 확정) / LOT(같은 지번에 건물 여러 채: status는 ambiguous, result.center는 그 지번 필지 안의 점, 건물은 후보에서 선택) / "
             "PARCEL(건물 없는 땅, 연속지적도 필지 안의 점, 참고용) / NAME(건물명으로 찾음)",
    "flags": "UNDERGROUND(지하 보정) TYPO(오타 보정) ADMIN_DONG(행정동→법정동) RANGE(지번 범위의 첫 번호) "
             "BRAND(아파트 브랜드 별칭) MISSING_RO('로·동' 빠짐) OLD_REGION(옛·여러 뜻 지역 이름) "
             "DETAIL_IGNORED(층·호 등 상세는 쓰지 않음)",
    "reason_code": "모호: SAME_LOT / MULTI_REGION / SAME_REGION, 못 찾음: UNPARSED_TAIL / NOT_IN_DB / "
                   "REGION_MISMATCH / NO_MATCH",
}

REVERSE_NOTE = {
    "scope": SCOPE + ".",
    "method": "입력 점이 들어 있는 지상 건물(도로명주소 전자지도 건물 도형)의 주소, 어느 건물에도 들지 않으면 가장 가까운 건물. "
              "주소정보 기본도 기준",
    "level": "BUILDING_INSIDE(점이 들어 있는 건물) / BUILDING_NEAREST(점이 건물 밖이라 가장 가까운 건물) / "
             f"PARCEL({MAX_DIST_M}m 안에 건물이 없을 때 점이 들어 있는 필지, 참고용)",
    "not_found": f"{MAX_DIST_M}m 안에 건물도 없고 점이 어느 필지에도 들지 않으면 답하지 않는다(바다·국외)",
    "dist_m": "입력 점 ↔ 찾은 건물 경계 거리(m). 건물 안이면 0. 도형이 없는 건물(약 0.3%)은 중심까지 거리",
}


def _parcel_json(p: ParcelInfo, with_center: bool) -> dict:
    out = {"lot_addr": p.lot, "pnu": p.pnu, "jimok": p.jimok, "area_m2": p.area_m2}
    if with_center:
        out["center"] = {"lon": p.lon, "lat": p.lat}
    return out


def geocode_response(q: str, r: GeocodeResult) -> dict:
    """엔진의 답 → 응답 JSON.
    result: 확정한 주소의 상세(좌표 포함) / 필지 답이면 그 필지 / LOT이면 그 지번 필지의 점(building은 null)
    candidates: 모호할 때 후보. 건물 후보는 주소만 보여 준다(건물 좌표는 하나로 확정했을 때만 준다)."""
    out = {"query": q, "status": r.status}
    if r.reason:
        out["reason"] = r.reason
    if r.note:
        out["interpretation"] = r.note
    if r.mgmt_no:
        out["result"] = details([r.mgmt_no]).get(r.mgmt_no)
    elif r.parcel:
        out["result"] = _parcel_json(r.parcel, with_center=True)
    elif r.lot_point:
        out["result"] = {**_parcel_json(r.lot_point, with_center=True), "building": None}
    if r.level:
        out["level"] = r.level
    if r.flags:
        out["flags"] = r.flags
    if r.reason_code:
        out["reason_code"] = r.reason_code
    if r.parcels:
        out["candidates"] = [p._asdict() for p in r.parcels[:MAX_CANDIDATES]]
        out["candidate_count"] = len(r.parcels)
    elif r.candidates:
        shown = r.candidates[:MAX_CANDIDATES]
        d = details(shown)
        out["candidates"] = [{k: d[m][k] for k in ("mgmt_no", "road_addr", "jibun_addr", "bldg_nm")}
                             for m in shown if m in d]
        out["candidate_count"] = len(r.candidates)
    out["note"] = NOTE
    return out


def reverse_response(lat: float, lon: float, r: ReverseResult) -> dict:
    """엔진의 답 → 응답 JSON. 역지오코딩은 주소가 답이라 찾은 건물·필지의 좌표는 돌려주지 않는다."""
    out = {"query": {"lat": lat, "lon": lon}, "status": r.status}
    if r.reason:
        out["reason"] = r.reason
    if r.level in BUILDING_LEVELS:
        d = details([r.mgmt_no]).get(r.mgmt_no) or {}
        out["result"] = {k: d.get(k) for k in ("mgmt_no", "road_addr", "jibun_addr", "zip", "bldg_nm")}
        out["result"] |= {"dist_m": r.dist_m, "retired": r.retired}
        out["level"] = r.level
    elif r.level == "PARCEL":
        out["level"] = "PARCEL"
        out["interpretation"] = r.note
        out["result"] = _parcel_json(r.parcel, with_center=False)
    out["note"] = REVERSE_NOTE
    return out


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/geocode")
def geocode_api(q: str = Query(..., min_length=1, max_length=200, description="주소·지번·건물명")):
    return geocode_response(q, geocoder.geocode(q))


@app.get("/reverse")
def reverse_api(lat: float = Query(..., ge=33, le=39, description="위도 (EPSG:4326)"),
                lon: float = Query(..., ge=124, le=132, description="경도 (EPSG:4326)")):
    return reverse_response(lat, lon, reverse_geocoder.reverse(lon, lat, 4326))


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
