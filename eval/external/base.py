"""외부 지오코딩 API 공통 부분: 키 확인, 연결 재사용, 재시도, 호출 간격, 같은 모양의 답(ExtAnswer).

외부 결과는 정답이 아니라 '다른 시스템의 의견'이다.
- 외부로 보내는 것: 입력 주소 문자열뿐 (관리번호·좌표는 보내지 않는다)
- 외부가 준 좌표는 읽지 않는다. 돌려준 주소 글자만 쓰고, 응답 원문은 파일·DB에 저장하지 않는다.
- 키는 .env에서 읽는다 (코드·문서에 적지 않는다)
"""
import os
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")


@dataclass
class ExtAnswer:
    """외부 API의 1순위 답.
    via  : 'none'이면 결과 없음. 그 밖에는 어떤 검색으로 찾았는지(API마다 다름: address·keyword·ROAD·PARCEL·search 등)
    addr : 1순위 주소 문자열 (도로명 우선)
    sgg  : 시군구 이름 (API가 주면)
    n    : 결과 개수 (API가 주면)
    """
    via: str
    addr: str | None = None
    sgg: str = ""
    n: int = 0
    bldg_mgmt_no: str | None = None                 # 주소API: 건물관리번호(bdMgtSn)
    addrs: list = field(default_factory=list)       # 네이버: 결과 전부 [(도로명, 지번)]
    place: str | None = None                        # 카카오 키워드 검색: 장소 이름


class ExternalGeocoder:
    name = ""                                   # 오류 메시지에 쓰는 이름
    url = ""
    timeout = httpx.Timeout(10)
    retries = 3                                 # 연결이 끊기면(장시간 실행 중 흔함) 다시 시도하는 횟수
    pause = 0.1                                 # 호출 뒤 쉬는 시간(초): 쿼터 배려

    def __init__(self):
        self._client = None

    @staticmethod
    def env(name) -> str:
        value = os.environ.get(name)
        if not value:
            sys.exit(f".env에 {name}가 없습니다.")
        return value

    def headers(self) -> dict:
        return {}

    def get(self, params, url=None) -> httpx.Response:
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout, headers=self.headers())
        for attempt in range(1, self.retries + 1):
            try:
                r = self._client.get(url or self.url, params=params)
                break
            except httpx.TransportError as e:
                print(f"  ({self.name} 연결 오류 {type(e).__name__}, 시도 {attempt}/{self.retries})", file=sys.stderr)
                time.sleep(2 * attempt)
        else:
            sys.exit(f"{self.name} 연결이 {self.retries}번 연속 실패했습니다.")
        time.sleep(self.pause)
        return r

    def lookup(self, text) -> ExtAnswer:
        raise NotImplementedError
