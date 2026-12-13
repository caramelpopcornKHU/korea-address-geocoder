-- 06. 연속지적도 → 엔진용 필지 테이블 kr.parcel (번지수·건물 없는 땅에 답하기 위한 자료)
-- 실행: python -m scripts.load_cadastral --overwrite all      (원본 SHP → raw.cadastral, QGIS ogr2ogr)
--       docker cp db geo-postgis:/tmp/
--       docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/06_kr_parcel.sql
-- 전제: raw.cadastral (브이월드 '연속지적도형정보' AL_D002, 16개 시·도 '전체데이터', 기준일 2026-12-08)
-- 원본 열: a1 고유번호(PNU 19자리 = 법정동코드10 + 산여부1(1 일반, 2 산) + 본번4 + 부번4),
--          a2 법정동코드, a4 지번, a5 지번지목부호(지번 + 지목 글자), a6 데이터기준일자, a7 원천시도시군구코드
-- 내용: 주소DB(kr.jibun)와 같은 지번 키(법정동코드·산·본번·부번)로 나누고, 지목·넓이를 붙인다.
--       경계와 대표점은 엔진 좌표계(EPSG:5179)로 바꾼다. 대표점은 필지 안에 반드시 들어가는 점(ST_PointOnSurface).
--       측량 효력이 없는 참조용 도면이다 → 응답에는 '필지 수준(참고용)'으로만 쓴다.
-- 기대: 39,900,730필지, 고유번호 중복 0 (2026-12-11 .shx 크기로 센 값)

DROP TABLE IF EXISTS kr.parcel;
CREATE TABLE kr.parcel AS
SELECT a1                                   AS pnu,
       substr(a1, 1, 10)                    AS bjd_cd,
       substr(a1, 11, 1) = '2'              AS san,
       substr(a1, 12, 4)::int               AS jb_bon,
       substr(a1, 16, 4)::int               AS jb_bu,
       substring(a5 from '[가-힣]+$')       AS jimok,
       ST_Area(geom)::real                  AS area_m2,
       a6                                   AS base_date,
       ST_Transform(geom, 5179)             AS geom,
       ST_Transform(ST_PointOnSurface(geom), 5179) AS pt
FROM raw.cadastral;

ALTER TABLE kr.parcel ADD PRIMARY KEY (pnu);
CREATE INDEX parcel_key_idx ON kr.parcel (bjd_cd, san, jb_bon, jb_bu);
CREATE INDEX parcel_geom_idx ON kr.parcel USING gist (geom);
ANALYZE kr.parcel;

SELECT count(*) AS 필지_39900730, count(*) - count(DISTINCT pnu) AS 중복_0,
       count(*) FILTER (WHERE jimok IS NULL) AS 지목없음
FROM kr.parcel;
