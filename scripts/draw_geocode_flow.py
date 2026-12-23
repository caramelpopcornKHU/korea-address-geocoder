"""지오코딩 흐름 그림(docs/img/geocode_flow_*.svg)을 만든다.

1번은 전체 흐름, 2~6번은 예시다. 예시는 지나간 길만 파랗게 칠한다.
예시의 단계·결과는 엔진에 실제로 넣어 확인한 값이다(2026-12-13). 좌표는 그림에 넣지 않는다.
실행: python -m scripts.draw_geocode_flow
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
W = 1000
FONT = "'Noto Sans KR','Malgun Gothic',sans-serif"
INK, GREY, LINE, PANEL = "#16202b", "#526070", "#cfd8e2", "#f1f5f9"
BLUE, BLUE_BG, FAINT = "#1f5fbf", "#e8f0fb", "#8793a0"      # FAINT: 가지 않은 길의 글자
STATUS = {"ok": ("하나로 확정", "주소와 좌표", "#1a7f37", "#dafbe1"),
          "ambiguous": ("후보 여럿", "후보 목록과 이유", "#8a5a00", "#fff3c4"),
          "not_found": ("못 찾음", "못 찾은 이유", "#c11f2b", "#ffe6e4")}

# 주소 형식별 세 갈래: (형식, 설명, 첫째 방법, 예, 둘째 방법, 예). 순서와 규칙은 engine/matchers.py
LANES = [("도로명", "로·길 + 번호", "도로명 그대로", "테헤란로 152", "비슷한 도로명", "테헤렌로 → 테헤란로"),
         ("지번", "동·리 + 번호", "지번 그대로", "역삼동 737", "건물 없는 땅", "세곡동 76-3 (연속지적도)"),
         ("그 밖", "이름 등", "‘로·동’이 빠진 주소", "역삼 737", "건물 이름", "강남파이낸스센터")]
CW, GAP = 240, 20                                            # 갈래 폭, 갈래 사이
X = [210 + i * (CW + GAP) for i in range(3)]
C = [x + CW // 2 for x in X]
FULL = X[2] + CW - X[0]


class Svg:
    def __init__(self, top=0):
        self.p, self.top = [], top                           # top: 제목이 차지하는 높이만큼 아래로 민다

    def text(self, x, y, s, fs=18, fill=INK, bold=False, anchor="middle"):
        self.p.append(f'<text x="{x}" y="{y + self.top}" font-size="{fs}" fill="{fill}" '
                      f'font-weight="{700 if bold else 400}" text-anchor="{anchor}">{escape(s)}</text>')

    def rect(self, x, y, w, h, fill="#fff", stroke=LINE, sw=2, dash=False):
        d = ' stroke-dasharray="6 5"' if dash else ""
        self.p.append(f'<rect x="{x}" y="{y + self.top}" width="{w}" height="{h}" rx="10" fill="{fill}" '
                      f'stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def line(self, *points, on=True, arrow=False):
        """점을 잇는 꺾은선. arrow면 끝(아래쪽)에 화살촉을 단다."""
        color = BLUE if on else LINE
        x, y = points[-1]
        pts = list(points[:-1]) + [(x, y - 10 if arrow else y)]
        self.p.append(f'<polyline points="{" ".join(f"{a},{b + self.top}" for a, b in pts)}" fill="none" '
                      f'stroke="{color}" stroke-width="3" stroke-linejoin="round"/>')
        if arrow:
            y += self.top
            self.p.append(f'<path d="M{x - 8} {y - 12}H{x + 8}L{x} {y}Z" fill="{color}"/>')

    def stage(self, y, num, *title, sub=None):
        """왼쪽의 단계 번호와 이름."""
        if num:
            self.p.append(f'<circle cx="44" cy="{y - 6 + self.top}" r="14" fill="{BLUE}"/>')
            self.text(44, y, num, 17, "#fff", True)
        for i, t in enumerate(title):
            self.text(68, y + i * 26, t, 20, INK, True, "start")
        if sub:
            self.text(68, y + len(title) * 26, sub, 16, GREY, anchor="start")

    def save(self, path, h):
        h += self.top
        body = "\n".join(self.p)
        path.write_bytes((f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
                          f'font-family="{FONT}">\n<rect width="{W}" height="{h}" fill="#ffffff"/>\n{body}\n</svg>\n')
                         .encode("utf-8"))


def method(s, i, y, name, note, state):
    """찾는 방법 한 칸. state: info(전체 흐름) / hit(여기서 찾음) / miss(없어서 다음으로) / off(가지 않음)"""
    if state == "hit":
        s.rect(X[i], y, CW, 88, BLUE_BG, BLUE, 3)
    else:
        s.rect(X[i], y, CW, 88, dash=state == "off", stroke=GREY if state == "miss" else LINE)
    s.text(C[i], y + 37, name, 21, FAINT if state == "off" else INK, True)
    s.text(C[i], y + 68, {"hit": "✓ ", "miss": "✗ "}.get(state, "") + note, 18,
           {"hit": BLUE, "off": FAINT}.get(state, GREY), state == "hit")


def draw(ex, path):
    lane, stop = ex.get("lane"), ex.get("stop")              # 예시만: 간 갈래(0~2), 찾은 방법(1 또는 2)
    s = Svg(100 if "title" in ex else 0)
    if "title" in ex:
        s.text(30, -48, ex["title"], 28, INK, True, "start")
        s.text(30, -14, ex["subtitle"], 18, GREY, anchor="start")

    s.stage(62, "", "입력")
    s.rect(X[0], 28, FULL, 56, "#fff", INK)
    s.text(C[1], 65, ex["input"], 25, INK, True)
    s.line((C[1], 84), (C[1], 116), arrow=True)

    s.stage(158, "1", "다듬기")
    region, body, rest = ex["parts"]
    for i, (t, note) in enumerate([(region, "찾을 지역"), (body, "찾을 주소"),
                                   (rest or "없음", "찾을 때 쓰지 않음" if rest else "쉼표 뒤 상세 주소")]):
        on = i == 1
        s.rect(X[i], 118, CW, 78, BLUE_BG if on else PANEL, BLUE if on else PANEL)
        s.text(C[i], 151, t, 22, GREY if i == 2 else INK, bool(t != "없음"))
        s.text(C[i], 180, note, 17, BLUE if on else GREY)

    # 가지 않은 길을 먼저 그리고, 간 길을 위에 덮는다
    order = sorted(range(3), key=lambda i: i == lane)
    for i in order:
        on = lane is None or i == lane
        s.line((C[1], 196), (C[1], 220), (C[i], 220), (C[i], 252), on=on, arrow=True)
        s.line((C[i], 332), (C[i], 366), on=on, arrow=True)
        to_second = lane is None or (on and stop == 2)
        s.line((C[i], 456), (C[i], 512), on=to_second, arrow=True)
        s.text(C[i] + 16, 490, "없으면", 17, BLUE if to_second else FAINT, to_second, "start")
        s.line((C[i], 602), (C[i], 630), (C[1], 630), on=to_second)
    if stop == 1:                                            # 첫 방법에서 찾으면 둘째를 건너뛰고 결과로
        edge = X[lane] + CW
        s.line((edge, 412), (edge + GAP // 2, 412), (edge + GAP // 2, 630), (C[1], 630))
    s.line((C[1], 630), (C[1], 664), arrow=True)

    s.stage(290, "2", "주소 형식", "구분")
    s.stage(414, "3", "찾기", sub="찾으면 바로 멈춤")
    for i, (kind, desc, m1, eg1, m2, eg2) in enumerate(LANES):
        on = lane is None or i == lane
        s.rect(X[i], 254, CW, 78, BLUE if on else PANEL, BLUE if on else PANEL)
        s.text(C[i], 288, kind, 23, "#fff" if on else FAINT, True)
        s.text(C[i], 317, desc, 17, "#fff" if on else FAINT)
        if lane is None:
            states, notes = ("info", "info"), (eg1, eg2)
        elif not on:
            states, notes = ("off", "off"), (eg1, eg2)
        elif stop == 1:
            states, notes = ("hit", "off"), (ex["notes"][0], "가지 않음")
        else:
            states, notes = ("miss", "hit"), ex["notes"]
        method(s, i, 368, m1, notes[0], states[0])
        method(s, i, 514, m2, notes[1], states[1])

    s.stage(714, "4", "결과 설명", "붙이기")
    if lane is None:
        s.rect(X[0], 666, FULL, 130, PANEL, PANEL)
        for i, (code, (name, gives, color, bg)) in enumerate(STATUS.items()):
            x = 226 + i * 248
            s.rect(x, 682, 232, 98, bg, bg)
            s.text(x + 116, 712, code, 20, color, True)
            s.text(x + 116, 740, name, 19, INK, True)
            s.text(x + 116, 766, gives, 17, GREY)
        s.save(path, 830)
        return
    name, _, color, bg = STATUS[ex["status"]]
    h = 86 + 30 * len(ex["answer"])
    s.rect(X[0], 666, FULL, h, bg, bg)
    s.text(X[0] + 24, 702, f"{ex['status']} · {name}", 21, color, True, "start")
    y = 736
    for a in ex["answer"]:
        s.text(X[0] + 24, y, a, 20, INK, True, "start")
        y += 30
    s.text(X[0] + 24, y, ex["label"], 17, GREY, anchor="start")
    s.save(path, 666 + h + 34)


GN = "서울 강남구"
EX = [
    dict(input="서울 강남구 테헤란로 152, 3층", parts=(GN, "테헤란로 152", "3층")),
    dict(title="예시 1 · 도로명주소", subtitle="적힌 도로명 그대로 바로 찾는다. 쉼표 뒤 ‘3층’은 찾을 때 쓰지 않는다",
         input="서울 강남구 테헤란로 152, 3층", parts=(GN, "테헤란로 152", "3층"),
         lane=0, stop=1, notes=("테헤란로 152 있음",), status="ok",
         answer=["서울특별시 강남구 테헤란로 152 (강남파이낸스센터)"],
         label="level: ROAD   ·   flags: DETAIL_IGNORED (‘3층’은 쓰지 않음)"),
    dict(title="예시 2 · 지번주소", subtitle="지번으로 찾고, 그 자리의 도로명주소로 답한다",
         input="서울 강남구 역삼동 737", parts=(GN, "역삼동 737", None),
         lane=1, stop=1, notes=("역삼동 737 있음",), status="ok",
         answer=["서울특별시 강남구 테헤란로 152 (강남파이낸스센터)"],
         label="level: JIBUN (지번으로 찾음)"),
    dict(title="예시 3 · 도로명 오타", subtitle="‘테헤렌로’라는 도로가 없어서, 강남구 안의 비슷한 도로명으로 찾는다",
         input="서울 강남구 테헤렌로 152", parts=(GN, "테헤렌로 152", None),
         lane=0, stop=2, notes=("테헤렌로 없음", "테헤란로로 고쳐 찾음"), status="ok",
         answer=["서울특별시 강남구 테헤란로 152 (강남파이낸스센터)"],
         label="level: ROAD   ·   flags: TYPO (오타를 고쳐 찾음)"),
    dict(title="예시 4 · 건물이 없는 땅", subtitle="주소DB에는 건물이 있는 지번만 있다. 없으면 연속지적도에서 그 땅을 찾는다",
         input="서울 강남구 세곡동 76-3", parts=(GN, "세곡동 76-3", None),
         lane=1, stop=2, notes=("주소DB에 없음", "연속지적도에 있음"), status="ok",
         answer=["필지: 서울특별시 강남구 세곡동 76-3"],
         label="level: PARCEL (땅의 위치라 참고용, 건물 입구가 아님)"),
    dict(title="예시 5 · 같은 지번에 건물 여러 채", subtitle="지번 하나에 도로명주소가 둘이면, 하나를 고르지 않고 후보를 모두 준다",
         input="서울 강남구 개포동 155", parts=(GN, "개포동 155", None),
         lane=1, stop=1, notes=("주소 2개 있음",), status="ambiguous",
         answer=["후보 1: 서울특별시 강남구 개포로 410 (수도전기공업고등학교)",
                 "후보 2: 서울특별시 강남구 개포로 408 (한국외국인학교)"],
         label="level: LOT   ·   reason_code: SAME_LOT (같은 지번에 건물 여러 채)"),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for n, ex in enumerate(EX, 1):
        path = OUT / f"geocode_flow_{n}.svg"
        draw(ex, path)
        print(path)


if __name__ == "__main__":
    main()
