"""전국 지오코더 API (localhost 전용).

실행 (conda geo, 프로젝트 루트):  python -m api.main
→ http://127.0.0.1:8000/geocode?q=테헤란로 152
→ http://127.0.0.1:8000/reverse?lat=37.5&lon=127.03&accuracy_m=20
→ http://127.0.0.1:8000/address/{관리번호}
→ http://127.0.0.1:8000/app/   (택시 호출 데모 화면)   /   문서: http://127.0.0.1:8000/docs

내비게이션용DB 이용 조건(좌표 표시·국외 반출 금지) 때문에 127.0.0.1에만 바인딩한다.
0.0.0.0으로 바꾸거나 외부에 배포하지 않는다.
엔진은 처음 쓸 때 참조표(행정동 대응표·시군구 이름·오타 보정용 이름 목록)를 읽어 둔다.
주소DB를 갱신했으면 API를 다시 시작해야 반영된다.
"""
import os
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from engine.detail import FRONT_M, details, label
from engine.geocoder import Geocoder
from engine.model import BUILDING_LEVELS, GeocodeResult, ParcelInfo, ReverseResult
from engine.reverse import MAX_ACCURACY_M, MAX_DIST_M, ReverseGeocoder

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
    "accuracy_m": f"입력 점의 정확도(m, 0~{MAX_ACCURACY_M}). 휴대폰·브라우저가 준 값(68% 반경)을 그대로 넣는다. "
                  "엔진이 95% 반경(1.62배)으로 넓혀 본다. 0(기본)은 손으로 찍은 핀",
    "status": "ok(하나로 답함) / ambiguous(accuracy_m 안에 주소가 여럿: suggestion이 추천 1순위, candidates는 후보) / not_found",
    "label": f"화면에 띄울 이름표. 건물명 또는 '도로명 건물번호'. 점이 건물 밖이면 {FRONT_M}m까지 '앞', 그보다 멀면 '근처'",
    "region": "법정동 코드(10자리)와 이름(대표 지번 기준), 행정동 이름(참고, 자주 바뀜)",
}
ADDRESS_NOTE = {
    "scope": SCOPE + ". 관리번호(26자리)로 주소 하나의 상세를 준다(택시 승차 지점 등).",
    "center": NOTE["center"], "entrance": NOTE["entrance"], "region": REVERSE_NOTE["region"],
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
        out["result"] = _public(details([r.mgmt_no]).get(r.mgmt_no))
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


def _public(d: dict | None) -> dict | None:
    """지오코딩 응답의 상세: 역지오코딩용 칸(이름표 바탕·지역)은 뺀다(지오코딩 응답은 그대로 둔다)."""
    return None if d is None else {k: v for k, v in d.items() if k not in ("short", "region")}


def _reverse_item(d: dict, level: str, dist_m: float) -> dict:
    out = {k: d.get(k) for k in ("mgmt_no", "road_addr", "jibun_addr", "zip", "bldg_nm")}
    return out | {"label": label(d, level, dist_m), "dist_m": dist_m}


def reverse_response(lat: float, lon: float, r: ReverseResult, accuracy_m: float = 0) -> dict:
    """엔진의 답 → 응답 JSON. 역지오코딩은 주소가 답이라 찾은 건물·필지의 좌표는 돌려주지 않는다.
    ambiguous면 result 대신 suggestion(추천 1순위)과 candidates(후보, 가까운 순)를 준다."""
    out = {"query": {"lat": lat, "lon": lon, "accuracy_m": accuracy_m}, "status": r.status}
    if r.reason:
        out["reason"] = r.reason
    if r.level in BUILDING_LEVELS:
        shown = [m for m, _ in r.candidates[:MAX_CANDIDATES]] or [r.mgmt_no]
        d = details(shown)
        top = d.get(r.mgmt_no) or {}
        best = _reverse_item(top, r.level, r.dist_m) | {"retired": r.retired, "region": top.get("region")}
        out["suggestion" if r.status == "ambiguous" else "result"] = best
        out["level"] = r.level
        if r.status == "ambiguous":
            out["candidates"] = [_reverse_item(d[m], "BUILDING_INSIDE" if dist == 0 else "BUILDING_NEAREST", dist)
                                 for m, dist in r.candidates[:MAX_CANDIDATES] if m in d]
            out["candidate_count"] = len(r.candidates)
    elif r.level == "PARCEL":
        out["level"] = "PARCEL"
        out["interpretation"] = r.note
        out["result"] = _parcel_json(r.parcel, with_center=False) | {"label": f"{r.parcel.lot} 부근"}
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
                lon: float = Query(..., ge=124, le=132, description="경도 (EPSG:4326)"),
                accuracy_m: float = Query(0, ge=0, le=MAX_ACCURACY_M, description="점의 불확실 반지름(m). 0이면 손으로 찍은 핀")):
    return reverse_response(lat, lon, reverse_geocoder.reverse(lon, lat, 4326, accuracy_m), accuracy_m)


@app.get("/address/{mgmt_no}")
def address_api(mgmt_no: str):
    """관리번호 → 주소 상세(대표점·출입구 좌표, 지역). 역지오코딩으로 고른 주소의 승차 지점을 받을 때 쓴다."""
    d = details([mgmt_no]).get(mgmt_no)
    if d is None:
        raise HTTPException(404, "그런 관리번호의 주소가 없음")
    out = {k: v for k, v in d.items() if k != "short"} | {"label": d["short"]}
    return {"query": mgmt_no, "status": "ok", "result": out, "note": ADDRESS_NOTE}


@app.get("/app-config")
def app_config():
    """데모 화면 설정. 브이월드 배경지도 키는 .env에서 읽어 넘긴다(코드·GitHub에 넣지 않으려고).
    지도 타일 키는 원래 브라우저가 들고 타일을 부르는 방식이라 화면에서는 보인다. localhost 전용."""
    return {"vworld_key": os.environ.get("VWORLD_API_KEY") or None, "max_accuracy_m": MAX_ACCURACY_M}


@app.get("/route")
def route_api(from_lat: float = Query(..., ge=33, le=39), from_lon: float = Query(..., ge=124, le=132),
              to_lat: float = Query(..., ge=33, le=39), to_lon: float = Query(..., ge=124, le=132)):
    """데모 화면용 자동차 경로(카카오모빌리티 길찾기를 서버가 대신 부름). 우리 엔진의 답이 아니다.
    status: ok(경로 선·거리·시간·택시 요금·회전 안내) / not_found(카카오가 경로 없음, 예: 너무 가까움) / unavailable(키 없음·연결 실패)"""
    from api.route import route
    return route(from_lat, from_lon, to_lat, to_lon)


@app.get("/zone")
def zone_api(zone_id: str = "gangnam", cars: int = Query(12, ge=1, le=100)):
    """데모 서비스 지역(지금은 강남구)의 경계와 구역(법정동)별 빈 차 목표 대수.
    목표 대수는 동별 지상 주건물 수에 비례(수요 데이터 대신). 경계는 약 5m 단순화, localhost 화면 전용."""
    from api.zone import zone
    z = zone(zone_id, cars)
    if z is None:
        raise HTTPException(404, "그런 서비스 지역이 없음")
    return z


# 택시 호출 데모 화면 (api/static). API 경로들 뒤에 붙인다.
app.mount("/app", StaticFiles(directory=Path(__file__).parent / "static", html=True), name="app")


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host=HOST, port=PORT)
