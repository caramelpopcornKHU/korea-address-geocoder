"""소상공인 상가(상권)정보로 대량 평가 입력을 만든다 (대량 시험).

- 정답 = 상가정보의 건물관리번호 (주소DB 관리번호와 같은 체계, 99.5% 일치 확인)
- 같은 건물은 한 번만 쓰고, 건물관리번호의 md5로 dev / test3 반반 분할
- 이 파일에는 dev만 쓴다. test3 쪽 건물은 쓰지 않는다(봉인).
- 강남 평가 파일에 이미 쓰인 정답 관리번호는 뺀다.
- 범위 밖(강남 외) 입력의 정답은 빈칸 = "답하지 않아야 정답".
출력: data/eval/sbiz_geocode.csv  (주소 문자열과 관리번호만, 좌표 없음)
"""
import csv, glob, hashlib, random, re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "data/raw/ext/소상공인시장진흥공단_상가(상권)정보_20260930"
OUT = ROOT / "data/eval/sbiz_geocode.csv"
SEED = 20261210
N_IN = {"R_도로명": 3000, "J_지번": 2000, "F_도로명층": 1000}
N_OUT_PER_SIDO = 250          # 16개 시도 x 250 = 4,000 (서울은 강남 제외)


def split_of(mgmt):
    return "dev" if int(hashlib.md5(mgmt.encode()).hexdigest(), 16) % 2 == 0 else "test3"


def used_truths():
    s = set()
    for f in (ROOT / "data/eval").glob("*_geocode.csv"):
        if f.name == OUT.name:
            continue
        with open(f, encoding="utf-8-sig", newline="") as fp:
            for r in csv.DictReader(fp):
                if r.get("truth_mgmt_no"):
                    s.add(r["truth_mgmt_no"])
    return s


def floor_text(v):
    v = v.strip().upper()
    if re.fullmatch(r"\d{1,2}", v):
        return f"{int(v)}층"
    if m := re.fullmatch(r"B(\d)", v):
        return f"지하{m.group(1)}층"
    return None


def main():
    rnd = random.Random(SEED)
    used = used_truths()
    gangnam, outside = {}, {}            # 건물관리번호 → 행 (건물당 첫 행)
    for f in sorted(glob.glob(str(SRC / "*.csv"))):
        sido = re.search(r"정보_(.+?)_2026", Path(f).name).group(1)
        bucket = outside.setdefault(sido, {})
        with open(f, encoding="utf-8-sig", newline="") as fp:
            for r in csv.DictReader(fp):
                b = r["건물관리번호"].strip()
                if not b or split_of(b) != "dev" or b in used:
                    continue
                if r["시군구명"] == "강남구" and sido == "서울":
                    gangnam.setdefault(b, r)
                else:
                    bucket.setdefault(b, r)

    rows = []
    gk = sorted(gangnam)
    for typ, n in N_IN.items():
        cand = gk
        if typ == "F_도로명층":
            cand = [b for b in gk if floor_text(gangnam[b]["층정보"])]
        for b in rnd.sample(cand, min(n, len(cand))):
            r = gangnam[b]
            text = {"R_도로명": r["도로명주소"], "J_지번": r["지번주소"],
                    "F_도로명층": f'{r["도로명주소"]} {floor_text(r["층정보"]) or ""}'.strip()}[typ]
            rows.append(("강남", typ, text, b))
    for sido in sorted(outside):
        keys = sorted(outside[sido])
        for i, b in enumerate(rnd.sample(keys, min(N_OUT_PER_SIDO, len(keys)))):
            r = outside[sido][b]
            typ, text = ("O_도로명", r["도로명주소"]) if i % 2 == 0 else ("O_지번", r["지번주소"])
            rows.append((f"범위밖/{sido}", typ, text, ""))

    with open(OUT, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "type", "input", "truth_mgmt_no", "label_method", "split"])
        for i, (src, typ, text, b) in enumerate(rows, 1):
            w.writerow([f"S{i:05d}", src, typ, text, b, "상가정보 건물관리번호", "dev"])

    from collections import Counter
    c = Counter((s.split("/")[0], t) for s, t, _, _ in rows)
    print(f"강남 dev 건물 후보 {len(gangnam):,} / 범위밖 dev 건물 후보 {sum(map(len, outside.values())):,}")
    for k, v in sorted(c.items()):
        print(f"  {k[0]:<5}{k[1]:<10}{v:>6,}")
    print(f"합계 {len(rows):,} → {OUT}")


if __name__ == "__main__":
    main()
