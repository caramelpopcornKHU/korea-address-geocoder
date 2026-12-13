"""카카오 로컬 API: 주소 검색 → 없으면 키워드(장소명) 검색.

- 키: .env의 KAKAO_REST_API_KEY
- 문서: https://developers.kakao.com/docs/ko/local/dev-guide
- 확인: python -m eval.external.kakao "테헤란로 152"   (test3 입력은 넣지 않는다)
"""
import sys
from typing import NamedTuple

from eval.external.base import ExtAnswer, ExternalGeocoder

BASE = "https://dapi.kakao.com/v2/local/search"


class KakaoAddress(NamedTuple):
    """주소 검색 1순위."""
    addr: str               # 도로명주소(없으면 지번주소) 문자열
    sgg: str
    has_road: bool          # 도로명주소가 있나 (없으면 건물 없는 땅의 지번일 가능성)
    lot: tuple | None       # (법정동코드, 산여부, 본번, 부번)


class Kakao(ExternalGeocoder):
    name = "카카오"

    def headers(self):
        return {"Authorization": f"KakaoAK {self.env('KAKAO_REST_API_KEY')}"}

    def _search(self, kind, query, size=1) -> list:
        r = self.get({"query": query, "size": size}, url=f"{BASE}/{kind}.json")
        if r.status_code != 200:
            sys.exit(f"카카오 응답 {r.status_code}: {r.text}")      # 거절 이유가 본문에 있다(키는 들어 있지 않다)
        return r.json()["documents"]

    def search_address(self, text) -> KakaoAddress | None:
        docs = self._search("address", text)
        if not docs:
            return None
        d = docs[0]
        road, jibun = d.get("road_address"), d.get("address")
        a = road or jibun or {}
        j = jibun or {}
        lot = None
        if j.get("b_code") and j.get("main_address_no"):
            lot = (j["b_code"], j.get("mountain_yn") == "Y", int(j["main_address_no"]), int(j.get("sub_address_no") or 0))
        return KakaoAddress(a.get("address_name") or d["address_name"], a.get("region_2depth_name", ""), bool(road), lot)

    def lookup(self, text) -> ExtAnswer:
        if hit := self.search_address(text):
            return ExtAnswer("address", hit.addr, hit.sgg)
        docs = self._search("keyword", text)            # 장소명(코엑스 등)
        if docs:
            d = docs[0]
            addr = d.get("road_address_name") or d.get("address_name")
            sgg = addr.split()[1] if addr and len(addr.split()) > 1 else ""
            return ExtAnswer("keyword", addr, sgg, place=d.get("place_name"))
        return ExtAnswer("none")

    def lot(self, text):
        """주소 검색 1순위의 지번 → (법정동코드, 산여부, 본번, 부번). 없으면 None. 필지 정답 표시(label_parcel_truth)에 쓴다."""
        hit = self.search_address(text)
        return hit.lot if hit else None


if __name__ == "__main__":
    for q in sys.argv[1:] or ["테헤란로 152"]:
        print(q, "→", Kakao().lookup(q))
