"""리팩터링 전후로 응답이 바뀌지 않았는지 확인하는 도구.

    python -m eval.snapshot save    # 지금 응답의 지문을 eval/results/snapshot.json에 저장
    python -m eval.snapshot check   # 지금 응답을 저장된 지문과 비교하고, 달라진 입력 수와 id만 출력

- 지문: 응답 JSON(키 정렬)의 SHA-256 해시. 응답 원문과 좌표는 파일에 쓰지 않는다.
- 비교 대상 4가지: 엔진 지오코딩 결과, /geocode API 응답, 엔진 역지오코딩 결과, /reverse API 응답.
  (엔진 결과는 to_dict()로 지문을 뜬다)
- 입력은 dev 행만 쓴다(test3 행은 넣지 않는다).
"""
import csv
import hashlib
import json
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from api.main import app
from engine.geocoder import Geocoder
from engine.reverse import ReverseGeocoder

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "eval/results/snapshot.json"
GEOCODE_FILES = ["t3_local.csv", "t3_ext.csv", "sbiz_kr_geocode.csv", "biz_geocode.csv", "synth_geocode.csv",
                 "dev2_geocode.csv", "addr7_geocode.csv", "brand7_geocode.csv"]
# 시험지에 없는 모양(빈 입력·지역만·번호만·뒤에 숫자 남음 등)
EXTRA = ["", " ", "서울특별시", "테헤란로", "123", "산 1", "~~", "중앙로 1", "테헤란로 152 4", "역삼동 37 4호",
         "역삼동 737, 3층", "세종특별자치시 세종특별자치시 한누리대로 2130", "광주시 중앙로 1", "a" * 201]


def fingerprint(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def dev_rows(name):
    path = ROOT / "data/eval" / name
    if not path.exists():
        return []
    with open(path, encoding="utf-8-sig", newline="") as fp:
        return [r for r in csv.DictReader(fp) if r["split"] == "dev"]


def take():
    client = TestClient(app)
    geocoder, reverse = Geocoder(), ReverseGeocoder()
    out = {}
    queries = [(f"{f}:{r['id']}", r["input"]) for f in GEOCODE_FILES for r in dev_rows(f)]
    queries += [(f"extra:{i}", q) for i, q in enumerate(EXTRA)]
    for n, (key, q) in enumerate(queries, 1):
        out[f"geocode:{key}"] = fingerprint(geocoder.geocode(q).to_dict())
        resp = client.get("/geocode", params={"q": q})
        out[f"api:{key}"] = fingerprint([resp.status_code, resp.json()])
        if n % 2000 == 0:
            print(f"  지오코딩 {n:,}/{len(queries):,}", flush=True)
    for r in dev_rows("t3_reverse.csv"):
        x, y, srid = float(r["x"]), float(r["y"]), int(r["srid"])
        out[f"reverse:{r['id']}"] = fingerprint(reverse.reverse(x, y, srid).to_dict())
        if srid == 4326:
            resp = client.get("/reverse", params={"lat": y, "lon": x})
            out[f"api_reverse:{r['id']}"] = fingerprint([resp.status_code, resp.json()])
    return out


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "check"
    now = take()
    if mode == "save":
        OUT.write_text(json.dumps(now, ensure_ascii=False), encoding="utf-8")
        print(f"지문 {len(now):,}개 저장 → {OUT}")
        return
    before = json.loads(OUT.read_text(encoding="utf-8"))
    changed = sorted(k for k in before.keys() | now.keys() if before.get(k) != now.get(k))
    kinds = {}
    for k in changed:
        kinds[k.split(":")[0]] = kinds.get(k.split(":")[0], 0) + 1
    print(f"비교 {len(before):,}개 / 달라진 것 {len(changed)}개 {kinds or ''}")
    for k in changed[:30]:
        print("  ", k)


if __name__ == "__main__":
    main()
