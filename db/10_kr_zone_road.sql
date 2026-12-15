-- 택시 데모: 서비스 지역(강남구) 안 도로 위 빈 차 대기 지점
-- 입력: raw.elmap_manage (도로명주소 전자지도 도로구간 TL_SPRD_MANAGE, EPSG:5179)
--       python -m scripts.load_elmap --layers manage --overwrite 11
--       kr.zone, kr.zone_emd (09_kr_zone.sql)
-- 코드(전자지도 스키마): ROA_CLS_SE 1 고속도로 / 2 대로 / 3 로 / 4 길, ROAD_BT 도로폭(m)
-- 차가 서서 기다릴 수 없는 길은 뺀다:
--   고속도로, 자동차전용도로(올림픽대로·동부간선도로), 지하도로, 폭 4m 미만,
--   자전거길·지하철역 통로·승강장·한강공원길(이름으로)
-- 대기 지점: 남은 도로를 강남구 경계로 자르고 약 50m마다 점. 어느 동인지 함께.
-- 이용 조건: 좌표는 localhost 화면에만 그린다.
SET client_min_messages = warning;

DROP TABLE IF EXISTS kr.zone_spot;
DROP TABLE IF EXISTS kr.zone_road;

CREATE TABLE kr.zone_road AS
SELECT z.zone_id, m.sig_cd, m.rds_man_no, m.rn, m.roa_cls_se, m.road_bt,
       ST_Multi(ST_CollectionExtract(ST_Intersection(m.geom, z.geom), 2))::geometry(MultiLineString, 5179) AS geom
FROM raw.elmap_manage m JOIN kr.zone z ON m.sig_cd = z.sig_cd
WHERE m.roa_cls_se IN ('2', '3', '4')
  AND m.road_bt >= 4
  AND m.rn NOT IN ('올림픽대로', '동부간선도로')
  AND m.rn !~ '(지하도로|자전거길|통로|승강장|한강공원길)'
  AND ST_Intersects(m.geom, z.geom);

DELETE FROM kr.zone_road WHERE ST_IsEmpty(geom);

-- 약 50m마다 점(구간이 50m보다 짧으면 가운데 한 점)
CREATE TABLE kr.zone_spot AS
WITH parts AS (
  SELECT r.zone_id, r.rn, r.roa_cls_se, (ST_Dump(r.geom)).geom AS g FROM kr.zone_road r
), pts AS (
  SELECT zone_id, rn, roa_cls_se,
         ST_LineInterpolatePoint(g, CASE WHEN n = 1 THEN 0.5 ELSE (i - 0.5) / n END) AS geom
  FROM parts, LATERAL (SELECT greatest(1, floor(ST_Length(g) / 50))::int AS n) k,
       LATERAL generate_series(1, k.n) AS i
)
SELECT row_number() OVER () AS spot_id, p.zone_id, e.emd_cd, p.rn, p.roa_cls_se,
       p.geom::geometry(Point, 5179) AS geom,
       ST_Transform(p.geom, 4326)::geometry(Point, 4326) AS geom_view
FROM pts p JOIN kr.zone_emd e ON e.zone_id = p.zone_id AND ST_Intersects(e.geom, p.geom);

ALTER TABLE kr.zone_spot ADD PRIMARY KEY (spot_id);
CREATE INDEX ON kr.zone_spot (zone_id, emd_cd);
ANALYZE kr.zone_road;
ANALYZE kr.zone_spot;
