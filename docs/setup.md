# 처음부터 따라 하기: 자료 받기 → DB 구축 → 지오코딩 서버

이 문서대로 빈 PC에서 시작하면 전국 지오코더(주소 → 좌표)와 역지오코더(좌표 → 주소)가 내 PC(127.0.0.1)에서 돈다.
5장까지 하면 이 엔진을 쓰는 택시 호출 시연 화면(강남구, 자율주행차 12대)도 뜬다.
각 단계 끝에 **기대 건수**가 있다. 숫자가 다르면 다음 단계로 넘어가지 말고 원인부터 본다.

> 기준 시점: 주소DB 2026-11 전체분 + 일변동 2026-12-01~08, 내비게이션용DB 2026-11 전체분, 연속지적도 2026-12-08,
> 도로명주소 전자지도 2026-11(파일 날짜 2026-12-01).
> 다른 달 자료를 받으면 기대 건수와 SQL 안의 폴더·파일 이름(`202611` 등)이 달라진다.

## 이 서버를 공개 서비스로 운영할 수 없는 이유

내비게이션용DB 이용 조건(신청할 때 동의한다, 도로명주소 전자지도도 같다):
- 비공개·공개제한 시설을 추가하거나, 인터넷·내비게이션·모바일 등으로 **좌표를 표시할 수 없다.**
- **국외로 반출할 수 없다.** → 좌표가 든 파일·DB·덤프는 내 PC에만 둔다. 해외 클라우드·GitHub·노션에 올리지 않는다.
- 주소정보 기본도로 만든 자료라 측량성과와 관련이 없다.

그래서 DB와 API는 **127.0.0.1에만** 연다(docker-compose.yml, api/main.py에 고정). 저장소에는 코드만 있고 자료(`data/`)는 없다.

---

## 0. 준비물

| 항목 | 확인한 버전 |
|---|---|
| OS | Windows 11 (Docker가 도는 OS면 된다) |
| Docker | Docker Desktop. 이미지 `postgis/postgis:18-3.7` |
| QGIS | 3.40.4 (연속지적도 적재에 안에 든 ogr2ogr을 쓴다. 다른 경로면 `.env`의 `QGIS_O4W`) |
| Python | 3.12 |
| 압축 도구 | 7-Zip (내비게이션용DB가 .7z) |
| Node.js | 26 (npm 11). 5장 택시 시연 화면을 빌드할 때만 |

아래를 하나씩 붙여넣는다.
저장소는 **통째로** 받는다. 폴더 일부만 복사하면 `scripts`·`engine`을 못 찾아 `No module named ...` 오류가 난다.
```powershell
git clone <저장소 주소>
```
```powershell
cd <받은 저장소 폴더>
```
```powershell
conda create -n geo python=3.12
```
```powershell
conda activate geo
```
```powershell
pip install -r requirements.txt
```
```powershell
copy .env.example .env
```
`.env`를 열어 `GEO_DB_PASSWORD`에 비밀번호를 적는다. 나머지 키는 외부 API와 비교할 때와 5장 택시 시연 화면에서만 필요하다
(`VWORLD_API_KEY` 배경지도, `KAKAO_REST_API_KEY` 길찾기).
**`.env`는 절대 GitHub·블로그에 올리지 않는다** (.gitignore에 들어 있다).

---

## 1. 자료 받기

주소DB와 내비게이션용DB는 **주소기반산업지원서비스**(https://business.juso.go.kr)에서, 연속지적도는 **브이월드**(https://www.vworld.kr)에서 받는다.
아래 화면은 2026-12-12에 찍은 것이다. 사이트가 바뀌면 메뉴 이름이 다를 수 있다.

### 1-1. 다운로드 화면 찾기
상단 메뉴 **주소정보 자료제공 → 주소정보 다운로드**.

![주소정보 자료제공 메뉴](img/juso_menu.jpg)

### 1-2. 주소DB 전체분 (2026년 11월)
데이터 종류 **공개하는 주소 (속성)** → 데이터 구분 **주소DB** → 날짜 선택 **전체 · 월별** → **11월**을 누르면 바로 내려받는다(로그인 필요 없음, 약 181MB).
받은 파일: `202611ALLMTCHG00.zip` (브라우저에 따라 `202611_주소DB_전체분.zip`으로 저장될 수 있다).

![주소DB 전체분](img/juso_full_202611.jpg)

### 1-3. 주소DB 일변동 (2026년 12월 1일 ~ 8일)
같은 주소DB에서 날짜 선택 **변동 · 일별** → 12월 달력에서 **1일부터 8일까지 하루씩** 누른다. 날짜마다 zip이 하나씩 내려받아진다.

![주소DB 일변동](img/juso_daily.jpg)

### 1-4. 내비게이션용DB 전체분 (2026년 11월)
데이터 종류 **제공하는 주소 (도형, 좌표)** → 데이터 구분 **내비게이션용DB** → **전체 · 월별** → **11월**.
이 자료는 바로 받을 수 없다. **장바구니 → 신청(로그인 필요) → 승인 후** 마이페이지에서 내려받는다. 신청할 때 이용 조건(맨 위 '공개 서비스로 운영할 수 없는 이유')에 동의한다.

![내비게이션용DB](img/navi_202611.jpg)

### 1-5. 연속지적도 (브이월드)
브이월드 → 공간정보 다운로드 → **연속지적도형정보**(AL_D002). 시·도별 **전체데이터** 16개를 받는다(로그인 필요).

![브이월드 연속지적도 다운로드](img/vworld_cadastral_download_20261211.webp)

### 1-6. 도로명주소 전자지도 (2026년 11월)
역지오코딩의 건물 도형(3-11)과 5장 택시 시연(강남구 경계·도로)에 쓴다.
주소기반산업지원서비스 → 주소정보 다운로드 → 데이터 종류 **제공하는 주소 (도형, 좌표)** → **도로명주소 전자지도** → 시·도별 zip 16개.
내비게이션용DB처럼 **신청 → 승인 후** 받는다(이용 조건 같음). 함께 받는 `도로명주소전자지도활용가이드.pdf`에 열 설명이 있다.
메뉴 이름은 다시 구축하면서 확인해 고친다.

### 1-7. 받은 파일 정리
| 자료 | 어디서 | 파일 | 둘 곳 |
|---|---|---|---|
| 주소DB 전체분 2026-11 | 주소기반산업지원서비스(business.juso.go.kr) → 주소정보 자료제공 → 주소DB, 바로 다운로드 | `202611ALLMTCHG00.zip` | `data/raw/juso_full_202611/` |
| 주소DB 일변동분 12-01~08 | 같은 곳, 일변동 자료를 날짜별로 | `20261201_dailymatchingdata.zip` … `20261208_…` | `data/raw/juso_daily_20261201/` … |
| 내비게이션용DB 전체분 2026-11 | 같은 곳 → 내비게이션용DB **[월전체] 장바구니 → 신청 → 승인 후** 다운로드 | `202611_내비게이션용DB_전체분.7z` | `data/raw/navi_202611/` |
| 연속지적도 | 브이월드(vworld.kr) → 공간정보 다운로드 → **연속지적도형정보**, 시·도별 '전체데이터' 16개 | `AL_D002_11_20261208.zip` … | `data/raw/cadastral/` (풀지 않는다) |
| 도로명주소 전자지도 2026-11 | 주소기반산업지원서비스 → 도로명주소 전자지도, **신청 → 승인 후** 시·도별 16개 | `서울특별시.zip` … `제주특별자치도.zip` | `data/raw/elmap_202611/` (풀지 않는다) |

연속지적도는 측량 효력이 없는 참고용 도면이다. 응답에는 '필지 수준(참고용)'으로만 쓴다.

### 압축 풀기

세 자료 모두 같은 규칙이다: **받은 파일은 자료 폴더에 두고, 푼 파일은 그 아래 `extracted` 폴더에 바로 넣는다.**
압축을 풀면 폴더가 하나 더 생기는 경우가 있다(예: `202611ALLMTCHG00.zip`을 풀면 `202611ALLMTCHG00` 폴더가 생기고 그 안에 txt가 있다).
그때는 **그 폴더 안의 파일을 전부 `extracted`로 옮긴다.** `extracted` 아래에 폴더가 한 겹 더 있으면 SQL이 파일을 찾지 못한다.

| 받은 파일 (둘 곳) | 푼 파일을 넣을 곳 | 넣은 뒤 `extracted`에 바로 보여야 하는 파일 |
|---|---|---|
| `data/raw/juso_full_202611/202611ALLMTCHG00.zip` | `data/raw/juso_full_202611/extracted/` | `개선_도로명코드_전체분.txt`, `주소_서울특별시.txt`, `지번_…`, `부가정보_…` (시·도별) |
| `data/raw/juso_daily_2026120X/2026120X_dailymatchingdata.zip` | `data/raw/juso_daily_2026120X/extracted/` | `AlterD.JUSUMT.(하루 뒤 날짜).MATCHING_*.TXT` 4개 (**파일 이름 날짜가 zip보다 하루 뒤**) |
| `data/raw/navi_202611/202611_내비게이션용DB_전체분.7z` | `data/raw/navi_202611/extracted/` | `match_build_<시도>.txt` 16개 (함께 나오는 `match_jibun_*`, `match_rs_entrc.txt`는 그대로 두어도 되지만 쓰지 않는다) |
| `data/raw/cadastral/AL_D002_*.zip` | 풀지 않는다 | 적재 스크립트가 zip 안의 SHP를 바로 읽는다 |
| `data/raw/elmap_202611/<시도>.zip` | 풀지 않는다 | 적재 스크립트가 zip 안의 SHP를 바로 읽는다 |

모든 텍스트 원본은 **CP949, 구분자 `|`, 머리글 없음**이다.

최종 폴더 모양:
```
data/raw/
  juso_full_202611/202611ALLMTCHG00.zip
  juso_full_202611/extracted/*.txt
  juso_daily_20261201/extracted/AlterD.JUSUMT.20261202.MATCHING_*.TXT   (… 20261208까지)
  navi_202611/extracted/match_build_*.txt
  cadastral/AL_D002_*_20261208.zip
  elmap_202611/서울특별시.zip … (16개)
```

---

## 2. DB 띄우기

DB 컨테이너를 띄운다.
```powershell
docker compose up -d
```
떴는지 확인한다. `accepting connections`가 나오면 된다.
```powershell
docker exec geo-postgis pg_isready
```
SQL 파일들을 컨테이너 안으로 복사한다. **빠뜨리면 3장에서 `/tmp/db/01_raw.sql: No such file or directory`가 난다.**
```powershell
docker cp db geo-postgis:/tmp/
```
복사됐는지 확인한다. SQL 파일 11개(`01_raw.sql` … `10_kr_zone_road.sql`, `check_elmap.sql`)가 보이면 된다.
```powershell
docker exec geo-postgis ls /tmp/db
```
컨테이너를 지웠다 다시 만들면(`docker compose down` → `up`) `/tmp`가 비므로 `docker cp`를 다시 한다.
`docker-compose.yml`은 PostGIS를 127.0.0.1:5432에만 열고, `data/raw`를 컨테이너의 `/data/raw`에 읽기 전용으로 붙인다.
SQL은 컨테이너 안에서 실행한다(원본 경로가 컨테이너 기준 `/data/raw/...`라서).

---

## 3. 적재 (순서대로)

아래 명령을 **위에서부터 하나씩** PowerShell에 붙여넣는다. 모든 명령은 저장소 폴더에서 실행한다.
각 SQL은 끝에 건수 표를 찍는다. 표의 숫자를 **기대**와 비교하고, 다르면 다음으로 넘어가지 않는다.
`ON_ERROR_STOP=1` 때문에 SQL 중간에 오류가 나면 그 자리에서 멈추고 `ERROR:` 줄이 찍힌다. 그 줄을 그대로 기록한다.

### 3-1. 원본 적재 (약 5분)
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/01_raw.sql
```
기대 (마지막 표):

| 도로명코드 | 주소_6428081 | 부가정보_6428081 | 지번_8201080 | 내비건물_10718427 |
|---|---|---|---|---|
| 372458 | 6428081 | 6428081 | 8201080 | 10718427 |

### 3-2. 엔진용 테이블 (kr 스키마)
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/02_kr.sql
```
기대 (일변동 넣기 전): 도로구간 372,458 / 주소 6,427,851 / 빠진주소 230 / 중심점없는주소 12,378 / 폐지주소 0.
지번·건물·건물명은 숫자만 기록해 둔다.

### 3-3. 리 지번 인덱스
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/03_kr_ri.sql
```
기대 (일변동 넣기 전): 리지번_4807454 = 4807454, 동N가지번_167707 = 167707

### 3-4. 행정동 → 법정동 대응표
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/04_kr_hjd.sql
```
기대: 행정동_1376 = 1376

### 3-5. 일변동 반영 (12월 1일 → 8일, 날짜 순서대로)
아래 한 줄이 8일치를 차례로 돌린다. 날짜마다 표가 하나씩, 모두 8개 찍힌다. 중간에 오류가 나면 거기서 멈춘다.
```powershell
foreach ($d in 20261201..20261208) { docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -v day=$d -f /tmp/db/05_kr_daily.sql; if (-not $?) { break } }
```
기대: 표 8개가 모두 찍힘. 마지막(20261208) 표의 사용중_주소 6,428,200 / 폐지_주소 857.
일변동은 공식 가이드([가이드]주소DB 활용방법.pdf 4.2)대로 **전체분 기준일 다음 날부터 하루씩 순서대로** 반영한다.

### 3-6. 행정동 대응표 다시 만들기 (일변동 뒤)
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/04_kr_hjd.sql
```
기대: 행정동_1376 = 1376

### 3-7. 연속지적도 원본 적재 (QGIS의 ogr2ogr, 오래 걸린다)
Python 환경을 켜고 실행한다. 시·도마다 한 줄씩, 모두 16줄이 찍힌다.
```powershell
conda activate geo
```
```powershell
python -m scripts.load_cadastral --overwrite all
```
기대 (마지막 줄): `합계 기대 39,900,730필지`. 걸린 시간도 기록한다.

### 3-8. 엔진용 필지 테이블
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/06_kr_parcel.sql
```
기대: 필지_39900730 = 39900730, 중복_0 = 0

### 3-9. 법정동 코드표
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/07_kr_bjd.sql
```
기대: 법정동코드 18821, 이름여럿_0 = 0

### 3-10. 다 끝난 뒤 한 번에 확인
```powershell
docker exec geo-postgis psql -U geo -d geo -c "SELECT (SELECT count(*) FROM kr.road) AS 도로구간, (SELECT count(*) FROM kr.addr) AS 주소, (SELECT count(*) FROM kr.jibun) AS 지번, (SELECT count(*) FROM kr.building) AS 건물, (SELECT count(*) FROM kr.bldg_name) AS 건물명, (SELECT count(*) FROM kr.hjd_map) AS 행정동, (SELECT count(*) FROM kr.parcel) AS 필지, (SELECT count(*) FROM kr.bjd) AS 법정동"
```
기대 (2026-12-12 기존 DB에서 잰 값):

| 도로구간 | 주소 | 지번 | 건물 | 건물명 | 행정동 | 필지 | 법정동 |
|---|---|---|---|---|---|---|---|
| 372491 | 6429057 | 8203048 | 10718364 | 722627 | 1376 | 39900730 | 18821 |

### 3-11. 전자지도 건물 도형·출입구 원본 적재 (QGIS의 ogr2ogr)
시·도마다 건물·출입구 한 줄씩 찍힌다.
```powershell
python -m scripts.load_elmap --overwrite all
```
기대 (합계 줄): `raw.elmap_buld 합계 기대 10,684,251건`, `raw.elmap_entrc 합계 기대 6,416,196건`.
서울(`11`)로 먼저 시험해 볼 수 있다: 건물 590,795 / 출입구 523,103.

적재 검증(집계만 찍는다. 전국은 `'%'`):
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -v sido="'%'" -f /tmp/db/check_elmap.sql
```

### 3-12. 엔진용 건물 도형 테이블
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/08_kr_bldg_shape.sql
```
기대: 건물_10684251 = 10684251, 도형오류_0 = 0, 빈도형_0 = 0. 지하공중·kr에없음은 숫자만 기록한다.

### 3-13. 택시 시연용: 서울 경계·도로구간 원본 (서울만, 몇 초)
```powershell
python -m scripts.load_elmap --layers sig emd manage --overwrite 11
```
기대: `raw.elmap_sig 25건`, `raw.elmap_emd 467건`, `raw.elmap_manage 66,651건`.

### 3-14. 택시 시연용: 강남구 서비스 지역과 도로 위 대기 지점
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/09_kr_zone.sql
```
```powershell
docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/10_kr_zone_road.sql
```
확인:
```powershell
docker exec geo-postgis psql -U geo -d geo -c "SELECT (SELECT count(*) FROM kr.zone) AS 서비스지역, (SELECT count(*) FROM kr.zone_emd) AS 동, (SELECT count(*) FROM kr.zone_road) AS 도로, (SELECT count(*) FROM kr.zone_spot) AS 대기지점"
```
기대: 서비스지역 1, 동 14, 도로 1813, 대기지점 8387.
도로구간 코드(`ROA_CLS_SE` 1 고속도로 / 2 대로 / 3 로 / 4 길)는 활용가이드의 도로구간 스키마를 따른다.


---

## 4. 확인

Python 환경이 꺼져 있으면 먼저 켠다.
```powershell
conda activate geo
```
테스트:
```powershell
python -m pytest -q
```
기대: 마지막 줄 `201 passed`.

API 서버 켜기 (켜 둔 채로 다음을 본다. 끌 때는 Ctrl+C):
```powershell
python -m api.main
```
브라우저 주소창에 붙여넣는다:
- 지오코딩: `http://127.0.0.1:8000/geocode?q=테헤란로 152`
- 역지오코딩: `http://127.0.0.1:8000/reverse?lat=37.5003&lon=127.0364`
- 전체 API 문서: `http://127.0.0.1:8000/docs`

기대: 지오코딩은 `"status": "ok"`와 좌표(`center`)가 나온다.

응답에는 좌표(`center`, `entrance`)와 함께 정밀도 표시가 붙는다:
- `level`: ROAD(도로명) / JIBUN(지번) / LOT(같은 지번 여러 건물) / PARCEL(건물 없는 땅, 참고용) / NAME(건물명)
- `flags`: UNDERGROUND, TYPO, ADMIN_DONG 등 입력을 어떻게 읽었는지
- 답을 못 하면 `reason_code`: SAME_LOT, MULTI_REGION, NOT_IN_DB 등

엔진 구조와 찾는 순서는 [engine.md](engine.md)에 있다.

---

## 5. 택시 호출 시연 화면 (선택)

이 엔진을 실제 서비스처럼 써 보는 화면이다. 강남구 안에서 출발·도착을 핀으로 고르면(역지오코딩) 자율주행차 12대 중 가까운 3대에서
카카오 길찾기로 가장 빨리 오는 차가 배정된다. 왼쪽 조작판(승객 추가·빨리감기) | 가운데 관제 | 오른쪽 이용자 화면.

필요한 것: 3-13·3-14 적재, `.env`의 `VWORLD_API_KEY`(브이월드 배경지도), `KAKAO_REST_API_KEY`(카카오모빌리티 길찾기), Node.js.

화면 빌드(처음 한 번, 화면 코드를 고칠 때마다):
```powershell
cd web
```
```powershell
npm install
```
```powershell
npm run build
```
```powershell
cd ..
```
빌드 결과는 `api/static`에 들어가고, FastAPI가 `/app`으로 함께 띄운다. API 서버를 켠 뒤(4장) 브라우저에서 연다:
- `http://127.0.0.1:8000/app/`

화면 코드를 고치면서 볼 때는 API 서버를 켠 채로 다른 창에서 `cd web` → `npm run dev` → `http://127.0.0.1:5173/app/`
(API 요청은 8000으로 넘긴다).

이 화면도 127.0.0.1에서만 연다. 경로·시간·요금은 카카오모빌리티 길찾기 결과이고, 차·손님은 화면 안의 시뮬레이션이다.

---

## 이미 DB가 있는 PC에서 처음부터 다시 구축해 볼 때

지금 DB를 지우지 않고 **다른 볼륨**에 새로 만든다. 볼륨 이름은 `.env`의 `GEO_PGDATA_VOLUME`으로 정한다(비우면 `geodataproject_pgdata`).
전국 DB는 볼륨 하나에 50GB 넘게 차지하므로 디스크 여유를 먼저 본다.

새 볼륨으로 바꾸기:
```powershell
docker compose down
```
`.env`에 한 줄 추가: `GEO_PGDATA_VOLUME=geo_pgdata_rebuild`
```powershell
docker compose up -d
```
```powershell
docker volume ls
```
```powershell
docker cp db geo-postgis:/tmp/
```
`docker compose down`은 컨테이너만 지우고 볼륨은 남긴다. `docker volume ls`에 `geodataproject_pgdata`(예전)와 `geo_pgdata_rebuild`(새것)가 둘 다 보여야 한다.
그다음 3장 순서대로 적재한다.

예전 DB와 응답이 같은지 비교하기 (적재와 확인이 끝난 뒤):
```powershell
python -m eval.snapshot check
```
예전 DB에서 `python -m eval.snapshot save`로 저장해 둔 `eval/results/snapshot.json`과 비교한다. 기대: 달라진 것 0.

예전 DB로 돌아가기:
```powershell
docker compose down
```
`.env`에서 `GEO_PGDATA_VOLUME` 줄을 지우고
```powershell
docker compose up -d
```

---

## 공개할 때 빼는 것

- `data/` 전체(원본, 시험지), `.env`, DB 덤프, `eval/results/`, `logs/`, 외부 API 응답 원문.
- 공개해도 되는 것: 코드(`engine/`, `api/`, `eval/`, `scripts/`, `db/`, `tests/`), `docs/`, 집계 결과.
