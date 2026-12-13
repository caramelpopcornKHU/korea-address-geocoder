"""브이월드 Geocoder API 2.0 (getCoord).

- 브이월드가 정제해 돌려준 주소(refined.text)를 쓴다. 좌표는 쓰지 않는다.
- 문서 조건: '실시간으로 사용, 별도 저장장치나 DB에 저장 불가' → 응답을 파일·DB에 저장하지 않는다. 일일 최대 40,000건.
- type 필수(ROAD 도로명 / PARCEL 지번). 장소명 검색은 없다.
- 키: .env의 VWORLD_API_KEY (키 발급 때 서비스 URL을 등록했으면 VWORLD_DOMAIN도)
- 문서: https://www.vworld.kr/dev/v4dv_geocoderguide2_s001.do
- 확인: python -m eval.external.vworld "테헤란로 152"   (test3 입력은 넣지 않는다)
"""
import os
import sys

import httpx

from engine.normalize import normalize
from engine.parse import DONG_LOT, ROAD
from eval.external.base import ExtAnswer, ExternalGeocoder


class Vworld(ExternalGeocoder):
    name = "브이월드"
    url = "https://api.vworld.kr/req/address"
    timeout = httpx.Timeout(10, read=40)
    retries = 2

    def _coord(self, address, typ) -> dict | None:
        """→ 응답의 response 부분 (결과 없음이면 None)."""
        params = {"service": "address", "request": "getcoord", "version": "2.0", "crs": "epsg:4326",
                  "address": address, "refine": "true", "simple": "false", "format": "json",
                  "type": typ, "key": self.env("VWORLD_API_KEY")}
        if os.environ.get("VWORLD_DOMAIN"):
            params["domain"] = os.environ["VWORLD_DOMAIN"]
        r = self.get(params)
        if r.status_code != 200:
            sys.exit(f"브이월드 HTTP {r.status_code}")
        resp = r.json()["response"]
        if resp["status"] == "ERROR":
            e = resp.get("error", {})
            sys.exit(f"브이월드 오류 {e.get('code')}: {e.get('text')}")   # 키는 담기지 않는다
        return resp if resp["status"] == "OK" else None

    @staticmethod
    def _types(text):
        """도로명으로 읽히면 ROAD 먼저, 지번으로 읽히면 PARCEL 먼저, 둘 다 아니면 ROAD → PARCEL."""
        body = normalize(text).body
        if not ROAD.parse(body) and DONG_LOT.parse(body):
            return ["PARCEL", "ROAD"]
        return ["ROAD", "PARCEL"]

    def lookup(self, text) -> ExtAnswer:
        """via: 찾은 type(ROAD·PARCEL) / none."""
        for typ in self._types(text):
            if resp := self._coord(text, typ):
                ref = resp.get("refined", {})
                return ExtAnswer(typ, ref.get("text"), ref.get("structure", {}).get("level2", ""))
        return ExtAnswer("none")

    def lot(self, text):
        """지번(PARCEL) 정제 결과의 고유번호(level4LC, 19자리) → (법정동코드, 산여부, 본번, 부번). 없으면 None.
        필지 정답 표시(label_parcel_truth)에 쓴다."""
        resp = self._coord(text, "PARCEL")
        code = (((resp or {}).get("refined") or {}).get("structure") or {}).get("level4LC") or ""
        if len(code) != 19 or not code.isdigit():
            return None
        return code[:10], code[10] == "2", int(code[11:15]), int(code[15:19])


if __name__ == "__main__":
    for q in sys.argv[1:] or ["테헤란로 152"]:
        print(q, "→", Vworld().lookup(q))
