-- 01. 원본 적재 (raw 스키마, 전 열 text, 원본 1:1)
-- 실행: docker cp db geo-postgis:/tmp/db
--       docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/01_raw.sql
-- 원본: 주소DB 전체분 2026-11(도로명코드·주소·지번·부가정보, 16개 시도) + 내비게이션용DB 2026-11 건물(match_build, 16개 시도)
--       data/raw/juso_full_202611/extracted/, data/raw/navi_202611/extracted/ (파일은 국외 반출 금지, 로컬에만)
-- 기대 건수: 주소·부가정보 6,428,081 / 지번 8,201,080 ([자료건수] 2026-11-30 기준)
--            내비 건물 10,718,427 (파일 줄 수 합). 2026-12-10 실측 모두 일치, 약 5분
--            도로명코드 = 개선_도로명코드_전체분.txt 줄 수
-- (서울만 담던 예전 강남구용 raw 테이블(raw.navi_build·juso_addr 등)은 만들지 않는다.
--  도로명코드는 원래 전국 파일이라 raw.juso_road 이름 그대로 둔다.)

CREATE SCHEMA IF NOT EXISTS raw;

-- 주소DB 전체분 2026-11
CREATE TABLE raw.juso_road (
  road_cd text, road_nm text, road_en text, emd_seq text,
  sido_nm text, sido_en text, sgg_nm text, sgg_en text, emd_nm text, emd_en text,
  emd_type text, emd_cd text, use_yn text, chg_reason text, chg_hist text, notice_dt text, del_dt text
);

CREATE TABLE raw.kr_juso_addr (
  mgmt_no text, road_cd text, emd_seq text, ug text, bon text, bu text,
  zone_no text, chg_cd text, notice_dt text, before_addr text, detail_yn text
);

CREATE TABLE raw.kr_juso_jibun (
  mgmt_no text, seq text, bjd_cd text, sido_nm text, sgg_nm text, emd_nm text, ri_nm text,
  san text, jb_bon text, jb_bu text, rep_yn text
);

CREATE TABLE raw.kr_juso_addinfo (
  mgmt_no text, hjd_cd text, hjd_nm text, zip text, zip_seq text,
  bulk_nm text, bldg_nm_reg text, bldg_nm_sgg text, apt_yn text
);

-- 내비게이션용DB 2026-11: match_build만 쓴다
-- (match_jibun은 주소DB 지번과 같은 내용이라, match_rs_entrc(보조출입구)는 아직 쓰지 않아서 적재하지 않는다)
CREATE TABLE raw.kr_navi_build (
  emd_cd text, sido_nm text, sgg_nm text, emd_nm text, road_cd text, road_nm text,
  ug text, bon text, bu text, zip text, bldg_mgmt_no text, bldg_nm_sgg text,
  use_cls text, hjd_cd text, hjd_nm text, floors_up text, floors_dn text, apt_cls text,
  bldg_cnt text, bldg_nm_detail text, bldg_nm_hist text, detail_nm_hist text, resid_yn text,
  center_x text, center_y text, entr_x text, entr_y text,
  sido_en text, sgg_en text, emd_en text, road_en text, emd_type text, chg_cd text
);


\copy raw.juso_road FROM '/data/raw/juso_full_202611/extracted/개선_도로명코드_전체분.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_강원특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_강원특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_강원특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_경기도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_경기도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_경기도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_경상남도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_경상남도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_경상남도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_경상북도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_경상북도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_경상북도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_대구광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_대구광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_대구광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_대전광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_대전광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_대전광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_부산광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_부산광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_부산광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_서울특별시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_서울특별시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_서울특별시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_세종특별자치시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_세종특별자치시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_세종특별자치시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_울산광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_울산광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_울산광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_인천광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_인천광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_인천광역시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_전남광주통합특별시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_전남광주통합특별시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_전남광주통합특별시.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_전북특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_전북특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_전북특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_제주특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_제주특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_제주특별자치도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_충청남도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_충청남도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_충청남도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addr FROM '/data/raw/juso_full_202611/extracted/주소_충청북도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_jibun FROM '/data/raw/juso_full_202611/extracted/지번_충청북도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_juso_addinfo FROM '/data/raw/juso_full_202611/extracted/부가정보_충청북도.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')

\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_busan.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_chungbuk.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_chungnam.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_daegu.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_daejeon.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_gangwon.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_gyeongbuk.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_gyeongnam.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_gyunggi.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_incheon.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_jeju.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_jeonbuk.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_jeonnamgwangju.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_sejong.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_seoul.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')
\copy raw.kr_navi_build FROM '/data/raw/navi_202611/extracted/match_build_ulsan.txt' WITH (FORMAT csv, DELIMITER '|', ENCODING 'WIN949', QUOTE E'\x01')

ANALYZE raw.juso_road, raw.kr_juso_addr, raw.kr_juso_jibun, raw.kr_juso_addinfo, raw.kr_navi_build;

SELECT (SELECT count(*) FROM raw.juso_road)       AS 도로명코드,
       (SELECT count(*) FROM raw.kr_juso_addr)    AS 주소_6428081,
       (SELECT count(*) FROM raw.kr_juso_addinfo) AS 부가정보_6428081,
       (SELECT count(*) FROM raw.kr_juso_jibun)   AS 지번_8201080,
       (SELECT count(*) FROM raw.kr_navi_build)   AS 내비건물_10718427;
