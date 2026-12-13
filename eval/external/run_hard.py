"""우리 엔진이 '모호'·'못 찾음'으로 남긴 dev 행을 외부 4곳(카카오·주소API·네이버·브이월드)에 물어본다.

python -m eval.external.run_hard [--base-bulk 상가결과.csv] [--base-t3 t3_dev결과.csv]
- 대상: 상가 전국 dev 결과(bulk_kr_sbiz_kr_geocode_*)와 test3 dev 결과(t3_dev_*)의 ambiguous·not_found 행 (기본: 최신 파일).
  단지명만 넣은 행(E 단지명)은 주소 입력이 아니라서 뺀다. test3 행은 읽지 않는다.
- 외부에는 주소 문자열만 보낸다. 응답 원문과 좌표는 저장하지 않고 판정만 남긴다.
- 판정 (답이 있는 행)
    정답     = 정답 건물(또는 시험지가 정답으로 인정한 다른 주소)
    같은지번 = 정답과 같은 지번에 붙은 다른 건물
    다른곳   = 우리 주소DB의 다른 주소로 맞춰짐
    맞춤불가 = 주소는 돌려줬지만 우리 주소DB의 한 주소로 맞추지 못함
    없음     = 결과 없음
- 판정 (답하면 안 되는 행: 없는 지번·시군구 생략으로 여러 곳·건물 없는 땅)
    답함 / 없음
- 우리가 필지(PARCEL)로 답한 행은 외부 답의 지번을 우리 엔진으로 읽어 따로 센다:
    같은필지 = 외부 답이 우리 필지와 같은 땅(그 땅의 지번, 또는 그 땅을 대표지번으로 쓰는 건물)
    다른땅 / 맞춤불가(외부 주소를 한 땅으로 못 읽음) / 없음
"""
import argparse
import csv
import glob
import os
from collections import Counter, defaultdict

from engine.db import conn
from engine.geocoder import Geocoder
from eval.common import DATA, RESULTS, read_rows, result_path, same_lot
from eval.external import juso_api, kakao_api, naver_api, vworld_api
from eval.external.match import bldg_to_mgmt, candidate_keys, match_set, pnu_of

APIS = ("kakao", "juso", "naver", "vworld")
KINDS = ("모호/같은지번", "모호/여러곳", "못찾음", "답하면안됨")


def latest(pattern):
    return sorted(glob.glob(str(RESULTS / pattern)), key=os.path.getmtime)[-1]


def load(base_bulk=None, base_t3=None) -> list[dict]:
    alt = {r["id"]: set(filter(None, r["truth_alt"].split(";")))
           for f in ("t3_local.csv", "t3_ext.csv") for r in read_rows(DATA / f, "dev")}
    rows = []
    for r in read_rows(base_bulk or latest("bulk_kr_sbiz_kr_geocode_*.csv")):
        if r["status"] in ("ambiguous", "not_found"):
            rows.append({"id": r["id"], "group": "상가", "type": r["type"], "input": r["input"],
                         "expect": "answer", "truth": r["truth_mgmt_no"], "alt": set(), "ours": r["status"]})
    for r in read_rows(base_t3 or latest("t3_dev_*.csv")):
        if r["status"] not in ("ambiguous", "not_found") or r["expect"] == "unknown":
            continue
        if r["id"] not in alt:                     # dev 시험지에 없는 행(= test3)은 절대 쓰지 않는다
            continue
        if "단지명" in r["type"]:
            continue
        rows.append({"id": r["id"], "group": r["source"].split("/")[0], "type": r["type"], "input": r["input"],
                     "expect": r["expect"], "truth": r["truth_mgmt_no"], "alt": alt[r["id"]], "ours": r["status"]})
    return rows


def judge(found, returned, ok, lot) -> str:
    if not returned:
        return "없음"
    if not found:
        return "맞춤불가"
    if found & ok and len(found) == 1:
        return "정답"
    if found <= (ok | lot):
        return "같은지번"
    return "다른곳"


def kind_of(r, cands, ok, lot) -> str:
    if r["expect"] == "none":
        return "답하면안됨"
    if r["ours"] == "not_found":
        return "못찾음"
    if cands and set(cands) <= (ok | lot):
        return "모호/같은지번"
    return "모호/여러곳"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base-bulk", help="대상 행을 고를 상가 결과 파일(기본: 최신)")
    ap.add_argument("--base-t3", help="대상 행을 고를 test3 dev 결과 파일(기본: 최신)")
    a = ap.parse_args()
    rows = load(a.base_bulk, a.base_t3)
    print(f"대상 {len(rows)}행", Counter((r["group"], r["expect"], r["ours"]) for r in rows).most_common(), flush=True)
    geocoder = Geocoder()
    cur = conn().cursor()
    out = result_path("hard_dev")
    c = defaultdict(Counter)
    with open(out, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "group", "type", "input", "expect", "ours", "kind", "ours_now"] + list(APIS))
        for i, r in enumerate(rows, 1):
            res = geocoder.geocode(r["input"])
            cands = res.candidates
            cand_keys = candidate_keys(cands)
            ok = ({r["truth"]} | r["alt"]) - {""}
            lot = set().union(*(same_lot(cur, m) for m in ok)) if ok else set()
            kind = kind_of(r, cands, ok, lot)

            ans = {name: api.lookup(r["input"]) for name, api in zip(APIS, (kakao_api, juso_api, naver_api, vworld_api))}
            got = {name: (bool(x.addr), match_set(x.addr, cand_keys)) for name, x in ans.items() if name != "juso"}
            j = ans["juso"]
            if j.bldg_mgmt_no:      # 주소API는 건물관리번호로 바로 맞추고, 주소DB에 없는 번호면 주소 글자로
                m = bldg_to_mgmt(j.bldg_mgmt_no)
                got["juso"] = (True, {m} if m else match_set(j.addr, cand_keys))
            else:
                got["juso"] = (False, None)

            now = res.status + ("/필지" if res.level == "PARCEL" else "")
            if res.parcel:                              # 우리 필지 답과 외부 답이 같은 땅인가
                for name, x in ans.items():
                    pn = pnu_of(x.addr)
                    lab = "없음" if not x.addr else ("맞춤불가" if not pn else
                                                     ("같은필지" if pn == res.parcel.pnu else "다른땅"))
                    c[(kind + "/우리필지", name)][lab] += 1
                c[(kind + "/우리필지", "n")]["행"] += 1
            labs = {}
            for name in APIS:
                returned, found = got[name]
                labs[name] = ("답함" if returned else "없음") if r["expect"] == "none" else judge(found or set(), returned, ok, lot)
                c[(kind, name)][labs[name]] += 1
            c[(kind, "n")]["행"] += 1
            if r["expect"] == "answer":
                c[(kind, "누구든")]["정답·같은지번" if any(l in ("정답", "같은지번") for l in labs.values()) else "아무도못함"] += 1
            c[(kind, "지금우리")][now] += 1
            w.writerow([r["id"], r["group"], r["type"], r["input"], r["expect"], r["ours"], kind, now]
                       + [labs[x] for x in APIS])
            if i % 50 == 0:
                print(f"  {i}/{len(rows)}", flush=True)

    for kind in KINDS + tuple(k + "/우리필지" for k in KINDS):
        n = c[(kind, "n")]["행"]
        if not n:
            continue
        print(f"\n[{kind}] {n}행")
        for name in ("지금우리",) + APIS + ("누구든",):
            t = c[(kind, name)]
            if t:
                print(f"  {name:7}", ", ".join(f"{l} {x} ({x / n:.0%})" for l, x in t.most_common()))
    print("→", out)


if __name__ == "__main__":
    main()
