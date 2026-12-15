-- 택시 데모의 서비스 지역: 강남구 경계와 그 안의 법정동(구역)별 건물 수
-- 입력: raw.elmap_sig, raw.elmap_emd (도로명주소 전자지도 TL_SCCO_SIG·TL_SCCO_EMD, EPSG:5179)
--       python -m scripts.load_elmap --layers sig emd --overwrite 11
--       kr.bldg_shape (08_kr_bldg_shape.sql)
-- 쓰임: /zone API → 화면 오버레이('서비스 지역 밖' 판정), 빈 차 목표 대수(동별 건물 수에 비례, 수요 대용)
-- 이용 조건: 경계 좌표는 localhost 화면에만 그린다(내비게이션용DB·전자지도와 같은 조건).
SET client_min_messages = warning;

DROP TABLE IF EXISTS kr.zone_emd;
DROP TABLE IF EXISTS kr.zone;

-- 서비스 지역(지금은 강남구 하나). geom: 판정용 원본, geom_view: 화면용(약 5m 단순화, 경위도)
CREATE TABLE kr.zone AS
SELECT 'gangnam'::text AS zone_id,
       s.sig_kor_nm AS name,
       s.sig_cd,
       ST_Multi(ST_MakeValid(s.geom))::geometry(MultiPolygon, 5179) AS geom,
       ST_Transform(ST_Multi(ST_SimplifyPreserveTopology(ST_MakeValid(s.geom), 5)), 4326)::geometry(MultiPolygon, 4326) AS geom_view
FROM raw.elmap_sig s
WHERE s.sig_cd = '11680';

ALTER TABLE kr.zone ADD PRIMARY KEY (zone_id);

-- 구역(법정동). n_bldg: 지상 주건물 중 대표점이 그 동 안에 있는 것
CREATE TABLE kr.zone_emd AS
WITH e AS (
  SELECT z.zone_id, m.emd_cd, m.emd_kor_nm AS name,
         ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_Intersection(ST_MakeValid(m.geom), z.geom)), 3))::geometry(MultiPolygon, 5179) AS geom
  FROM raw.elmap_emd m JOIN kr.zone z ON left(m.emd_cd, 5) = z.sig_cd
)
SELECT e.zone_id, e.emd_cd, e.name, e.geom,
       ST_Transform(ST_Multi(ST_SimplifyPreserveTopology(e.geom, 5)), 4326)::geometry(MultiPolygon, 4326) AS geom_view,
       (SELECT count(*) FROM kr.bldg_shape b
         WHERE b.sig_cd = left(e.emd_cd, 5) AND b.is_main AND b.above_ground
           AND ST_Intersects(e.geom, ST_PointOnSurface(b.geom))) AS n_bldg
FROM e;

ALTER TABLE kr.zone_emd ADD PRIMARY KEY (emd_cd);
CREATE INDEX ON kr.zone USING gist (geom);
CREATE INDEX ON kr.zone_emd USING gist (geom);
ANALYZE kr.zone;
ANALYZE kr.zone_emd;
