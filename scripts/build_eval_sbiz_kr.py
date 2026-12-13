"""전국 기준선용 상가정보 시험지 .

build_eval_sbiz.py와 같은 원본·같은 분할(건물관리번호 md5 → dev / test3)을 쓰고 dev만 쓴다.
- 시도마다 도로명 350 / 지번 200 / 도로명+층 75 = 625, 16개 시도 = 10,000
- 1차 대량 시험(sbiz_geocode.csv)과 강남 평가 파일에 쓰인 정답은 뺀다
출력: data/eval/sbiz_kr_geocode.csv (주소 문자열과 관리번호만, 좌표 없음)
"""
import csv, glob, random, re
from collections import Counter
from pathlib import Path

from scripts.build_eval_sbiz import ROOT, SRC, floor_text, split_of, used_truths

OUT = ROOT / "data/eval/sbiz_kr_geocode.csv"
SEED = 20261211
PER_SIDO = {"R_도로명": 350, "J_지번": 200, "F_도로명층": 75}


def main():
    rnd = random.Random(SEED)
    used = used_truths() | {r["truth_mgmt_no"] for r in csv.DictReader(
        open(ROOT / "data/eval/sbiz_geocode.csv", encoding="utf-8-sig"))}
    rows = []
    for f in sorted(glob.glob(str(SRC / "*.csv"))):
        sido = re.search(r"정보_(.+?)_2026", Path(f).name).group(1)
        bldg = {}
        with open(f, encoding="utf-8-sig", newline="") as fp:
            for r in csv.DictReader(fp):
                b = r["건물관리번호"].strip()
                if b and split_of(b) == "dev" and b not in used:
                    bldg.setdefault(b, r)
        keys = sorted(bldg)
        taken = set()
        for typ, n in PER_SIDO.items():
            cand = [b for b in keys if b not in taken]
            if typ == "F_도로명층":
                cand = [b for b in cand if floor_text(bldg[b]["층정보"])]
            for b in rnd.sample(cand, min(n, len(cand))):
                taken.add(b)
                r = bldg[b]
                text = {"R_도로명": r["도로명주소"], "J_지번": r["지번주소"],
                        "F_도로명층": f'{r["도로명주소"]} {floor_text(r["층정보"])}'}[typ]
                rows.append((sido, typ, text, b))

    with open(OUT, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "type", "input", "truth_mgmt_no", "label_method", "split"])
        for i, (s, t, text, b) in enumerate(rows, 1):
            w.writerow([f"K{i:05d}", s, t, text, b, "상가정보 건물관리번호", "dev"])
    c = Counter(t for _, t, _, _ in rows)
    print(dict(c), f"합계 {len(rows):,} → {OUT}")


if __name__ == "__main__":
    main()
