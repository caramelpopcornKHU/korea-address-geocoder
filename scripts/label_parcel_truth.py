"""필지 정답 표시 : 연속지적도에 있는 땅이면 필지로 답하는 게 정답.

python -m scripts.label_parcel_truth           # dev·test3 둘 다 (test3 행 내용은 출력하지 않음)

- 대상: expect=none 행 중 '시군구생략_여러곳'이 아닌 행.
- 정답 필지는 우리 엔진이 아니라 외부 지번으로 정한다: 카카오 주소 검색의 지번, 그것이 없거나 입력 번호와 다르면
  브이월드 지번 정제 결과의 고유번호. 그 번호가 입력에 적힌 번호 중 하나와 같고, 연속지적도(kr.parcel)에 있으면
  expect=parcel, truth_pnu=고유번호.
  아니면 그대로 none(진짜 없는 지번·근처로 넘겨짚은 답).
- 외부에는 주소 문자열만 보낸다. 응답 원문·좌표는 저장하지 않는다. 출력은 건수뿐.
- 다시 돌려도 이미 parcel인 행은 건드리지 않는다.
"""
import csv, re
from collections import Counter
from pathlib import Path

from engine.db import conn
from eval.external import kakao_api, vworld_api

ROOT = Path(__file__).resolve().parents[1]
FILES = [ROOT / "data/eval/t3_local.csv", ROOT / "data/eval/t3_ext.csv"]
LOT = re.compile(r"(산\s*)?(\d+)(?:\s*-\s*(\d+))?")


def nums(text):
    return {(bool(m[1]), int(m[2]), int(m[3] or 0)) for m in LOT.finditer(text)}


def main():
    cur = conn().cursor()
    st = Counter()
    for f in FILES:
        rows = list(csv.DictReader(open(f, encoding="utf-8-sig")))
        cols = list(rows[0].keys()) + (["truth_pnu"] if "truth_pnu" not in rows[0] else [])
        for r in rows:
            r.setdefault("truth_pnu", "")
            if r["expect"] != "none" or r["type"] == "시군구생략_여러곳":   # 이미 parcel인 행도 건너뜀
                continue
            lab = "외부 결과 없음"
            for src, fn in (("카카오", kakao_api.lot), ("브이월드", vworld_api.lot)):
                lot = fn(r["input"])
                if lot and (lot[1], lot[2], lot[3]) in nums(r["input"]):
                    break
                if lot:
                    lab = "외부 번호가 입력과 다름"
            else:
                lot = None
            if lot:
                bjd, san, bon, bu = lot
                pnu = f"{bjd}{'2' if san else '1'}{bon:04d}{bu:04d}"
                cur.execute("SELECT 1 FROM kr.parcel WHERE pnu = %s", (pnu,))
                if cur.fetchone():
                    r["expect"], r["truth_pnu"] = "parcel", pnu
                    r["label_method"] = f"{src} 지번 = 입력 번호 + 연속지적도에 있음 → 필지가 정답"
                    lab = "parcel/" + src
                else:
                    lab = "연속지적도에 없음"
            st[(r["split"], r["source"].split("/")[0], r["type"], lab)] += 1
        with open(f, "w", encoding="utf-8-sig", newline="") as fp:
            w = csv.DictWriter(fp, cols)
            w.writeheader()
            w.writerows(rows)
    for k in sorted(st):
        print(f"  {k[0]:<6}{k[1]:<8}{k[2]:<18}{k[3]:<20}{st[k]:>5}")


if __name__ == "__main__":
    main()
