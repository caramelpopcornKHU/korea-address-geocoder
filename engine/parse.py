"""입력 본문에서 주소 모양을 읽는다. DB는 쓰지 않는다.

주소 형식마다 객체가 하나씩 있다: ROAD(도로명), DONG_LOT(동 지번), RI_LOT(리 지번), BARE('로·동' 빠짐).
앞의 셋은 같은 질문 세 가지에 답한다.
- parse(body)             : 주소를 읽어 RoadAddr / DongLot / RiLot으로. 못 읽으면 None
- has_unread_number(body) : 번호 바로 뒤에 해석 못 한 숫자가 남았나.
                            남았으면 확정하지 않는다 ('테헤란로 152 4'는 152-4일 수도 있다)
- has_detail(body)        : 번호 뒤에 다른 글자(층·호·건물명)가 남았나.
                            찾는 데는 쓰지 않고 DETAIL_IGNORED 표시만 붙인다
"""
import re

from engine.model import BareAddr, DongLot, RiLot, RoadAddr

# 번호 바로 뒤에 남은 숫자. 층·동(아파트 동)·차·F가 붙은 숫자는 상세주소라서 괜찮다.
#   '37번지 4' → 남음,  '37 4층' → 괜찮음
UNREAD_NUMBER = re.compile(r"^\s*(?:의|-)?\s*\d+(?!\d)(?!\s*(?:층|동|차|F\b))")
# 위와 같되 '○호'(호수)도 괜찮다. 부번까지 읽은 뒤라면 다음 숫자가 부번일 수 없기 때문이다.
#   '테헤란로 152 1203호', '역삼동 476-16 2호' → 괜찮음
UNREAD_NUMBER_EXCEPT_HO = re.compile(r"^\s*(?:의|-)?\s*\d+(?!\d)(?!\s*(?:층|동|차|호|F\b))")


class AddressForm:
    """주소 형식 하나의 읽기 규칙. 하위 클래스가 PATTERN, _build, _unread_rule을 정한다."""
    PATTERN: re.Pattern

    def parse(self, body: str):
        m = self.PATTERN.search(body)
        return self._build(m) if m else None

    def has_unread_number(self, body: str) -> bool:
        m = self.PATTERN.search(body)
        return bool(m and self._unread_rule(m).match(body[m.end():]))

    def has_detail(self, body: str) -> bool:
        m = self.PATTERN.search(body)
        return bool(m and body[m.end():].strip())

    def _build(self, m):
        raise NotImplementedError

    def _unread_rule(self, m) -> re.Pattern:
        raise NotImplementedError


class RoadForm(AddressForm):
    """도로명주소: '도로명 [지하] 본번[-부번][번지]'.

    도로명으로 받는 것
    - 이름 안이나 앞에 숫자가 있는 길: 흥덕2로75번길, 1순환로, 1100로, 4.19로8길, 3·15대로, 장곡3.1로
    - 숫자 뒤 길 접미: 성내천로43가길, 은구비로155번안길, 사당로2차길. 띄어 쓴 '선릉로 86길'도
    - '거리'로 끝나는 이름(젊음의거리)과 영문(APEC로)
    받지 않는 것: 이름 없이 '로·길·거리'만 있는 것, 번호 바로 뒤에 한글이 붙은 것('종로2가 63'은 동 지번)
    '지하'는 도로명과 번호 사이에 있을 때만 지하 주소다 ('테헤란로 152 지하1층'은 지상 주소의 지하층).
    """
    PATTERN = re.compile(
        r"(?P<road>(?:\d+(?:[.·]\d+)*(?:[가-힣A-Za-z][가-힣A-Za-z0-9.·]*)?|[가-힣A-Za-z][가-힣A-Za-z0-9.·]*)"
        r"(?:로|길|거리)(?:\s\d+[가-힣]{0,3}길)?)"
        r"\s?(?P<ug>지하\s?)?"
        r"(?P<bon>\d+)(?:-(?P<bu>\d+))?"
        r"(?:번지)?"
        r"(?![0-9가-힣])"
    )

    def _build(self, m):
        return RoadAddr(m["road"].replace(" ", ""), 1 if m["ug"] else 0, int(m["bon"]), int(m["bu"] or 0))

    def _unread_rule(self, m):
        return UNREAD_NUMBER_EXCEPT_HO          # 건물번호 뒤 '1203호'는 호수


# 지번 번호: 본번 + (부번). '84-15', '84의15', '84의 15', '37-4호', '37번지 4호', '450번지8호', '737번지'
LOT_NUMBER = (r"(?P<bon>\d+)"
              r"(?:(?:-|의\s?)(?P<bu>\d+)호?(?:번지)?"
              r"|번지\s?(?P<bu2>\d+)호"
              r"|번지)?")


class LotForm(AddressForm):
    """지번 형식의 공통 규칙: 부번까지 읽었으면 뒤의 '○호'는 호수로 보고, 본번만 읽었으면 막는다
    ('37 4호'는 37-4번지일 수 있다)."""

    def _unread_rule(self, m):
        return UNREAD_NUMBER_EXCEPT_HO if (m["bu"] or m["bu2"]) else UNREAD_NUMBER

    @staticmethod
    def _numbers(m):
        return int(m["bon"]), int(m["bu"] or m["bu2"] or 0)


class DongLotForm(LotForm):
    """동 지번: '동 [산] 번호'. 동은 법정동(역삼동), 행정동(역삼1동·일원본동), 동N가(종로2가·삼천동1가)."""
    PATTERN = re.compile(r"(?P<dong>[가-힣]+(?:\d?동|\d+가))\s?(?P<san>산\s?)?" + LOT_NUMBER)

    def _build(self, m):
        return DongLot(m["dong"], bool(m["san"]), *self._numbers(m))


class RiLotForm(LotForm):
    """리 지번: '[읍·면] 리 [산] 번호'. 읍·면을 썼으면 찾을 때 그것까지 맞춘다."""
    PATTERN = re.compile(r"(?:(?P<emd>[가-힣]+(?:읍|면))\s)?"
                         r"(?P<ri>[가-힣]+\d*리)\s?(?P<san>산\s?)?" + LOT_NUMBER)

    def _build(self, m):
        return RiLot(m["emd"], m["ri"], bool(m["san"]), *self._numbers(m))


class BareForm:
    """'로'·'동'이 빠진 '이름 번호' (논현 123, 테헤란152).

    앞의 읍·면·동 낱말('동면 소양강 304')과 뒤의 층·호('단구 381 1층')는 허용한다. 그 밖의 글자가 남으면
    대상이 아니다. 이름이 이미 로·길·동·리·가·읍·면으로 끝나면 빠진 게 아니므로 대상이 아니다.
    """
    PATTERN = re.compile(r"^(?:[가-힣]+(?:읍|면|동)\s)?(?P<name>[가-힣]{2,})\s?(?P<bon>\d+)(?:-(?P<bu>\d+))?(?:번지)?"
                         r"(?:\s+(?:지하|B)?\s?\d+\s?(?:층|호|F)(?![0-9가-힣]))*$")

    def parse(self, body: str) -> BareAddr | None:
        m = self.PATTERN.match(body)
        if not m or m["name"][-1] in "로길동리가읍면":
            return None
        number = m["bon"] + (f"-{m['bu']}" if m["bu"] else "")
        return BareAddr(m["name"], int(m["bon"]), int(m["bu"] or 0), number)


ROAD, DONG_LOT, RI_LOT, BARE = RoadForm(), DongLotForm(), RiLotForm(), BareForm()

# 번호 바로 뒤의 지번 범위 표현: '642-15~20', '536 외 6필지', '산65-3 일원'.
# 찾기는 첫 번호로 하고, 결과에 RANGE 표시만 붙인다. '일원동'은 지명이라 범위가 아니다.
RANGE = re.compile(r"\d\s*(?:번지)?\s*(?:[~∼]\s*\d|일원(?!동)|외\s*\d+\s*필지|외(?:\s|$))")
