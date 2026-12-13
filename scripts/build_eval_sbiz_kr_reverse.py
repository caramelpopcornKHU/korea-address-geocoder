"""전국 역지오코딩 시험지 .

build_eval_sbiz_kr.py와 같은 원본·같은 분할(건물관리번호 md5 → dev / test3)에서 dev만 쓴다.
- 시도마다 300곳: 상가정보 원본의 경도·위도(WGS84) → 정답은 그 상가의 건물관리번호
- 좌표는 상가정보 공개 좌표다(내비게이션용DB 좌표 아님). 로컬 data/eval에만 둔다.
출력: data/eval/sbiz_kr_reverse.csv
"""
import csv, glob, random, re
from collections import Counter
from pathlib import Path

from scripts.build_eval_sbiz import ROOT, SRC, split_of

OUT = ROOT / "data/eval/sbiz_kr_reverse.csv"
SEED = 20261212
PER_SIDO = 300


def main():
    rnd = random.Random(SEED)
    rows = []
    for f in sorted(glob.glob(str(SRC / "*.csv"))):
        sido = re.search(r"정보_(.+?)_2026", Path(f).name).group(1)
        bldg = {}
        with open(f, encoding="utf-8-sig", newline="") as fp:
            for r in csv.DictReader(fp):
                b = r["건물관리번호"].strip()
                if b and split_of(b) == "dev" and r["경도"].strip() and r["위도"].strip():
                    bldg.setdefault(b, r)
        for b in rnd.sample(sorted(bldg), min(PER_SIDO, len(bldg))):
            r = bldg[b]
            rows.append((sido, r["경도"].strip(), r["위도"].strip(), b))
    with open(OUT, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "type", "x", "y", "srid", "truth_mgmt_no", "split"])
        for i, (s, x, y, b) in enumerate(rows, 1):
            w.writerow([f"KR{i:05d}", s, "상가좌표", x, y, 4326, b, "dev"])
    print(dict(Counter(s for s, *_ in rows)), f"합계 {len(rows):,} → {OUT}")


if __name__ == "__main__":
    main()
