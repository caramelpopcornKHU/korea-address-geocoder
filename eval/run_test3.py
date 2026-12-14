"""test3 채점기 (전국 최종 시험).

python -m eval.run_test3                                # dev (언제든)
python -m eval.run_test3 --split test3 --i-mean-test3   # 개선을 마친 뒤 한 번만 (2026-12-12에 열었음)

입력: data/eval/t3_local.csv, t3_ext.csv, t3_reverse.csv (scripts/build_test3.py가 만듦)

expect (정답 표기)
    answer  : truth_mgmt_no 또는 truth_alt(같은 지번의 다른 주소)를 답하면 정답, 다른 주소면 오답, 답 없으면 무응답
    none    : 답하지 않으면(모호·못 찾음) 정답, 주소나 필지를 내면 오답
    parcel  : truth_pnu(연속지적도 필지)로 답하면 정답, 다른 필지·건물 주소면 오답
              (truth_pnu는 scripts/label_parcel_truth.py가 카카오·브이월드 지번으로 정함)
    unknown : 외부끼리도 엇갈린 행 → 정답률에서 빼고 건수만 센다

정답사라짐: expect=answer인데 정답 관리번호(대체 정답 포함)가 하나도 지금 주소DB(kr.addr,
폐지 포함)에 없는 행. 시험지를 만든 뒤 데이터와 어긋난 문제로 보고 정답률에서 빼고 건수만 센다. 역지오코딩도 같다.

따로 세는 것
    필지답 : 연속지적도 필지로 답한 행 수 (정답·오답은 expect에 따라 채점)
    LOT    : 같은 지번에 건물 여러 채라 모호로 답하면서 필지 점을 준 행. 정답률에는 무응답으로 들어가고,
             '후보 안에 정답이 있나'와 '필지 점 ↔ 정답 건물 거리'를 센다(거리만 출력, 좌표는 쓰지 않음)
역지오코딩: 그 상가 건물 또는 같은 지번 주소를 답하면 정답 (0/5/10/20m 옮긴 점별로)

test3 행은 사람이 보지 않는다: 결과 파일은 남지만 출력은 집계뿐이다.
"""
import argparse
import csv
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field

from engine.db import conn
from engine.geocoder import Geocoder
from engine.reverse import ReverseGeocoder
from eval.common import DATA, judge, judge_reverse, known, pct, read_rows, result_path, same_lot

SQL_LOT_DIST = """
SELECT ST_Distance(ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 5179), a.center)
FROM kr.addr a WHERE a.mgmt_no = %s"""

TOTAL = ("전체", "")
COLS = ["id", "source", "type", "input", "expect", "truth_mgmt_no", "status", "pred", "result", "level", "flags", "reason_code"]


def ok_set(r) -> set:
    """정답으로 인정하는 관리번호들: 정답 + 같은 지번의 다른 주소."""
    return ({r["truth_mgmt_no"]} | set(r["truth_alt"].split(";"))) - {""}


@dataclass
class GeocodeTally:
    groups: dict = field(default_factory=lambda: defaultdict(Counter))   # (묶음, 유형) → 판정별 수
    levels: dict = field(default_factory=lambda: defaultdict(Counter))   # level별 판정
    flags: dict = field(default_factory=lambda: defaultdict(Counter))    # flags별 판정
    lot: Counter = field(default_factory=Counter)
    lot_dist: list = field(default_factory=list)                         # LOT 필지 점 ↔ 정답 건물 거리(m)
    rows: int = 0
    sec: float = 0.0


def score_geocode(split, cur, out) -> GeocodeTally:
    rows = [r for f in ("t3_local.csv", "t3_ext.csv") if (DATA / f).exists() for r in read_rows(DATA / f, split)]
    have = known(cur, {m for r in rows for m in ok_set(r)})
    geocoder = Geocoder()
    t = GeocodeTally(rows=len(rows))
    t0 = time.perf_counter()
    with open(out, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(COLS)
        for r in rows:
            src = r["source"].split("/")[0]
            ok = ok_set(r)
            if r["expect"] == "unknown":
                for k in ((src, r["type"]), TOTAL):
                    t.groups[k]["unknown"] += 1
                continue
            if r["expect"] == "answer" and not ok & have:
                for k in ((src, r["type"]), TOTAL):
                    t.groups[k]["gone"] += 1
                w.writerow([r["id"], r["source"], r["type"], r["input"], r["expect"], r["truth_mgmt_no"],
                            "", "", "excluded", "", "", ""])
                continue
            res = geocoder.geocode(r["input"])
            j = judge(res, ok, r["expect"], r.get("truth_pnu", ""))
            parcel_answer = res.status == "ok" and res.level == "PARCEL"
            for k in ((src, r["type"]), (src, ""), TOTAL):
                t.groups[k][j] += 1
                t.groups[k]["parcel"] += parcel_answer
            w.writerow([r["id"], r["source"], r["type"], r["input"], r["expect"], r["truth_mgmt_no"],
                        res.status, res.mgmt_no or (res.parcel.pnu if parcel_answer else ""), j,
                        res.level or "", " ".join(res.flags), res.reason_code or ""])
            if res.lot_point and r["expect"] == "answer":
                t.lot["행"] += 1
                t.lot["후보 안에 정답"] += bool(ok & set(res.candidates))
                cur.execute(SQL_LOT_DIST, (res.lot_point.lon, res.lot_point.lat, r["truth_mgmt_no"]))
                if (x := cur.fetchone()) and x[0] is not None:
                    t.lot_dist.append(x[0])
            t.levels[res.level or f"({res.status})"][j] += 1
            for f in res.flags:
                t.flags[f][j] += 1
    t.sec = time.perf_counter() - t0
    return t


def print_geocode(split, t: GeocodeTally):
    print(f"[{split}] 지오코딩 {t.rows:,}행, {t.sec:.0f}초")
    print(f"{'묶음':<10}{'유형':<18}{'n':>6}{'정답':>8}{'오답':>8}{'무응답':>8}{'정답불명':>8}{'필지답':>8}{'정답사라짐':>8}")
    for k in sorted(t.groups, key=lambda k: (k[0] == "전체", k)):
        c = t.groups[k]; n = c["correct"] + c["wrong"] + c["no_answer"]
        if n:
            print(f"{k[0]:<10}{k[1] or '(소계)':<18}{n:>6}{c['correct']/n:>8.1%}{c['wrong']/n:>8.1%}"
                  f"{c['no_answer']/n:>8.1%}{c['unknown']:>8}{c['parcel']:>8}{c['gone']:>8}")
        elif c["unknown"] or c["gone"]:
            print(f"{k[0]:<10}{k[1] or '(소계)':<18}{0:>6}{'-':>8}{'-':>8}{'-':>8}{c['unknown']:>8}{'':>8}{c['gone']:>8}")

    for title, d in (("수준(level)별", t.levels), ("고쳐 읽은 표시(flags)별", t.flags)):
        print(f"\n{title}")
        for k in sorted(d, key=lambda k: -sum(d[k].values())):
            c = d[k]; n = sum(c.values())
            print(f"  {k:<16}{n:>6}  정답 {c['correct']/n:6.1%}  오답 {c['wrong']/n:6.1%}  무응답 {c['no_answer']/n:6.1%}")

    if t.lot["행"]:
        d = t.lot_dist; m = len(d)
        print(f"\nLOT(건물 미확정, 필지 점 제공) {t.lot['행']}행: 후보 안에 정답 {t.lot['후보 안에 정답'] / t.lot['행']:.1%}"
              + (f" | 필지 점↔정답 건물 p50 {pct(d, .5):.0f}m, p90 {pct(d, .9):.0f}m, 최대 {max(d):.0f}m,"
                 f" 100m 이하 {sum(x <= 100 for x in d) / m:.1%}" if m else ""))


def score_reverse(split, cur):
    rows = read_rows(DATA / "t3_reverse.csv", split)
    have = known(cur, {r["truth_mgmt_no"] for r in rows})
    reverse = ReverseGeocoder()
    g = defaultdict(Counter)
    for r in rows:
        if r["truth_mgmt_no"] not in have:
            g[r["type"]]["gone"] += 1
            continue
        res = reverse.reverse(float(r["x"]), float(r["y"]), int(r["srid"]))
        ok = {r["truth_mgmt_no"]} | same_lot(cur, r["truth_mgmt_no"])
        verdict = judge_reverse(res, ok)
        g[r["type"]][verdict] += 1
        g[r["type"]]["parcel"] += res.level == "PARCEL"
        # 다른 건물로 답했는데 점이 그 건물 도형 안에 있었다 = 옮긴 점이 옆 건물 안에 떨어져 원래 건물을 맞힐 수 없는 입력
        g[r["type"]]["wrong_inside"] += verdict == "wrong" and res.level == "BUILDING_INSIDE"
        # 같은 점을 '이만큼 불확실하다'(accuracy_m)고 알려 주고 다시 묻는다 — 휴대폰 현재 위치를 흉내 냄.
        # 옮긴 거리 그대로(정확도 값이 맞을 때)와 그 절반(휴대폰이 정확도를 작게 알려 줄 때) 두 번.
        shift = int(r["type"][2:-1])
        for tag, acc in (("_acc", shift), ("_half", shift / 2)):
            if not acc:
                continue
            ra = reverse.reverse(float(r["x"]), float(r["y"]), int(r["srid"]), accuracy_m=acc)
            a = g[r["type"] + tag]
            if ra.status == "ambiguous":
                a["amb"] += 1
                a["amb_hit"] += any(m in ok for m, _ in ra.candidates[:CANDIDATES_SHOWN])
                a["amb_top"] += ra.mgmt_no in ok
            else:
                a[judge_reverse(ra, ok)] += 1
    return len(rows), g


# 화면에 보여 줄 후보 수(택시 데모의 '이 중 어디인가요?'). 후보 안 정답은 이 안에서 센다.
CANDIDATES_SHOWN = 5


def print_reverse(n_points, g):
    print(f"\n역지오코딩 {n_points:,}점")
    for k in sorted((k for k in g if k.endswith("m")), key=lambda s: int(s[2:-1])):   # 'D_0m'·'D_20m'의 거리 순
        c = g[k]; n = c["correct"] + c["wrong"] + c["no_answer"]
        print(f"  {k:<8}{n:>6}  같은 건물·지번 {c['correct']/n:.1%}  다른 건물 {c['wrong']/n:.1%}  무응답 {c['no_answer']/n:.1%}"
              f"  (다른 건물 중 점이 그 건물 안 {c['wrong_inside']}, 무응답 중 필지답 {c['parcel']}, 정답사라짐 제외 {c['gone']})")
    for tag, title in (("_acc", "accuracy_m = 옮긴 거리"), ("_half", "accuracy_m = 옮긴 거리의 절반 (정확도를 작게 알려 줄 때)")):
        print(f"\n  {title} (후보 안 정답은 앞 {CANDIDATES_SHOWN}개)")
        for k in sorted((k for k in g if k.endswith(tag)), key=lambda s: int(s[2:s.index("m_")])):
            c = g[k]; n = c["correct"] + c["wrong"] + c["no_answer"] + c["amb"]
            amb = c["amb"] or 1
            print(f"  {k[:-len(tag)]:<8}{n:>6}  ok 정답 {c['correct']/n:.1%}  ok 오답(확신하고 틀림) {c['wrong']/n:.1%}"
                  f"  ambiguous {c['amb']/n:.1%} (후보 안 정답 {c['amb_hit']/amb:.1%}, 추천 1순위 정답 {c['amb_top']/amb:.1%})"
                  f"  무응답 {c['no_answer']/n:.1%}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev", choices=["dev", "test3"])
    ap.add_argument("--i-mean-test3", action="store_true", help="test3는 개선을 마친 뒤 한 번만")
    a = ap.parse_args()
    if a.split == "test3" and not a.i_mean_test3:
        sys.exit("test3는 봉인되어 있습니다. 개선을 마친 뒤 --i-mean-test3 로 한 번만 여세요.")

    cur = conn().cursor()
    out = result_path(f"t3_{a.split}")
    print_geocode(a.split, score_geocode(a.split, cur, out))
    print_reverse(*score_reverse(a.split, cur))
    print("→", out)


if __name__ == "__main__":
    main()
