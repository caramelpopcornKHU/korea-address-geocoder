"""역지오코딩 dev: 전국 상가 좌표 시험지 + 강남구 시험지.

python -m eval.run_reverse
- 강남 시험지에서 정답이 빈 행('강남 밖')은 전국에서 뜻이 없어 뺀다. test3는 eval/run_test3.py.
- 오차 거리: 맞으면 0, 다른 건물이면 그 건물 중심 ↔ 정답 주소의 대표 건물 중심(m). 좌표는 SQL 안에서만 쓰고 꺼내지 않는다.
"""
import argparse
import csv
import time
from collections import defaultdict

from engine.db import conn
from engine.reverse import ReverseGeocoder
from eval.common import DATA, judge_reverse, pct_nearest_rank, read_rows, result_path

FILES = ["sbiz_kr_reverse.csv", "biz_reverse.csv", "dev3_reverse.csv"]

SQL_ERR = """
SELECT ST_Distance(b.center, a.center)
FROM kr.building b, kr.addr a
WHERE b.bldg_mgmt_no = %s AND a.mgmt_no = %s
"""


def load(split) -> list[dict]:
    return [r for f in FILES for r in read_rows(DATA / f, split)
            if r["truth_mgmt_no"] or f.startswith("sbiz_kr")]


def point(r):
    """시험지의 좌표 칸: 강남구 시험지는 x_5174·y_5174, 나머지는 x·y·srid."""
    if r.get("x_5174"):
        return float(r["x_5174"]), float(r["y_5174"]), 5174
    return float(r["x"]), float(r["y"]), int(r["srid"])


def main():
    argparse.ArgumentParser(description=__doc__).parse_args()
    rows = load("dev")
    reverse = ReverseGeocoder()
    groups = defaultdict(lambda: defaultdict(int))
    errs = defaultdict(list)
    out = result_path("rev_kr_dev")
    t0 = time.perf_counter()

    with conn().cursor() as cur, open(out, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "truth", "status", "pred", "result", "err_m"])  # 좌표 열 없음
        for r in rows:
            truth = r["truth_mgmt_no"]
            res = reverse.reverse(*point(r))
            j = judge_reverse(res, {truth}, "answer" if truth else "none")
            err = None
            if j == "correct" and truth:
                err = 0.0
            elif j == "wrong" and truth and res.bldg_mgmt_no:
                cur.execute(SQL_ERR, (res.bldg_mgmt_no, truth))
                hit = cur.fetchone()                      # 정답이 지금 주소DB에 없으면(낡은 라벨) 거리 없음
                err = hit[0] if hit else None
            for key in ("ALL", r["source"], f'{r["source"]}/{r.get("type", "")}'):
                groups[key][j] += 1
                groups[key]["n"] += 1
                if err is not None:
                    errs[key].append(err)
            w.writerow([r["id"], r["source"], truth, res.status,
                        res.mgmt_no or "", j, "" if err is None else f"{err:.1f}"])

    print(f"{'group':<16}{'n':>4}{'일치':>8}{'오답':>8}{'무응답':>8}{'p50(m)':>9}{'p90(m)':>9}")
    fmt = lambda v: "-" if v is None else f"{v:.1f}"
    for k in sorted(groups, key=lambda k: (k != "ALL", k)):
        g = groups[k]; n = g["n"]
        print(f"{k:<16}{n:>4}{g['correct']/n:>8.1%}{g['wrong']/n:>8.1%}{g['no_answer']/n:>8.1%}"
              f"{fmt(pct_nearest_rank(errs[k], .5)):>9}{fmt(pct_nearest_rank(errs[k], .9)):>9}")
    sec = time.perf_counter() - t0
    print(f"\n속도: {len(rows):,}건 {sec:.1f}초 → 초당 {len(rows)/sec:.0f}건")
    print(f"행별 결과: {out}")


if __name__ == "__main__":
    main()
