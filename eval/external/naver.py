"""네이버 클라우드 Maps Geocoding API.

- 키: .env의 NAVER_MAPS_KEY_ID, NAVER_MAPS_KEY
- 문서: https://api.ncloud-docs.com/docs/application-maps-geocoding
- 네이버는 번호 뒤에 건물 이름을 붙여 준다('불정로 6 NAVER그린팩토리'). 비교 때 match.key가 뗀다.
- 확인: python -m eval.external.naver "테헤란로 152"   (test3 입력은 넣지 않는다)
"""
import sys

from eval.external.base import ExtAnswer, ExternalGeocoder


class Naver(ExternalGeocoder):
    name = "네이버"
    url = "https://maps.apigw.ntruss.com/map-geocode/v2/geocode"
    retries = 2
    pause = 0

    def headers(self):
        return {"x-ncp-apigw-api-key-id": self.env("NAVER_MAPS_KEY_ID"),
                "x-ncp-apigw-api-key": self.env("NAVER_MAPS_KEY"),
                "Accept": "application/json"}

    def lookup(self, text, count=10) -> ExtAnswer:
        """via: address(찾음) / none(결과 없음) / error_<HTTP>_<상태>(거절·오류)."""
        r = self.get({"query": text, "count": count})
        try:
            j = r.json()
        except ValueError:
            return ExtAnswer(f"error_{r.status_code}_not_json")
        status = j.get("status") or j.get("error", {}).get("errorCode", "?")
        if r.status_code != 200 or status != "OK":
            return ExtAnswer(f"error_{r.status_code}_{status}")
        addrs = [(a.get("roadAddress") or None, a.get("jibunAddress") or None) for a in j.get("addresses", [])]
        if not addrs:
            return ExtAnswer("none")
        road, jibun = addrs[0]
        return ExtAnswer("address", road or jibun, n=(j.get("meta") or {}).get("totalCount", 0), addrs=addrs)


if __name__ == "__main__":
    for q in sys.argv[1:] or ["테헤란로 152"]:
        a = Naver().lookup(q)
        print(f"{q} → {a.via}, 결과 {a.n}개")
        for road, jibun in a.addrs[:5]:
            print("   ", road, "/", jibun)
