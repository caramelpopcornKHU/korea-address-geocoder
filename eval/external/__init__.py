"""외부 지오코딩 API 4곳 (비교용, 우리 엔진은 쓰지 않는다).

    from eval.external import kakao_api, juso_api, naver_api, vworld_api
    kakao_api.lookup("테헤란로 152")  → ExtAnswer(via, addr, ...)
"""
from eval.external.juso import Juso
from eval.external.kakao import Kakao
from eval.external.naver import Naver
from eval.external.vworld import Vworld

kakao_api, juso_api, naver_api, vworld_api = Kakao(), Juso(), Naver(), Vworld()
