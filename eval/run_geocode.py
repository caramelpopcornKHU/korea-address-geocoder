"""강남구 시험지(첫 버전 때 만든 dev)를 전국 엔진의 회귀 시험으로 돌린다.

python -m eval.run_geocode
- 강남 시험지에서 정답이 빈 행('강남 밖이라 답하면 안 됨', dev 58행)은 전국 엔진에서는 뜻이 없어 뺀다.
- 강남구 시험지의 test 몫은 이미 열어 봤으므로 돌리지 않는다. 전국 시험은 eval/run_test3.py.
"""
import argparse
import csv
from collections import defaultdict

from engine.geocoder import Geocoder
from eval.common import DATA, judge_truth, read_rows, result_path

FILES = ["biz_geocode.csv", "synth_geocode.csv", "dev2_geocode.csv", "addr7_geocode.csv", "brand7_geocode.csv"]


def load() -> list[dict]:
    return [r for f in FILES for r in read_rows(DATA / f, "dev") if r["truth_mgmt_no"]]


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    geocoder = Geocoder()
    groups = defaultdict(lambda: defaultdict(int))
    out = result_path("gn_dev")
    with open(out, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "type", "input", "truth", "status", "pred", "result"])
        for r in load():
            res = geocoder.geocode(r["input"])
            j = judge_truth(res, r["truth_mgmt_no"], parcel_counts=False)
            for key in ("ALL", r["source"], f'{r["source"]}/{r["type"]}'):
                groups[key][j] += 1
                groups[key]["n"] += 1
            w.writerow([r["id"], r["source"], r["type"], r["input"],
                        r["truth_mgmt_no"], res.status, res.mgmt_no or "", j])

    print(f"{'group':<28}{'n':>4}{'top1':>8}{'wrong':>8}{'none':>8}")
    for k in sorted(groups, key=lambda k: (k != "ALL", k)):
        g = groups[k]; n = g["n"]
        print(f"{k:<28}{n:>4}{g['correct']/n:>8.1%}{g['wrong']/n:>8.1%}{g['no_answer']/n:>8.1%}")
    print(f"\n행별 결과: {out}")


if __name__ == "__main__":
    main()
