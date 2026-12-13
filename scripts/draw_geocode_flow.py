"""지오코딩 흐름 그림(docs/img/geocode_flow_*.svg)을 만든다.

예시의 단계·결과는 지금 엔진에 실제로 넣어 확인한 값이다(2026-12-13). 좌표는 그림에 넣지 않는다.
실행: python -m scripts.draw_geocode_flow
"""
from pathlib import Path
from xml.sax.saxutils import escape

OUT = Path(__file__).resolve().parent.parent / "docs" / "img"
W = 1280
FONT = "'Malgun Gothic','Noto Sans KR',sans-serif"
INK, SUB, LINE, BG = "#1f2328", "#59636e", "#d0d7de", "#f6f8fa"
ACC, ACC_BG = "#0969da", "#ddf4ff"
STATUS = {"ok": ("#1a7f37", "#dafbe1", "ok · 하나로 확정"),
          "ambiguous": ("#9a6700", "#fff8c5", "ambiguous · 후보 여럿"),
          "not_found": ("#cf222e", "#ffebe9", "not_found · 못 찾음")}
STEPS = ["도로명", "지번", "도로명 오타", "필지(땅)", "'로·동' 빠짐", "건물명"]
STEP_DESC = ["도로명주소 그대로", "동·리 지번 그대로", "비슷한 도로 이름", "건물 없는 땅 → 연속지적도", "'역삼 737' 같은 입력", "건물·단지 이름"]
SHAPES = ["도로명", "동 지번", "리 지번", "그 밖(이름 등)"]


def tw(s, fs):
    """글자 폭 어림값."""
    return sum(fs * (1.0 if ord(c) > 0x2000 else 0.58) for c in s)


class Svg:
    def __init__(self):
        self.p = []

    def add(self, s):
        self.p.append(s)

    def text(self, x, y, s, fs=16, fill=INK, weight="normal", anchor="start"):
        self.add(f'<text x="{x:.0f}" y="{y:.0f}" font-size="{fs}" fill="{fill}" font-weight="{weight}" '
                 f'text-anchor="{anchor}">{escape(s)}</text>')

    def rect(self, x, y, w, h, fill="#fff", stroke=LINE, r=10, dash=False, sw=1.5):
        d = ' stroke-dasharray="6 5"' if dash else ""
        self.add(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="{r}" fill="{fill}" '
                 f'stroke="{stroke}" stroke-width="{sw}"{d}/>')

    def chip(self, x, y, label, value=None, fill=BG, stroke=LINE, color=INK, fs=16):
        """[라벨 값] 모양 칩. 오른쪽 끝 x를 돌려준다."""
        lw = tw(label, fs - 2) if label else 0
        vw = tw(value, fs) if value else 0
        w = 24 + lw + (12 if label and value else 0) + vw
        self.rect(x, y, w, 36, fill, stroke, r=18)
        cx = x + 12
        if label:
            self.text(cx, y + 24, label, fs - 2, SUB)
            cx += lw + 12
        if value:
            self.text(cx, y + 24, value, fs, color, "bold")
        return x + w

    def arrow_down(self, x, y1, y2):
        self.add(f'<line x1="{x}" y1="{y1}" x2="{x}" y2="{y2 - 8}" stroke="{SUB}" stroke-width="2"/>'
                 f'<path d="M{x - 6},{y2 - 10} L{x},{y2} L{x + 6},{y2 - 10} Z" fill="{SUB}"/>')

    def save(self, path, h):
        body = "\n".join(self.p)
        path.write_bytes((f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{h}" viewBox="0 0 {W} {h}" '
                          f'font-family="{FONT}">\n<rect width="{W}" height="{h}" fill="#ffffff"/>\n{body}\n</svg>\n')
                         .encode("utf-8"))


X0, LABEL_W, CX = 40, 210, 280          # 행 왼쪽, 단계 이름 칸 폭, 내용 시작 x
ROW_W = W - 2 * X0
GAP = 34


def stage(s, y, h, num, name, sub=None):
    """한 단계의 바탕 상자와 왼쪽 이름표."""
    s.rect(X0, y, ROW_W, h, "#ffffff", LINE, r=12)
    s.rect(X0, y, LABEL_W, h, BG, LINE, r=12)
    if num:
        s.add(f'<circle cx="{X0 + 30}" cy="{y + h / 2}" r="15" fill="{INK}"/>')
        s.text(X0 + 30, y + h / 2 + 6, num, 16, "#fff", "bold", "middle")
    s.text(X0 + 56, y + h / 2 + (0 if sub else 6), name, 18, INK, "bold")
    if sub:
        s.text(X0 + 56, y + h / 2 + 22, sub, 13, SUB)


def draw(ex, path):
    s = Svg()
    s.text(X0, 52, ex["title"], 28, INK, "bold")
    s.text(X0, 84, ex["subtitle"], 16, SUB)
    y = 110
    mid = X0 + LABEL_W / 2

    # 입력
    stage(s, y, 76, "", "입력")
    s.rect(CX, y + 16, tw(ex["input"], 22) + 40, 44, "#fff", INK, r=8, sw=2)
    s.text(CX + 20, y + 46, ex["input"], 22, INK, "bold")
    if ex.get("input_note"):
        s.text(CX + tw(ex["input"], 22) + 60, y + 44, ex["input_note"], 15, SUB)
    y += 76; s.arrow_down(mid, y, y + GAP); y += GAP

    # ① 다듬기
    stage(s, y, 76, "1", "다듬기", "공백·지역·쉼표 뒤")
    x = CX
    for label, value in ex["norm"]:
        x = s.chip(x, y + 20, label, value) + 12
    y += 76; s.arrow_down(mid, y, y + GAP); y += GAP

    # ② 모양 읽기
    stage(s, y, 76, "2", "모양 읽기", "어떤 주소 모양인가")
    x = CX
    for i, name in enumerate(SHAPES):
        on = ex["shape"] == i
        x = s.chip(x, y + 20, None, name, ACC_BG if on else "#fff", ACC if on else LINE,
                   ACC if on else SUB) + 12
        if on and ex.get("shape_note"):
            s.text(x + 4, y + 44, ex["shape_note"], 15, ACC)
            x += tw(ex["shape_note"], 15) + 24
    y += 76; s.arrow_down(mid, y, y + GAP); y += GAP

    # ③ 찾기 사다리
    lh = 172
    stage(s, y, lh, "3", "찾기", "위에서부터, 찾으면 멈춤")
    bw, gap = 142, 18
    for i, name in enumerate(STEPS):
        bx, by = CX + i * (bw + gap), y + 22
        state, note = ex["ladder"].get(i + 1, ("off", ""))
        if state == "stop":
            s.rect(bx, by, bw, 62, ACC_BG, ACC, r=10, sw=2.5)
            fill = ACC
        elif state == "pass":
            s.rect(bx, by, bw, 62, BG, "#8c959f", r=10)
            fill = SUB
        elif state == "info":
            s.rect(bx, by, bw, 62, "#fff", INK, r=10)
            fill = INK
        else:
            s.rect(bx, by, bw, 62, "#fff", LINE, r=10, dash=True)
            fill = "#afb8c1"
        s.text(bx + bw / 2, by + 26, str(i + 1), 14, fill, "bold", "middle")
        s.text(bx + bw / 2, by + 48, name, 16, fill, "bold", "middle")
        if i < 5:
            s.text(bx + bw + gap / 2, by + 37, "→", 16, "#8c959f", "bold", "middle")
        mark = {"stop": "✓ ", "pass": "✗ "}.get(state, "")
        for k, line in enumerate(note.split("\n")):
            s.text(bx + bw / 2, by + 88 + k * 20, (mark if k == 0 else "") + line, 14,
                   ACC if state == "stop" else (INK if state == "info" else SUB),
                   "bold" if state == "stop" else "normal", "middle")
    foot = ex.get("ladder_foot") or "✓ 여기서 찾고 멈춤   ✗ 이 단계에선 못 찾아 다음으로   점선 = 가지 않은 단계"
    s.text(CX, y + lh - 16, foot, 14, SUB)
    y += lh; s.arrow_down(mid, y, y + GAP); y += GAP

    # ④ 표시 붙이기
    stage(s, y, 76, "4", "표시 붙이기", "어떻게 찾았나")
    x = CX
    for label, value in ex["label"]:
        x = s.chip(x, y + 20, label, value) + 12
    y += 76; s.arrow_down(mid, y, y + GAP); y += GAP

    # 출력
    out = ex["output"]
    oh = 40 + 36 * len(out["lines"]) + 20
    stage(s, y, oh, "", "출력")
    if "statuses" in out:
        x = CX
        for st in out["statuses"]:
            c, bg, label = STATUS[st]
            x = s.chip(x, y + 20, None, label, bg, c, c) + 12
        ly = y + 20 + 36 + 26
    else:
        c, bg, label = STATUS[out["status"]]
        s.chip(CX, y + 20, None, label, bg, c, c)
        ly = y + 20 + 36 + 26
    for line in out["lines"]:
        bold = not line.startswith("·")
        s.text(CX + 4, ly, line, 17 if bold else 15, INK if bold else SUB, "bold" if bold else "normal")
        ly += 30
    y += oh
    s.save(path, y + 40)


EX = [
    dict(file="geocode_flow_1.svg", title="지오코딩: 주소 → 좌표, 전체 흐름",
         subtitle="입력 문자열 하나가 네 단계를 거쳐 답이 된다",
         input="주소 문자열 하나", input_note="예: 서울 강남구 테헤란로 152, 3층",
         norm=[(None, "공백·줄표 정리"), (None, "시도·시군구 읽기"), (None, "쉼표 뒤 떼어 두기"), ("남는 것", "본문")],
         shape=-1, shape_note=None,
         ladder={i + 1: ("info", d) for i, d in enumerate(["도로명주소\n그대로", "동·리 지번\n그대로", "비슷한\n도로 이름", "건물 없는 땅\n연속지적도", "'역삼 737'\n같은 입력", "건물·단지\n이름"])},
         ladder_foot="찾으면 그 자리에서 멈춘다 · 후보는 입력의 시도·시군구로 좁힌다 · 도로명 모양은 3까지, 지번 모양은 4까지만 간다",
         label=[("level", "무엇으로 찾았나"), ("flags", "고쳐 읽은 것"), ("이유", "하나로 못 정한 까닭")],
         output=dict(statuses=["ok", "ambiguous", "not_found"],
                     lines=["주소(도로명·지번) + 좌표 (x, y)", "· 모호하면 후보 목록, 못 찾으면 이유를 준다"])),
    dict(file="geocode_flow_2.svg", title="예시 1 · 도로명주소",
         subtitle="1단계에서 바로 찾는다. 쉼표 뒤 '3층'은 떼어 두고 찾는 데 쓰지 않는다",
         input="서울 강남구 테헤란로 152, 3층",
         norm=[("시도", "서울특별시"), ("시군구", "강남구"), ("본문", "테헤란로 152"), ("쉼표 뒤", "3층")],
         shape=0, shape_note="테헤란로 + 152",
         ladder={1: ("stop", "테헤란로 152\n있음")},
         label=[("level", "ROAD"), ("flags", "DETAIL_IGNORED"), (None, "'3층'은 안 씀")],
         output=dict(status="ok", lines=["서울특별시 강남구 테헤란로 152 (강남파이낸스센터)",
                                         "· 지번: 역삼동 737   · 좌표: 건물 (x, y)"])),
    dict(file="geocode_flow_3.svg", title="예시 2 · 지번주소",
         subtitle="도로명 모양이 아니라 1단계를 건너뛰고, 2단계에서 지번으로 찾는다",
         input="서울 강남구 역삼동 737",
         norm=[("시도", "서울특별시"), ("시군구", "강남구"), ("본문", "역삼동 737")],
         shape=1, shape_note="역삼동 + 737",
         ladder={1: ("pass", "도로명\n모양 아님"), 2: ("stop", "역삼동 737\n주소 1개")},
         label=[("level", "JIBUN")],
         output=dict(status="ok", lines=["서울특별시 강남구 테헤란로 152 (강남파이낸스센터)",
                                         "· 지번: 역삼동 737   · 좌표: 건물 (x, y)"])),
    dict(file="geocode_flow_4.svg", title="예시 3 · 도로명 오타",
         subtitle="'테헤렌로'는 없는 도로라 1단계에서 못 찾고, 3단계에서 비슷한 이름으로 찾는다",
         input="서울 강남구 테헤렌로 152",
         norm=[("시도", "서울특별시"), ("시군구", "강남구"), ("본문", "테헤렌로 152")],
         shape=0, shape_note="테헤렌로 + 152",
         ladder={1: ("pass", "테헤렌로\n없음"), 2: ("pass", "지번\n모양 아님"), 3: ("stop", "강남구 안에서\n테헤란로")},
         label=[("level", "ROAD"), ("flags", "TYPO"), (None, "고쳐 읽었다는 표시")],
         output=dict(status="ok", lines=["서울특별시 강남구 테헤란로 152 (강남파이낸스센터)",
                                         "· 고쳐 읽은 답이라 TYPO를 달아 준다   · 좌표: 건물 (x, y)"])),
    dict(file="geocode_flow_5.svg", title="예시 4 · 건물이 없는 땅",
         subtitle="주소DB에는 건물이 있는 지번만 있다. 없으면 연속지적도에서 그 땅(필지)을 찾는다",
         input="서울 강남구 세곡동 76-3",
         norm=[("시도", "서울특별시"), ("시군구", "강남구"), ("본문", "세곡동 76-3")],
         shape=1, shape_note="세곡동 + 76-3",
         ladder={1: ("pass", "도로명\n모양 아님"), 2: ("pass", "주소DB에 없음\n(건물 없음)"),
                 3: ("pass", "지번 모양이라\n건너뜀"), 4: ("stop", "연속지적도에\n필지 있음")},
         label=[("level", "PARCEL"), (None, "필지 수준 (참고용)")],
         output=dict(status="ok", lines=["필지: 서울특별시 강남구 세곡동 76-3 (지목 대)",
                                         "· 좌표: 필지 안의 한 점 (x, y) · 측량 효력 없음, 입구 아님"])),
    dict(file="geocode_flow_6.svg", title="예시 5 · 같은 지번에 건물 여러 채",
         subtitle="지번 하나에 도로명주소가 둘 이상이면 어느 건물인지 고르지 않고 후보를 준다",
         input="서울 강남구 개포동 155",
         norm=[("시도", "서울특별시"), ("시군구", "강남구"), ("본문", "개포동 155")],
         shape=1, shape_note="개포동 + 155",
         ladder={1: ("pass", "도로명\n모양 아님"), 2: ("stop", "주소 2개\n찾음")},
         label=[("level", "LOT"), ("이유", "SAME_LOT"), (None, "같은 지번, 건물 여러 채")],
         output=dict(status="ambiguous", lines=["후보 1: 서울특별시 강남구 개포로 410 (수도전기공업고등학교)",
                                                "후보 2: 서울특별시 강남구 개포로 408 (한국외국인학교)",
                                                "· 좌표: 지번 필지 안의 한 점 (x, y), 참고용 · 건물은 후보에서 고른다"])),
]


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for ex in EX:
        draw(ex, OUT / ex["file"])
        print(OUT / ex["file"])


if __name__ == "__main__":
    main()
