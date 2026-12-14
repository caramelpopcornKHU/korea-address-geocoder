-- 전자지도 원본(raw.elmap_buld·raw.elmap_entrc) 적재 검증. 집계만 출력한다(원본 행·좌표는 출력하지 않음).
-- 실행: docker cp db geo-postgis:/tmp/
--       docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -v sido="'11'" -f /tmp/db/check_elmap.sql
--       sido: 검사할 시도 코드 앞 2자리. 전국은 -v sido="'%'"  (kr.building 비교 범위를 맞추기 위해)
-- 기준: 활용가이드 '도로명주소DB 레이아웃' — 건물 고유키 SIG_CD+BUL_MAN_NO, BD_MGT_SN도 중복 없음,
--       출입구 고유키 SIG_CD+ENT_MAN_NO, 출입구는 건물(SIG_CD+BUL_MAN_NO)을 가리킨다.

-- ST_IsValid는 도형 오류마다 좌표가 든 NOTICE를 찍는다 → 좌표가 화면에 나오지 않도록 NOTICE를 끈다.
SET client_min_messages = warning;

\echo '1. 건물: 건수·고유키 중복·건물관리번호'
SELECT count(*)                                                        AS 건물,
       count(*) - count(DISTINCT (sig_cd, bul_man_no))                 AS 고유키중복_0,
       count(*) FILTER (WHERE bd_mgt_sn IS NULL)                       AS 관리번호없음,
       count(bd_mgt_sn) - count(DISTINCT bd_mgt_sn)                    AS 관리번호중복_0,
       count(*) FILTER (WHERE length(bd_mgt_sn) <> 25)                 AS 관리번호_25자리아님,
       count(*) FILTER (WHERE NOT ST_IsValid(geom))                    AS 도형오류,
       count(*) FILTER (WHERE ST_SRID(geom) <> 5179)                   AS srid_5179아님
FROM raw.elmap_buld;

\echo '2. 한글 깨짐 (CP949로 바르게 읽혔는지)'
SELECT count(buld_nm)                                                  AS 건물명있음,
       count(*) FILTER (WHERE buld_nm ~ '[가-힣]')                     AS 한글포함,
       count(*) FILTER (WHERE buld_nm ~ '[?�]' OR pos_bul_nm ~ '[?�]')  AS 깨진글자_0
FROM raw.elmap_buld;

\echo '3. 시도 범위 (sig_cd 앞 2자리별 건수)'
SELECT left(sig_cd, 2) AS 시도, count(*) FROM raw.elmap_buld GROUP BY 1 ORDER BY 1;

\echo '4. kr.building(주소DB·내비DB)과 건물관리번호 연결'
WITH k AS (SELECT bldg_mgmt_no, center FROM kr.building WHERE bldg_mgmt_no LIKE :sido || '%'),
     e AS (SELECT bd_mgt_sn FROM raw.elmap_buld WHERE bd_mgt_sn LIKE :sido || '%')
SELECT (SELECT count(*) FROM k)                                         AS kr_건물,
       (SELECT count(*) FROM k WHERE bldg_mgmt_no IN (SELECT bd_mgt_sn FROM e)) AS kr중_도형있음,
       (SELECT count(*) FROM e)                                         AS 전자지도_건물,
       (SELECT count(*) FROM e WHERE bd_mgt_sn IN (SELECT bldg_mgmt_no FROM k)) AS 전자지도중_kr에있음;

\echo '5. 기존 건물 중심점이 같은 건물 도형 안에 있는지 (연결된 건물만)'
SELECT count(*)                                                        AS 비교건물,
       round(100.0 * count(*) FILTER (WHERE ST_Intersects(e.geom, k.center)) / nullif(count(*), 0), 2) AS 도형안_퍼센트,
       round((percentile_cont(0.5)  WITHIN GROUP (ORDER BY ST_Distance(e.geom, k.center)))::numeric, 1) AS 거리_중앙값_m,
       round((percentile_cont(0.99) WITHIN GROUP (ORDER BY ST_Distance(e.geom, k.center)))::numeric, 1) AS 거리_99퍼센트_m,
       round(max(ST_Distance(e.geom, k.center))::numeric, 1)            AS 거리_최대_m
FROM raw.elmap_buld e
JOIN kr.building k ON k.bldg_mgmt_no = e.bd_mgt_sn
WHERE k.center IS NOT NULL AND k.bldg_mgmt_no LIKE :sido || '%';

\echo '6. 출입구: 건수·고유키 중복·가리키는 건물이 있는지·구분'
-- 건물 존재 여부는 FILTER 안 NOT EXISTS로 쓰면 행마다 건물 표 전체를 훑는다(서울에서 5분 넘게 안 끝남) → LEFT JOIN으로.
SELECT count(*)                                                        AS 출입구,
       count(*) - count(DISTINCT (n.sig_cd, n.ent_man_no))             AS 고유키중복_0,
       count(*) FILTER (WHERE b.sig_cd IS NULL)                        AS 건물없는출입구
FROM raw.elmap_entrc n
LEFT JOIN (SELECT DISTINCT sig_cd, bul_man_no FROM raw.elmap_buld) b USING (sig_cd, bul_man_no);
SELECT entrc_se AS 출입구구분, count(*) FROM raw.elmap_entrc GROUP BY 1 ORDER BY 2 DESC;
