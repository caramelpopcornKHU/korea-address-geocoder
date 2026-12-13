"""행정안전부 도로명주소 검색 API (business.juso.go.kr, addrLinkApi.do).

다른 API와 다른 점: 응답에 건물관리번호(bdMgtSn)가 들어 있어, 주소 글자를 맞춰 보지 않고 관리번호끼리 비교한다
(match.bldg_to_mgmt로 주소 관리번호로 바꾼다). 같은 주소DB를 쓰는 공식 엔진이라 일치율은 '정답률'이 아니라
'공식 엔진과 같은 판단'으로 읽는다.

- 키: .env의 JUSO_API_KEY. 응답은 저장하지 않는다(이용 조건 미확인 → 보수적으로).
- 확인: python -m eval.external.juso "테헤란로 152"   (test3 입력은 넣지 않는다)
"""
import sys

import httpx

from eval.external.base import ExtAnswer, ExternalGeocoder

INPUT_ERRORS = {"E0005", "E0006", "E0008", "E0009", "E0010", "E0011", "E0012", "E0013", "E0015"}   # 검색어 문제


class Juso(ExternalGeocoder):
    name = "주소 API"
    url = "https://business.juso.go.kr/addrlink/addrLinkApi.do"
    timeout = httpx.Timeout(10, read=30)
    pause = 0.05

    def lookup(self, text) -> ExtAnswer:
        """via: search(찾음) / none(결과 없음) / input_<오류코드>(검색어 문제, 못 찾음으로 본다)."""
        r = self.get({"confmKey": self.env("JUSO_API_KEY"), "currentPage": 1, "countPerPage": 10,
                      "keyword": text, "resultType": "json"})
        if r.status_code != 200:
            sys.exit(f"주소 API HTTP {r.status_code}")
        res = r.json()["results"]
        code = res["common"]["errorCode"]
        if code in INPUT_ERRORS:
            return ExtAnswer(f"input_{code}")
        if code != "0":
            sys.exit(f"주소 API 오류 {code}: {res['common']['errorMessage']}")   # 키는 담기지 않는다
        rows = res.get("juso") or []
        if not rows:
            return ExtAnswer("none")
        top = rows[0]
        return ExtAnswer("search", top.get("roadAddr"), top.get("sggNm", ""), len(rows), bldg_mgmt_no=top.get("bdMgtSn"))


if __name__ == "__main__":
    for q in sys.argv[1:] or ["테헤란로 152"]:
        print(q, "→", Juso().lookup(q))
