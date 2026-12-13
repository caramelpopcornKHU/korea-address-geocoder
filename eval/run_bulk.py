"""대량 평가: 정답률 + 1건당 처리 시간.

python -m eval.run_bulk data/eval/sbiz_kr_geocode.csv
- dev 행만 돌린다.
- 결과 행 파일에는 입력·상태·관리번호·시간만 쓰고 좌표는 쓰지 않는다.
- 라벨불일치: 정답 라벨은 지하 주소인데 입력에 '지하'가 없고, 우리가 같은 도로·같은 번호의 지상 주소로 답한 행.
  외부 3사도 입력대로 지상으로 답하므로(춘천 중앙로 69) 오답으로 세지 않고 따로 센다.
"""
import argparse
import csv
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from engine.db import conn
from engine.geocoder import Geocoder
from eval.common import judge_truth, pct, read_rows, result_path

SQL_UG = "SELECT mgmt_no, road_cd, ug, bon, bu FROM kr.addr WHERE mgmt_no = ANY(%s)"


def label_mismatch(cur, inp, truth, pred) -> bool:
    if not truth or not pred or "지하" in inp:
        return False
    cur.execute(SQL_UG, ([truth, pred],))
    a = {m: (rc, ug, bon, bu) for m, rc, ug, bon, bu in cur.fetchall()}
    if truth not in a or pred not in a:
        return False
    t, p = a[truth], a[pred]
    return t[1] == 1 and p[1] == 0 and (t[0], t[2], t[3]) == (p[0], p[2], p[3])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    a = ap.parse_args()
    rows = read_rows(a.path, "dev")
    geocoder = Geocoder()
    cur = conn().cursor()
    cur.execute("SELECT mgmt_no FROM kr.addr")
    in_db = {r[0] for r in cur.fetchall()}

    geocoder.geocode(rows[0]["input"])              # 첫 호출(참조표 읽기)은 시간에서 뺀다
    out = result_path(f"bulk_kr_{Path(a.path).stem}")
    g = defaultdict(Counter); ms = defaultdict(list); st = Counter()
    t_all = time.perf_counter()
    with open(out, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "type", "input", "truth_mgmt_no", "truth_in_gn",
                    "status", "pred", "result", "ms"])
        for r in rows:
            t = time.perf_counter()
            res = geocoder.geocode(r["input"])
            dt = (time.perf_counter() - t) * 1000
            j = judge_truth(res, r["truth_mgmt_no"], parcel_counts=False)
            if j == "wrong" and label_mismatch(cur, r["input"], r["truth_mgmt_no"], res.mgmt_no):
                j = "label_mismatch"
            key = r["source"].split("/")[0] + "/" + r["type"]
            total_key = "전체/" + r["type"]
            g[key][j] += 1; ms[key].append(dt); ms["ALL"].append(dt)
            g[total_key][j] += 1; ms[total_key].append(dt)
            st[(key, res.status)] += 1
            # 열 이름 truth_in_gn은 예전 결과 파일과 맞추려고 둔다 (뜻: 정답이 지금 주소DB에 있나)
            tin = "" if not r["truth_mgmt_no"] else ("Y" if r["truth_mgmt_no"] in in_db else "N")
            if tin == "N":
                g[key]["정답이gn에없음"] += 1; g[total_key]["정답이gn에없음"] += 1
            w.writerow([r["id"], r["source"], r["type"], r["input"], r["truth_mgmt_no"], tin,
                        res.status, res.mgmt_no or "", j, f"{dt:.2f}"])
    total = time.perf_counter() - t_all

    print(f"{'group':<16}{'n':>6}{'정답':>8}{'오답':>8}{'무응답':>8}{'라벨불일치':>8}{'정답DB없음':>10}{'p50ms':>8}{'p95ms':>8}")
    for k in sorted(g):
        c = g[k]; n = c["correct"] + c["wrong"] + c["no_answer"] + c["label_mismatch"]
        print(f"{k:<16}{n:>6}{c['correct']/n:>8.1%}{c['wrong']/n:>8.1%}{c['no_answer']/n:>8.1%}"
              f"{c['label_mismatch']:>8}{c['정답이gn에없음']:>10}{pct(ms[k], .5):>8.1f}{pct(ms[k], .95):>8.1f}")
    a_ = ms["ALL"]
    print(f"\n속도: {len(a_):,}건 {total:.1f}초 → 초당 {len(a_)/total:.0f}건 (단일 스레드)")
    print(f"  p50 {pct(a_, .5):.1f}ms  p95 {pct(a_, .95):.1f}ms  p99 {pct(a_, .99):.1f}ms  최대 {max(a_):.0f}ms  평균 {statistics.mean(a_):.1f}ms")
    print("상태 분포:", sorted(st.items()))
    print("→", out)


if __name__ == "__main__":
    main()
