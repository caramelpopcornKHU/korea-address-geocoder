"""오타 보정 임계값 스윕 (강남구 시험지 dev, 정답 있는 행만).

python -m eval.sweep_fuzzy
오답 0을 지키면서 오타·건물명 입력을 가장 많이 맞히는 (도로명 임계값, 건물명 임계값) 조합을 찾는다.
지금 값(engine/matchers.py의 ROAD_T=0.4, NAME_T=0.5)은 이 스윕으로 정했다.
"""
import itertools
from collections import Counter

from engine import matchers
from engine.geocoder import Geocoder
from eval.common import judge_truth
from eval.run_geocode import load


def main():
    rows = load()
    geocoder = Geocoder()
    group = lambda r: r["source"] if r["source"].startswith("dev2") else "기존"
    n = Counter(group(r) for r in rows)
    print(f"n: 오타 {n['dev2_오타']} / 건물명 {n['dev2_건물명']} / 기존 {n['기존']}")
    print(f"{'ROAD_T':>6} {'NAME_T':>6} | {'오타':>4} {'건물명':>4} {'기존':>4} | {'오답':>3}")
    for rt, nt in itertools.product([0.3, 0.4, 0.5, 0.6, 0.7], [0.4, 0.5, 0.6, 0.7]):
        matchers.ROAD_T, matchers.NAME_T = rt, nt
        ok, wrong = Counter(), Counter()
        for r in rows:
            j = judge_truth(geocoder.geocode(r["input"]), r["truth_mgmt_no"], parcel_counts=False)
            ok[group(r)] += j == "correct"
            wrong[group(r)] += j == "wrong"
        detail = ", ".join(f"{g}:{c}" for g, c in wrong.items() if c)
        print(f"{rt:>6} {nt:>6} | {ok['dev2_오타']:>4} {ok['dev2_건물명']:>4} {ok['기존']:>4} | {sum(wrong.values()):>3} {detail}")


if __name__ == "__main__":
    main()
