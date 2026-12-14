"""도로명주소 전자지도(juso.go.kr, 시·도별 SHP zip) 원본을 raw.elmap_<레이어> 테이블에 적재한다.

python -m scripts.load_elmap --overwrite 11            # 서울로 시험 (테이블 새로 만듦)
python -m scripts.load_elmap 26 27 28 ...              # 나머지 시도 이어 붙이기
python -m scripts.load_elmap --overwrite all           # 전국 한 번에
python -m scripts.load_elmap --layers entrc --overwrite all   # 레이어 골라서

- 레이어(기본 buld·entrc): 활용가이드 '도로명주소DB 레이아웃' 기준.
    buld  TL_SPBD_BULD   건물 도형(Polygon)  → raw.elmap_buld   고유키 SIG_CD+BUL_MAN_NO, BD_MGT_SN도 중복 없음
    entrc TL_SPBD_ENTRC  출입구(Point)       → raw.elmap_entrc  고유키 SIG_CD+ENT_MAN_NO
    manage TL_SPRD_MANAGE 도로구간(Line), sig·emd·li TL_SCCO_*(Polygon), bas TL_KODIS_BAS(Polygon) 는 2차용.
- 도구: QGIS에 들어 있는 ogr2ogr(GDAL). 연속지적도 적재(scripts/load_cadastral.py)와 같은 방식.
- zip은 풀지 않고 /vsizip/ 으로 바로 읽는다. zip 이름이 한글이라 시도는 zip 안의 폴더 코드(11000 …)로 고른다.
  광주·전남은 '전남광주통합특별시' 한 zip(폴더 12000)이다 → 시도 코드 12.
- DBF 글자는 CP949(.cpg 없음).
- 좌표계: 가이드상 GRS80 UTM-K = EPSG:5179(엔진 좌표계와 같음). .prj는 ITRF2000으로 적혀 있어
  변환 없이 -a_srs EPSG:5179로 지정만 한다.
- 행 내용·좌표는 출력하지 않는다(내비게이션용DB와 같은 이용 조건). 시도·레이어별 기대 건수(.shx 크기로 계산)·
  걸린 시간만 찍는다. DB 비밀번호는 .env에서 읽어 환경변수(PGPASSWORD)로만 넘긴다.
"""
import argparse, os, subprocess, sys, time, zipfile
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/elmap_202611"
O4W_DEFAULT = r"C:\Program Files\QGIS 3.40.4\bin\o4w_env.bat"
PG = "PG:host=127.0.0.1 port=5432 dbname=geo user=geo"

# 약칭 → (SHP 이름, 다중 도형으로 올릴지)
LAYERS = {
    "buld":   ("TL_SPBD_BULD", True),
    "entrc":  ("TL_SPBD_ENTRC", False),
    "manage": ("TL_SPRD_MANAGE", True),
    "sig":    ("TL_SCCO_SIG", True),
    "emd":    ("TL_SCCO_EMD", True),
    "li":     ("TL_SCCO_LI", True),
    "bas":    ("TL_KODIS_BAS", True),
}


def scan(z):
    """zip 안의 시도 폴더 코드(앞 2자리)와 레이어별 기대 건수."""
    with zipfile.ZipFile(z) as f:
        infos = f.infolist()
    dirs = {i.filename.split("/")[0] for i in infos if "/" in i.filename}
    if len(dirs) != 1:
        sys.exit(f"{z.name}: 시도 폴더가 {len(dirs)}개 — 예상과 다름")
    folder = dirs.pop()
    counts = {i.filename.split("/")[-1][:-4]: (i.file_size - 100) // 8
              for i in infos if i.filename.lower().endswith(".shx")}
    return folder, counts


def run(src, table, multi, first):
    mode = ["-overwrite", "-lco", "GEOMETRY_NAME=geom", "-lco", "FID=fid", "-lco", "SPATIAL_INDEX=NONE",
            "-lco", "PRECISION=NO"] if first else ["-append"]
    args = ["ogr2ogr", "-f", "PostgreSQL", PG, f"/vsizip/{src}",
            "-nln", table, "-a_srs", "EPSG:5179", "-oo", "ENCODING=CP949",
            *(["-nlt", "PROMOTE_TO_MULTI"] if multi else []),
            "-gt", "200000", "--config", "PG_USE_COPY", "YES", *mode]
    o4w = os.environ.get("QGIS_O4W") or O4W_DEFAULT
    cmd = f'"{o4w}" >nul && ' + subprocess.list2cmdline(args)
    r = subprocess.run(f'cmd /s /c "{cmd}"', capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-2000:].replace(os.environ.get("PGPASSWORD", "\0"), "***"))
        sys.exit(f"ogr2ogr 실패: {src}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="+", help="시도 코드 앞 2자리(11 26 … 12=전남광주) 또는 all")
    ap.add_argument("--layers", nargs="+", default=["buld", "entrc"], choices=LAYERS)
    ap.add_argument("--overwrite", action="store_true", help="raw.elmap_<레이어>를 새로 만든다")
    ap.add_argument("--dry-run", action="store_true", help="적재하지 않고 고른 zip과 기대 건수만 찍는다")
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    if not a.dry_run:
        os.environ["PGPASSWORD"] = os.environ["GEO_DB_PASSWORD"]

    zips = [(z, *scan(z)) for z in sorted(RAW.glob("*.zip"))]
    if a.codes != ["all"]:
        zips = [t for t in zips if t[1][:2] in a.codes]
        missing = set(a.codes) - {t[1][:2] for t in zips}
        if missing:
            sys.exit(f"zip이 없는 시도 코드: {sorted(missing)}")
    zips.sort(key=lambda t: t[1])

    t0 = time.time()
    for key in a.layers:
        shp, multi = LAYERS[key]
        table, first, total = f"raw.elmap_{key}", a.overwrite, 0
        for z, folder, counts in zips:
            t = time.time()
            n = counts.get(shp)
            if n is None:
                sys.exit(f"{z.name}: {shp} 없음")
            if not a.dry_run:
                run(f"{z}/{folder}/{shp}.shp", table, multi, first)
                first = False
            total += n
            print(f"{table}  {folder}  기대 {n:,}건  {time.time() - t:,.0f}초", flush=True)
        print(f"{table} 합계 기대 {total:,}건", flush=True)
    print(f"끝, {time.time() - t0:,.0f}초")


if __name__ == "__main__":
    main()
