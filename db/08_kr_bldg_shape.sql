-- 08. 도로명주소 전자지도 건물 도형 → 엔진용 건물 도형 테이블 kr.bldg_shape (역지오코딩에서 '점이 든 건물'을 찾기 위한 자료)
-- 실행: python -m scripts.load_elmap --overwrite all      (원본 SHP → raw.elmap_buld·raw.elmap_entrc, QGIS ogr2ogr)
--       docker cp db geo-postgis:/tmp/
--       docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/08_kr_bldg_shape.sql
-- 전제: raw.elmap_buld (juso.go.kr 도로명주소 전자지도, 16개 시·도 zip, 파일 날짜 2026-12-01).
--       이용 조건은 내비게이션용DB와 같다 → 도형·좌표는 출력하지 않는다.
-- 원본 열(활용가이드 '도로명주소DB 레이아웃'): bd_mgt_sn 이전건물관리번호(25자리, 주소DB·내비DB의 건물관리번호와 같음),
--          sig_cd+bul_man_no 고유키, eqb_man_sn 건물군일련번호,
--          buld_se_cd 건물구분(0 지상, 1 지하, 2 공중 — 실제로는 3도 69건), bul_dpn_se 건물종속구분(M 주건물, S 종속건물)
-- 내용: 건물관리번호를 키로, 도형은 원본 좌표계 그대로(EPSG:5179 = 엔진 좌표계, 변환 없음).
--       원본 도형 오류(자기 교차 등, 전국 1,987건)는 ST_MakeValid로 고치고 면(Polygon)만 남긴다.
--       지하·공중 건물은 지상 건물과 겹치므로 열(above_ground)로 구분해 둔다(역지오코딩에서 지상을 먼저 본다).
-- 기대: 10,684,251건, 건물관리번호 중복 0, 고친 뒤 도형 오류 0, 빈 도형 0,
--       kr.building에 없는 건물 63건(2026-12-14 실측, 지울 일은 아니라 외래키는 걸지 않는다)

-- ST_IsValid·ST_MakeValid는 도형 오류마다 좌표가 든 NOTICE를 찍는다 → 끈다.
SET client_min_messages = warning;

DROP TABLE IF EXISTS kr.bldg_shape;
CREATE TABLE kr.bldg_shape AS
SELECT bd_mgt_sn                              AS bldg_mgmt_no,
       sig_cd,
       bul_man_no,
       eqb_man_sn,
       coalesce(buld_se_cd, '0') = '0'        AS above_ground,
       bul_dpn_se = 'M'                       AS is_main,
       CASE WHEN ST_IsValid(geom) THEN geom
            ELSE ST_Multi(ST_CollectionExtract(ST_MakeValid(geom), 3)) END
         ::geometry(MultiPolygon, 5179)       AS geom
FROM raw.elmap_buld;

ALTER TABLE kr.bldg_shape ADD PRIMARY KEY (bldg_mgmt_no);
CREATE INDEX bldg_shape_geom_idx ON kr.bldg_shape USING gist (geom);
ANALYZE kr.bldg_shape;

SELECT count(*)                                                    AS 건물_10684251,
       count(*) FILTER (WHERE NOT ST_IsValid(geom))                AS 도형오류_0,
       count(*) FILTER (WHERE geom IS NULL OR ST_IsEmpty(geom))    AS 빈도형_0,
       count(*) FILTER (WHERE NOT above_ground)                    AS 지하공중,
       count(*) FILTER (WHERE k.bldg_mgmt_no IS NULL)              AS kr에없음_63
FROM kr.bldg_shape s
LEFT JOIN kr.building k USING (bldg_mgmt_no);
