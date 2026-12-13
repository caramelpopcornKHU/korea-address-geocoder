"""전국 dev에서 우리 엔진이 '모호함'으로 보류한 질의를 외부 4곳(카카오·브이월드·주소API·네이버)에 물어본다.

python -m eval.external.run_ambiguous [--base 상가결과.csv]
- 대상: 상가 전국 dev 결과(기본: 최신 bulk_kr_sbiz_kr_geocode_*.csv)에서 status=ambiguous 인 행
- 외부에는 주소 문자열만 보낸다. 응답 원문은 저장하지 않는다(브이월드 약관: 저장 금지).
- 외부가 고른 주소가 우리 후보 중 어느 것인지만 판정해서 남긴다:
    정답      = 상가정보 정답 관리번호와 같은 주소
    같은지번  = 정답과 같은 지번(같은 법정동·번지)에 붙은 다른 건물 주소 → 이것도 맞는 답으로 본다(2026-12-10 사용자 지시)
    다른후보  = 우리 후보 중 정답 지번이 아닌 것(다른 지역 등)
    후보밖    = 주소는 돌려줬지만 우리 후보 어느 것과도 안 맞음
    없음      = 결과 없음
- 확인용 주소는 우리 주소DB에서 꺼낸다(좌표 없음).
"""
import argparse
import csv
import glob
import time
from collections import Counter, defaultdict
from pathlib import Path

from engine.db import conn
from engine.detail import details
from engine.geocoder import Geocoder
from eval.common import RESULTS, read_rows, result_path, same_lot
from eval.external import juso_api, kakao_api, naver_api, vworld_api
from eval.external.match import bldg_to_mgmt, candidate_keys, match_one

LABELS = ("정답", "같은지번", "다른후보", "후보밖", "없음")


def label(mg, truth, cands, returned, lot):
    if mg == truth:
        return "정답"
    if mg == "LOT" or (mg and mg in lot):
        return "같은지번"
    if mg in cands:
        return "다른후보"
    return "후보밖" if returned else "없음"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", help="대상 행을 고를 상가 결과 파일 (기본: 최신)")
    a = ap.parse_args()
    src = a.base or sorted(glob.glob(str(RESULTS / "bulk_kr_sbiz_kr_geocode_*.csv")))[-1]
    rows = [r for r in read_rows(src) if r["status"] == "ambiguous"]
    print(f"대상 {len(rows)}건 ({Path(src).name})")
    geocoder = Geocoder()
    cur = conn().cursor()
    out = result_path("ambig_kr")
    c = defaultdict(Counter)
    with open(out, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "sido", "type", "input", "truth_addr", "our_kind", "n_cand", "n_same_lot", "cand_addrs",
                    "kakao", "kakao_pick", "vworld", "vworld_pick", "juso", "juso_pick", "juso_n", "naver", "naver_pick", "naver_n"])
        for i, r in enumerate(rows, 1):
            cands = geocoder.geocode(r["input"]).candidates
            truth = r["truth_mgmt_no"]
            d = details(cands + [truth])
            cand_keys = candidate_keys(cands)
            lot = same_lot(cur, truth)
            # 우리 후보가 전부 정답과 같은 지번이면 '같은 지번 복수 정답'(사용자 기준으로는 모호함이 아님)
            kind = "정답번호없음" if not lot else ("같은지번만" if set(cands) <= lot else "다른지역섞임")
            c["우리후보"][kind] += 1
            c[f"우리후보/{r['type'][0]}"][kind] += 1

            k, v, j, nv = (api.lookup(r["input"]) for api in (kakao_api, vworld_api, juso_api, naver_api))
            picks = {"kakao": match_one(k.addr, cand_keys, lot),
                     "vworld": match_one(v.addr, cand_keys, lot),
                     "juso": bldg_to_mgmt(j.bldg_mgmt_no) if j.bldg_mgmt_no else None,
                     "naver": match_one(nv.addr, cand_keys, lot)}
            c["naver결과수"][("1개" if nv.n == 1 else "여러개" if nv.n > 1 else "0개", kind)] += 1

            returned = {"kakao": bool(k.addr), "vworld": bool(v.addr), "juso": bool(j.bldg_mgmt_no), "naver": bool(nv.addr)}
            lab = {api: label(picks[api], truth, cands, returned[api], lot) for api in picks}
            pd = details([m for m in picks.values() if m and m != "LOT"])
            for api, l in lab.items():
                c[api][l] += 1
                c[f"{api}/{r['type'][0]}"][l] += 1
            w.writerow([r["id"], r["source"], r["type"], r["input"],
                        d.get(truth, {}).get("road_addr", "(정답 번호가 주소DB에 없음)"),
                        kind, len(cands), len(lot), " | ".join(d[m]["road_addr"] for m in cands if m in d),
                        *[x for api in ("kakao", "vworld", "juso")
                          for x in (lab[api], pd.get(picks[api], {}).get("road_addr", ""))], j.n,
                        lab["naver"], pd.get(picks["naver"], {}).get("road_addr", ""), nv.n])
            if i % 100 == 0:
                print(f"  {i}/{len(rows)}", flush=True)
            time.sleep(0.05)

    print("네이버 결과 개수 × 우리후보 종류:", dict(c.pop("naver결과수")))
    for g in sorted(k for k in c if k.startswith("우리후보")):
        print(g, dict(c[g]))
    print(f"\n{'API':<12}" + "".join(f"{l:>8}" for l in LABELS))
    for api in sorted(k for k in c if not k.startswith("우리후보")):
        t = c[api]; n = sum(t.values())
        print(f"{api:<12}" + "".join(f"{t[l]/n:>8.1%}" for l in LABELS) + f"   n={n}")
    print("→", out)


if __name__ == "__main__":
    main()
