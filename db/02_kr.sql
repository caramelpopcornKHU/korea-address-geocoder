-- 02. 전국 정리 테이블 (kr 스키마). 엔진은 kr만 읽는다.
-- 실행: docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/02_kr.sql
-- 전제: 01_raw.sql 적재 완료. 다음 순서: 03_kr_ri.sql → 04_kr_hjd.sql → 05_kr_daily.sql(날짜별) → 04_kr_hjd.sql 다시
-- 기대 건수 (전체분 2026-11만, 일변동 전): 도로구간 372,458 / 주소 6,427,851 / 빠진주소 230(전부 서울, 내비 건물 없음)
--   중심점없는주소 12,378 / 폐지주소 0 / 지번·건물·건물명은 실행 결과로 확인(이전 실측은 일변동 12-03·04 포함:
--   지번 8,200,977 / 건물 10,718,364 / 건물명 722,493)

-- 다시 실행할 때를 위해 이 스크립트가 만드는 kr 스키마만 지우고 새로 만든다.
DROP SCHEMA IF EXISTS kr CASCADE;
CREATE SCHEMA kr;

CREATE TABLE kr.road (
  road_cd text, emd_seq text, road_nm text, emd_nm text, emd_cd text, sido_nm text, sgg_nm text,
  PRIMARY KEY (road_cd, emd_seq)
);

CREATE TABLE kr.addr (
  mgmt_no     text PRIMARY KEY,
  road_cd     text NOT NULL, emd_seq text NOT NULL,
  ug smallint NOT NULL, bon int NOT NULL, bu int NOT NULL,
  zip text, bldg_nm_sgg text, bldg_nm_reg text, apt_yn text, hjd_nm text,
  center geometry(Point, 5179),
  entr   geometry(Point, 5179),
  retired_on date,
  -- 전국에는 같은 도로코드·번호가 읍면동만 다른 주소가 9건 있다(세종 8, 안성 1. 2026-11 기준).
  -- 그래서 읍면동 일련번호까지 넣어야 고유하다.
  FOREIGN KEY (road_cd, emd_seq) REFERENCES kr.road
);
-- 폐지 주소는 지우지 않고 남기므로(retired_on), 고유키는 폐지되지 않은 주소끼리만 건다.
-- (일변동에서 폐지된 번호를 새 주소가 다시 받을 수 있다)
CREATE UNIQUE INDEX addr_key_live ON kr.addr (road_cd, emd_seq, ug, bon, bu) WHERE retired_on IS NULL;

CREATE TABLE kr.jibun (
  mgmt_no text REFERENCES kr.addr, seq int,
  bjd_cd text NOT NULL, sido_nm text, sgg_nm text, emd_nm text, ri_nm text,
  san boolean NOT NULL, jb_bon int NOT NULL, jb_bu int NOT NULL, is_rep boolean NOT NULL,
  retired_on date,
  PRIMARY KEY (mgmt_no, seq)
);

CREATE TABLE kr.building (
  bldg_mgmt_no text PRIMARY KEY,
  mgmt_no text NOT NULL REFERENCES kr.addr,
  is_rep  boolean NOT NULL,
  use_cls text,
  center  geometry(Point, 5179)
);

INSERT INTO kr.road
SELECT road_cd, emd_seq, road_nm, emd_nm, emd_cd, sido_nm, sgg_nm FROM raw.juso_road;

-- 주소DB 주소 + 부가정보 + 내비 건물(대표) 세 곳에 다 있는 주소만 (강남은 빠진 주소 0개였다)
INSERT INTO kr.addr (mgmt_no, road_cd, emd_seq, ug, bon, bu, zip, bldg_nm_sgg, bldg_nm_reg, apt_yn, hjd_nm, center, entr)
SELECT a.mgmt_no, a.road_cd, a.emd_seq, a.ug::smallint, a.bon::int, a.bu::int,
       i.zip, i.bldg_nm_sgg, i.bldg_nm_reg, i.apt_yn, i.hjd_nm,
       CASE WHEN b.center_x IS NOT NULL THEN ST_SetSRID(ST_MakePoint(b.center_x::float8, b.center_y::float8), 5179) END,
       CASE WHEN b.entr_x   IS NOT NULL THEN ST_SetSRID(ST_MakePoint(b.entr_x::float8,   b.entr_y::float8),   5179) END
FROM raw.kr_juso_addr a
JOIN raw.kr_juso_addinfo i ON i.mgmt_no = a.mgmt_no
JOIN raw.kr_navi_build b   ON b.bldg_mgmt_no = a.mgmt_no;

INSERT INTO kr.jibun (mgmt_no, seq, bjd_cd, sido_nm, sgg_nm, emd_nm, ri_nm, san, jb_bon, jb_bu, is_rep)
SELECT j.mgmt_no, j.seq::int, j.bjd_cd, j.sido_nm, j.sgg_nm, j.emd_nm, j.ri_nm,
       j.san = '1', j.jb_bon::int, j.jb_bu::int, j.rep_yn = '1'
FROM raw.kr_juso_jibun j
WHERE EXISTS (SELECT 1 FROM kr.addr a WHERE a.mgmt_no = j.mgmt_no);

-- 건물 연결. 대표 건물은 관리번호가 주소와 같으므로 그대로 연결하고,
-- 대표가 아닌 건물은 도로명 키(도로코드·지하·본번·부번)로 연결한다.
-- 도로명 키가 두 주소에 걸리는 9건(위 UNIQUE 설명)에서는 대표가 아닌 건물을 연결하지 않는다.
INSERT INTO kr.building
SELECT b.bldg_mgmt_no, a.mgmt_no, true, b.use_cls,
       CASE WHEN b.center_x IS NOT NULL THEN ST_SetSRID(ST_MakePoint(b.center_x::float8, b.center_y::float8), 5179) END
FROM raw.kr_navi_build b JOIN kr.addr a ON a.mgmt_no = b.bldg_mgmt_no;

CREATE TEMP TABLE uniq_key AS
SELECT road_cd, ug, bon, bu, min(mgmt_no) AS mgmt_no FROM kr.addr GROUP BY 1, 2, 3, 4 HAVING count(*) = 1;
CREATE INDEX ON uniq_key (road_cd, ug, bon, bu);

INSERT INTO kr.building
SELECT b.bldg_mgmt_no, k.mgmt_no, false, b.use_cls,
       CASE WHEN b.center_x IS NOT NULL THEN ST_SetSRID(ST_MakePoint(b.center_x::float8, b.center_y::float8), 5179) END
FROM raw.kr_navi_build b
JOIN uniq_key k ON (k.road_cd, k.ug, k.bon, k.bu) = (b.road_cd, b.ug::smallint, b.bon::int, b.bu::int)
ON CONFLICT (bldg_mgmt_no) DO NOTHING;

-- 일별 변동분은 여기서 넣지 않는다. 05_kr_daily.sql로 전체분 기준일 이후 날짜 순서대로 반영한다.

-- 건물명 사전
CREATE TABLE kr.bldg_name AS
SELECT DISTINCT mgmt_no, name_raw,
       regexp_replace(regexp_replace(lower(normalize(name_raw, NFKC)), '[^0-9a-z가-힣]', '', 'g'),
                      '아파트$', '') AS name_key
FROM (
  SELECT mgmt_no, bldg_nm_sgg AS name_raw FROM kr.addr WHERE coalesce(bldg_nm_sgg, '') <> ''
  UNION ALL
  SELECT mgmt_no, bldg_nm_reg FROM kr.addr WHERE coalesce(bldg_nm_reg, '') <> ''
) s;
ALTER TABLE kr.bldg_name ADD COLUMN is_generic boolean;
UPDATE kr.bldg_name SET is_generic =
  name_key ~ '^([가-힣]+동)?(다세대주택|다가구주택|연립주택|단독주택|교회|가로판매대|구두수선대|판매대|수선대)([0-9]+세대)?$'
  OR name_key = '';

-- 인덱스 (강남은 작아서 없어도 됐지만 전국은 필요)
CREATE INDEX ON kr.road (road_nm);
CREATE INDEX ON kr.jibun (emd_nm, jb_bon, jb_bu, san);
CREATE INDEX ON kr.jibun (bjd_cd, san, jb_bon, jb_bu);
CREATE INDEX ON kr.building (mgmt_no);
CREATE INDEX ON kr.building USING gist (center);
CREATE INDEX ON kr.bldg_name (name_key);
ANALYZE kr.road, kr.addr, kr.jibun, kr.building, kr.bldg_name;

-- 확인
SELECT (SELECT count(*) FROM kr.road)                                         AS 도로구간,
       (SELECT count(*) FROM kr.addr)                                         AS 주소,
       (SELECT count(*) FROM raw.kr_juso_addr a
         WHERE NOT EXISTS (SELECT 1 FROM kr.addr k WHERE k.mgmt_no = a.mgmt_no)) AS 빠진주소,
       (SELECT count(*) FROM kr.addr WHERE center IS NULL)                    AS 중심점없는주소,
       (SELECT count(*) FROM kr.addr WHERE retired_on IS NOT NULL)            AS 폐지주소,
       (SELECT count(*) FROM kr.jibun)                                        AS 지번,
       (SELECT count(*) FROM kr.building)                                     AS 건물,
       (SELECT count(*) FROM kr.bldg_name)                                    AS 건물명;

