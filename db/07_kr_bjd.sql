-- 07. 법정동 코드 ↔ 이름 표 kr.bjd (연속지적도의 법정동명에서 만든다)
-- 실행: docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/07_kr_bjd.sql
-- 전제: raw.cadastral (06_kr_parcel.sql 참고)
-- 왜: 주소DB(kr.jibun)는 건물이 있는 지번만 있어서, 건물이 하나도 없는 리·동의 이름→코드를 모른다.
--     연속지적도는 모든 필지에 법정동코드(a2)와 법정동명(a3, 예 '경기도 용인시 처인구 원삼면 사암리')이 있다.
-- 나누기: 첫 낱말 = 시도, 마지막 낱말이 '…리'이고 그 앞이 읍·면이면 리 + 읍면, 아니면 마지막 낱말 = 읍면동,
--         가운데 = 시군구(예 '용인시 처인구').
-- 기대: 법정동 코드 18,821개, 코드 하나에 이름 하나(이름 없는 코드 1개: 4450036029), 세종은 시군구 없음
--       (2026-12-11 실측. 세종 이름은 띄어쓰기가 두 칸이라 공백 여러 개로 나눈다)

DROP TABLE IF EXISTS kr.bjd;
CREATE TABLE kr.bjd AS
WITH n AS (
  SELECT a2 AS bjd_cd, min(a3) AS name, count(DISTINCT a3) AS n_names
  FROM raw.cadastral GROUP BY a2
), t AS (
  SELECT bjd_cd, name, n_names, regexp_split_to_array(btrim(name), '\s+') AS w FROM n
)
SELECT bjd_cd, name, n_names,
       w[1] AS sido_nm,
       CASE WHEN has_ri THEN array_to_string(w[2:cardinality(w) - 2], ' ')
            ELSE array_to_string(w[2:cardinality(w) - 1], ' ') END AS sgg_nm,
       CASE WHEN has_ri THEN w[cardinality(w) - 1] ELSE w[cardinality(w)] END AS emd_nm,
       CASE WHEN has_ri THEN w[cardinality(w)] ELSE '' END AS ri_nm
FROM (SELECT *, cardinality(w) >= 3 AND w[cardinality(w)] ~ '리(\([^)]*\))?$' AND w[cardinality(w) - 1] ~ '(읍|면)$' AS has_ri FROM t) x;

ALTER TABLE kr.bjd ADD PRIMARY KEY (bjd_cd);
CREATE INDEX bjd_emd_idx ON kr.bjd (emd_nm);
CREATE INDEX bjd_ri_idx ON kr.bjd (ri_nm);
ANALYZE kr.bjd;

SELECT count(*) AS 법정동코드, count(*) FILTER (WHERE n_names > 1) AS 이름여럿_0,
       count(*) FILTER (WHERE ri_nm <> '') AS 리, count(*) FILTER (WHERE sgg_nm = '') AS 시군구없음_세종
FROM kr.bjd;
