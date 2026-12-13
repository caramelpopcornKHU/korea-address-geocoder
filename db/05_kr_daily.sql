-- 05. 전국 주소DB 일변동 하루치 반영 (kr 스키마)
--
-- 규칙: 공식 가이드 [가이드]주소DB 활용방법.pdf 4.2 '일변동 자료 현행화'
--   - 최신 전체분을 구축한 뒤, 그 기준일 이후의 일변동을 날짜 순서대로 반영한다.
--   - 도로명코드(MATCHING_ROAD): 키가 없으면 INSERT, 있으면 UPDATE.
--   - 주소·지번·부가정보(MATCHING_JUSO·JIBUN·ADDINFO): 변경사유 31 신규=추가, 34 변경=갱신, 63 폐지=삭제.
--     우리는 폐지를 지우지 않고 retired_on(폐지일)만 표시한다(엔진은 retired_on IS NULL만 쓴다).
-- 좌표: 내비게이션용DB는 한 달에 한 번이라, 새 주소는 다음 달까지 center·entr가 비어 있다
--   → 엔진은 '주소는 찾았지만 좌표 없음'(no_coords)으로 답한다.
--
-- 준비: zip을 data/raw/juso_daily_YYYYMMDD/extracted/ 아래에 푼다.
--   zip 안 파일 이름의 날짜는 하루 뒤(20261201 zip → AlterD.JUSUMT.20261202.*)라 파일은 패턴으로 찾는다.
--   변동이 없는 날은 파일 안에 'No Data'만 있다 → '|'가 있는 줄만 읽는다.
-- 실행(전체분 2026-11 기준이면 20261201부터, 하루씩 순서대로):
--   docker cp db geo-postgis:/tmp/
--   for d in 20261201 20261202 20261203 20261204 20261205 20261206 20261207 20261208; do
--     docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -v day=$d -f /tmp/db/05_kr_daily.sql || break
--   done
--   그다음 04_kr_hjd.sql을 다시 돌린다(행정동 대응표).
-- 같은 날짜를 두 번 돌려도 결과는 같다(값 덮어쓰기, 폐지일은 비어 있을 때만 채움).

\set dir '/data/raw/juso_daily_' :day '/extracted/'
\set f_road    'cat ' :dir '*MATCHING_ROAD.TXT | grep -a "|" || true'
\set f_juso    'cat ' :dir '*MATCHING_JUSO.TXT | grep -a "|" || true'
\set f_jibun   'cat ' :dir '*MATCHING_JIBUN.TXT | grep -a "|" || true'
\set f_addinfo 'cat ' :dir '*MATCHING_ADDINFO.TXT | grep -a "|" || true'

-- 하루치를 담을 임시 적재 테이블 (원본 전체분 테이블과 같은 열 + 변경사유)
CREATE TABLE IF NOT EXISTS raw.kr_dd_road    (LIKE raw.juso_road);
CREATE TABLE IF NOT EXISTS raw.kr_dd_juso    (LIKE raw.kr_juso_addr);
CREATE TABLE IF NOT EXISTS raw.kr_dd_jibun   (LIKE raw.kr_juso_jibun);
ALTER TABLE raw.kr_dd_jibun   ADD COLUMN IF NOT EXISTS chg_cd text;
CREATE TABLE IF NOT EXISTS raw.kr_dd_addinfo (LIKE raw.kr_juso_addinfo);
ALTER TABLE raw.kr_dd_addinfo ADD COLUMN IF NOT EXISTS chg_cd text;
TRUNCATE raw.kr_dd_road, raw.kr_dd_juso, raw.kr_dd_jibun, raw.kr_dd_addinfo;

COPY raw.kr_dd_road    FROM PROGRAM :'f_road'    WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01');
COPY raw.kr_dd_juso    FROM PROGRAM :'f_juso'    WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01');
COPY raw.kr_dd_jibun   FROM PROGRAM :'f_jibun'   WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01');
COPY raw.kr_dd_addinfo FROM PROGRAM :'f_addinfo' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01');

SELECT :'day' AS 날짜,
       (SELECT count(*) FROM raw.kr_dd_road) AS 도로명코드,
       (SELECT count(*) FROM raw.kr_dd_juso WHERE chg_cd = '31') AS 주소_신규,
       (SELECT count(*) FROM raw.kr_dd_juso WHERE chg_cd = '34') AS 주소_변경,
       (SELECT count(*) FROM raw.kr_dd_juso WHERE chg_cd = '63') AS 주소_폐지,
       (SELECT count(*) FROM raw.kr_dd_jibun) AS 지번,
       (SELECT count(*) FROM raw.kr_dd_addinfo) AS 부가정보;

BEGIN;

-- 1) 도로명코드: 없으면 추가, 있으면 갱신 (주소 신규·변경이 새 도로를 가리킬 수 있어 먼저 한다)
INSERT INTO kr.road (road_cd, emd_seq, road_nm, emd_nm, emd_cd, sido_nm, sgg_nm)
SELECT DISTINCT ON (road_cd, emd_seq) road_cd, emd_seq, road_nm, emd_nm, emd_cd, sido_nm, sgg_nm
FROM raw.kr_dd_road
ORDER BY road_cd, emd_seq
ON CONFLICT (road_cd, emd_seq) DO UPDATE
SET road_nm = EXCLUDED.road_nm, emd_nm = EXCLUDED.emd_nm, emd_cd = EXCLUDED.emd_cd,
    sido_nm = EXCLUDED.sido_nm, sgg_nm = EXCLUDED.sgg_nm;

-- 2) 주소 폐지(63) → 폐지일 표시 (먼저 해야 같은 번호를 새 주소가 받을 수 있다)
UPDATE kr.addr a SET retired_on = to_date(:'day', 'YYYYMMDD')
FROM raw.kr_dd_juso d
WHERE d.mgmt_no = a.mgmt_no AND d.chg_cd = '63' AND a.retired_on IS NULL;

-- 3) 주소 변경(34) → 도로·번호 갱신. 도로가 없거나 다른 사용 중 주소가 그 번호를 갖고 있으면 건너뛴다(아래 확인에 건수).
UPDATE kr.addr a
SET road_cd = d.road_cd, emd_seq = d.emd_seq, ug = d.ug::smallint, bon = d.bon::int, bu = d.bu::int
FROM raw.kr_dd_juso d
WHERE d.mgmt_no = a.mgmt_no AND d.chg_cd = '34'
  AND EXISTS (SELECT 1 FROM kr.road r WHERE (r.road_cd, r.emd_seq) = (d.road_cd, d.emd_seq))
  AND NOT EXISTS (SELECT 1 FROM kr.addr o WHERE o.retired_on IS NULL AND o.mgmt_no <> d.mgmt_no
                  AND (o.road_cd, o.emd_seq, o.ug, o.bon, o.bu) = (d.road_cd, d.emd_seq, d.ug::smallint, d.bon::int, d.bu::int))
  AND (a.road_cd, a.emd_seq, a.ug, a.bon, a.bu) IS DISTINCT FROM (d.road_cd, d.emd_seq, d.ug::smallint, d.bon::int, d.bu::int);

-- 4) 주소 신규(31) → 추가(부가정보 31과 함께). 좌표는 비어 있다. 이미 있는 관리번호면(재부여) 값을 덮고 폐지를 푼다.
INSERT INTO kr.addr (mgmt_no, road_cd, emd_seq, ug, bon, bu, zip, bldg_nm_sgg, bldg_nm_reg, apt_yn, hjd_nm)
SELECT d.mgmt_no, d.road_cd, d.emd_seq, d.ug::smallint, d.bon::int, d.bu::int,
       i.zip, i.bldg_nm_sgg, i.bldg_nm_reg, i.apt_yn, i.hjd_nm
FROM raw.kr_dd_juso d
LEFT JOIN raw.kr_dd_addinfo i ON i.mgmt_no = d.mgmt_no AND i.chg_cd = '31'
WHERE d.chg_cd = '31'
  AND EXISTS (SELECT 1 FROM kr.road r WHERE (r.road_cd, r.emd_seq) = (d.road_cd, d.emd_seq))
  AND NOT EXISTS (SELECT 1 FROM kr.addr o WHERE o.retired_on IS NULL AND o.mgmt_no <> d.mgmt_no
                  AND (o.road_cd, o.emd_seq, o.ug, o.bon, o.bu) = (d.road_cd, d.emd_seq, d.ug::smallint, d.bon::int, d.bu::int))
ON CONFLICT (mgmt_no) DO UPDATE
SET road_cd = EXCLUDED.road_cd, emd_seq = EXCLUDED.emd_seq, ug = EXCLUDED.ug, bon = EXCLUDED.bon, bu = EXCLUDED.bu,
    zip = coalesce(EXCLUDED.zip, kr.addr.zip), bldg_nm_sgg = coalesce(EXCLUDED.bldg_nm_sgg, kr.addr.bldg_nm_sgg),
    bldg_nm_reg = coalesce(EXCLUDED.bldg_nm_reg, kr.addr.bldg_nm_reg), apt_yn = coalesce(EXCLUDED.apt_yn, kr.addr.apt_yn),
    hjd_nm = coalesce(EXCLUDED.hjd_nm, kr.addr.hjd_nm), retired_on = NULL;

-- 5) 부가정보 변경(34) → 우편번호·건물명·행정동·공동주택여부 갱신
UPDATE kr.addr a
SET zip = i.zip, bldg_nm_sgg = i.bldg_nm_sgg, bldg_nm_reg = i.bldg_nm_reg, apt_yn = i.apt_yn, hjd_nm = i.hjd_nm
FROM raw.kr_dd_addinfo i
WHERE i.mgmt_no = a.mgmt_no AND i.chg_cd = '34';

-- 6) 지번: 폐지(63) → 변경(34) → 신규(31) 순서. 키는 (관리번호, 일련번호).
UPDATE kr.jibun j SET retired_on = to_date(:'day', 'YYYYMMDD')
FROM raw.kr_dd_jibun d
WHERE (j.mgmt_no, j.seq) = (d.mgmt_no, d.seq::int) AND d.chg_cd = '63' AND j.retired_on IS NULL;

UPDATE kr.jibun j
SET bjd_cd = d.bjd_cd, sido_nm = d.sido_nm, sgg_nm = d.sgg_nm, emd_nm = d.emd_nm, ri_nm = d.ri_nm,
    san = d.san = '1', jb_bon = d.jb_bon::int, jb_bu = d.jb_bu::int, is_rep = d.rep_yn = '1'
FROM raw.kr_dd_jibun d
WHERE (j.mgmt_no, j.seq) = (d.mgmt_no, d.seq::int) AND d.chg_cd = '34';

INSERT INTO kr.jibun (mgmt_no, seq, bjd_cd, sido_nm, sgg_nm, emd_nm, ri_nm, san, jb_bon, jb_bu, is_rep)
SELECT d.mgmt_no, d.seq::int, d.bjd_cd, d.sido_nm, d.sgg_nm, d.emd_nm, d.ri_nm,
       d.san = '1', d.jb_bon::int, d.jb_bu::int, d.rep_yn = '1'
FROM raw.kr_dd_jibun d
WHERE d.chg_cd = '31' AND EXISTS (SELECT 1 FROM kr.addr a WHERE a.mgmt_no = d.mgmt_no)
ON CONFLICT (mgmt_no, seq) DO UPDATE
SET bjd_cd = EXCLUDED.bjd_cd, sido_nm = EXCLUDED.sido_nm, sgg_nm = EXCLUDED.sgg_nm, emd_nm = EXCLUDED.emd_nm,
    ri_nm = EXCLUDED.ri_nm, san = EXCLUDED.san, jb_bon = EXCLUDED.jb_bon, jb_bu = EXCLUDED.jb_bu,
    is_rep = EXCLUDED.is_rep, retired_on = NULL;

-- 7) 건물명 사전: 오늘 바뀐 주소만 다시 만든다 (02_kr.sql과 같은 규칙)
CREATE TEMP TABLE touched ON COMMIT DROP AS
SELECT mgmt_no FROM raw.kr_dd_juso UNION SELECT mgmt_no FROM raw.kr_dd_addinfo;

DELETE FROM kr.bldg_name n USING touched t WHERE n.mgmt_no = t.mgmt_no;

INSERT INTO kr.bldg_name (mgmt_no, name_raw, name_key)
SELECT DISTINCT mgmt_no, name_raw,
       regexp_replace(regexp_replace(lower(normalize(name_raw, NFKC)), '[^0-9a-z가-힣]', '', 'g'), '아파트$', '')
FROM (
  SELECT a.mgmt_no, a.bldg_nm_sgg AS name_raw FROM kr.addr a JOIN touched t USING (mgmt_no) WHERE coalesce(a.bldg_nm_sgg, '') <> ''
  UNION ALL
  SELECT a.mgmt_no, a.bldg_nm_reg FROM kr.addr a JOIN touched t USING (mgmt_no) WHERE coalesce(a.bldg_nm_reg, '') <> ''
) s;

UPDATE kr.bldg_name n SET is_generic =
  name_key ~ '^([가-힣]+동)?(다세대주택|다가구주택|연립주택|단독주택|교회|가로판매대|구두수선대|판매대|수선대)([0-9]+세대)?$'
  OR name_key = ''
FROM touched t WHERE n.mgmt_no = t.mgmt_no;

COMMIT;

-- 확인: 오늘 반영 결과와 건너뛴 건수
SELECT :'day' AS 날짜,
       (SELECT count(*) FROM kr.addr a JOIN raw.kr_dd_juso d USING (mgmt_no)
         WHERE d.chg_cd = '31' AND a.retired_on IS NULL)                                AS 신규_사용중,
       (SELECT count(*) FROM raw.kr_dd_juso d WHERE d.chg_cd = '31'
         AND NOT EXISTS (SELECT 1 FROM kr.addr a WHERE a.mgmt_no = d.mgmt_no))          AS 신규_건너뜀,
       (SELECT count(*) FROM raw.kr_dd_juso d JOIN kr.addr a USING (mgmt_no) WHERE d.chg_cd = '34'
         AND (a.road_cd, a.emd_seq, a.ug, a.bon, a.bu)
             IS DISTINCT FROM (d.road_cd, d.emd_seq, d.ug::smallint, d.bon::int, d.bu::int)) AS 변경_건너뜀,
       (SELECT count(*) FROM raw.kr_dd_juso d WHERE d.chg_cd = '63'
         AND NOT EXISTS (SELECT 1 FROM kr.addr a WHERE a.mgmt_no = d.mgmt_no))          AS 폐지_대상없음,
       (SELECT count(*) FROM kr.addr WHERE retired_on IS NULL)                          AS 사용중_주소,
       (SELECT count(*) FROM kr.addr WHERE retired_on IS NOT NULL)                      AS 폐지_주소,
       (SELECT count(*) FROM kr.addr WHERE retired_on IS NULL AND center IS NULL)       AS 좌표없는_사용중_주소;
