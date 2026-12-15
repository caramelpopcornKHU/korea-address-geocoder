"""자동차 경로: 카카오모빌리티 길찾기 API를 서버가 대신 부른다(데모 화면의 주행 장면용).

- 문서: https://developers.kakaomobility.com/guide/navi-api/directions
- 키: .env의 KAKAO_REST_API_KEY (브라우저로 보내지 않는다)
- 보내는 것: 출발·도착 두 점(경도,위도)뿐. 응답은 그대로 저장하지 않고, 같은 요청 반복을 줄이려고
  메모리에 10분만 둔다(카카오 운영정책상 사용자 경험 개선 목적의 캐시).
- 길찾기 결과(경로 선·거리·시간·요금)는 카카오의 것이다. 화면에 출처를 적는다.
"""
import os
import time
from collections import OrderedDict

import httpx

URL = "https://apis-navi.kakaomobility.com/v1/directions"
CACHE_S = 600
CACHE_N = 256
_cache: OrderedDict[tuple, tuple[float, dict]] = OrderedDict()
_client = httpx.Client(timeout=httpx.Timeout(8))


def _key(lat1, lon1, lat2, lon2) -> tuple:
    return tuple(round(v, 6) for v in (lat1, lon1, lat2, lon2))


def parse(body: dict) -> dict:
    """카카오 응답 → 화면에 필요한 것만. path는 [[위도, 경도], ...]"""
    r = (body.get("routes") or [{}])[0]
    if r.get("result_code") != 0:
        return {"status": "not_found", "reason": r.get("result_msg") or "경로 없음", "code": r.get("result_code")}
    s = r["summary"]
    path: list[list[float]] = []
    guides = []
    for sec in r.get("sections", []):
        for road in sec.get("roads", []):
            v = road.get("vertexes", [])
            for i in range(0, len(v) - 1, 2):
                p = [v[i + 1], v[i]]
                if not path or path[-1] != p:
                    path.append(p)
        for g in sec.get("guides", []):
            if g.get("type") in (100, 101, 1000):        # 출발지·목적지·경유지 표시는 빼고 회전 안내만
                continue
            guides.append({"text": g.get("guidance", ""), "name": g.get("name", ""),
                           "distance_m": g.get("distance", 0)})   # 앞 안내 지점에서 여기까지의 거리
    fare = s.get("fare") or {}
    return {"status": "ok", "distance_m": s.get("distance"), "duration_s": s.get("duration"),
            "taxi_fare": fare.get("taxi"), "toll": fare.get("toll"), "path": path, "guides": guides,
            "source": "카카오모빌리티 길찾기"}


def route(lat1: float, lon1: float, lat2: float, lon2: float) -> dict:
    key = os.environ.get("KAKAO_REST_API_KEY")
    if not key:
        return {"status": "unavailable", "reason": ".env에 KAKAO_REST_API_KEY가 없음"}
    k = _key(lat1, lon1, lat2, lon2)
    now = time.time()
    if k in _cache and now - _cache[k][0] < CACHE_S:
        _cache.move_to_end(k)
        return _cache[k][1]
    params = {"origin": f"{lon1},{lat1}", "destination": f"{lon2},{lat2}", "priority": "RECOMMEND", "summary": "false"}
    try:
        res = _client.get(URL, params=params, headers={"Authorization": f"KakaoAK {key}"})
    except httpx.HTTPError as e:
        return {"status": "unavailable", "reason": f"길찾기 서버에 닿지 못함({type(e).__name__})"}
    if res.status_code != 200:
        return {"status": "unavailable", "reason": f"길찾기 응답 {res.status_code}"}
    out = parse(res.json())
    _cache[k] = (now, out)
    while len(_cache) > CACHE_N:
        _cache.popitem(last=False)
    return out
