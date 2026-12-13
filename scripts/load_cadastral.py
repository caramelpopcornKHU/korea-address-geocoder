"""연속지적도(브이월드 '연속지적도형정보', AL_D002) SHP를 raw.cadastral 한 테이블에 적재한다.

python -m scripts.load_cadastral --overwrite 11        # 서울로 시험 (테이블 새로 만듦)
python -m scripts.load_cadastral 26 27 28 ...           # 나머지 시도 이어 붙이기
python -m scripts.load_cadastral --overwrite all        # 전국 한 번에

- 도구: QGIS에 들어 있는 ogr2ogr(GDAL). QGIS 환경(o4w_env.bat)을 거쳐 실행한다.
  QGIS가 다른 곳에 있으면 .env의 QGIS_O4W에 o4w_env.bat 경로를 적는다.
- zip은 풀지 않고 /vsizip/ 으로 바로 읽는다. 큰 시도는 SHP가 여러 개(100만 필지씩)라 전부 붙인다.
- DBF 글자는 CP949. 좌표계는 원본 그대로 EPSG:5186(엔진용 변환은 db/06_kr_parcel.sql에서).
- DB 비밀번호는 .env에서 읽어 환경변수(PGPASSWORD)로만 넘긴다. 화면에 찍지 않는다.
- 행 내용·좌표는 출력하지 않는다. 시도별 SHP 수·기대 필지 수(.shx 크기로 계산)·걸린 시간만 찍는다.
"""
import argparse, os, subprocess, sys, time, zipfile
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw/cadastral"
O4W_DEFAULT = r"C:\Program Files\QGIS 3.40.4\bin\o4w_env.bat"
PG = "PG:host=127.0.0.1 port=5432 dbname=geo user=geo"


def shps(z):
    with zipfile.ZipFile(z) as f:
        infos = {i.filename: i for i in f.infolist()}
    out = []
    for name in sorted(infos):
        if name.lower().endswith(".shp"):
            shx = infos[name[:-4] + ".shx"].file_size
            out.append((name, (shx - 100) // 8))
    return out


def run(src, first):
    mode = ["-overwrite", "-lco", "GEOMETRY_NAME=geom", "-lco", "FID=fid", "-lco", "SPATIAL_INDEX=NONE",
            "-lco", "PRECISION=NO"] if first else ["-append"]
    args = ["ogr2ogr", "-f", "PostgreSQL", PG, f"/vsizip/{src}",
            "-nln", "raw.cadastral", "-nlt", "PROMOTE_TO_MULTI", "-oo", "ENCODING=CP949",
            "-gt", "200000", "--config", "PG_USE_COPY", "YES", *mode]
    o4w = os.environ.get("QGIS_O4W") or O4W_DEFAULT
    cmd = f'"{o4w}" >nul && ' + subprocess.list2cmdline(args)
    r = subprocess.run(f'cmd /s /c "{cmd}"', capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print(r.stderr[-2000:].replace(os.environ.get("PGPASSWORD", "\0"), "***"))
        sys.exit(f"ogr2ogr 실패: {src}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("codes", nargs="+", help="시도 코드(11 26 …) 또는 all")
    ap.add_argument("--overwrite", action="store_true", help="raw.cadastral을 새로 만든다")
    a = ap.parse_args()
    load_dotenv(ROOT / ".env")
    os.environ["PGPASSWORD"] = os.environ["GEO_DB_PASSWORD"]
    zips = sorted(RAW.glob("AL_D002_*_*.zip"))
    if a.codes != ["all"]:
        zips = [z for z in zips if z.name.split("_")[2] in a.codes]
    first, total, t0 = a.overwrite, 0, time.time()
    for z in zips:
        t = time.time()
        parts = shps(z)
        for name, n in parts:
            run(f"{z}/{name}", first)
            first = False
        n = sum(n for _, n in parts)
        total += n
        print(f"{z.name}  SHP {len(parts)}개  기대 {n:,}필지  {time.time() - t:,.0f}초", flush=True)
    print(f"합계 기대 {total:,}필지, {time.time() - t0:,.0f}초")


if __name__ == "__main__":
    main()
