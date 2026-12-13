-- 03. 리 지번 조회용 인덱스 (kr.jibun의 '리' 칸)
-- 실행: docker cp db geo-postgis:/tmp/
--       docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/03_kr_ri.sql
-- 전제: 02_kr.sql
-- 엔진 조회: ri_nm = ? AND jb_bon = ? AND jb_bu = ? AND san = ? (+ 읍·면이 입력에 있으면 emd_nm = ?)
-- 기대: 리가 있는 지번 4,807,497 / 동N가 지번 167,707 (2026-12-10 집계)

CREATE INDEX IF NOT EXISTS jibun_ri_idx ON kr.jibun (ri_nm, jb_bon, jb_bu, san) WHERE ri_nm <> '';
ANALYZE kr.jibun;

SELECT count(*) FILTER (WHERE ri_nm <> '')          AS 리지번_4807454,
       count(*) FILTER (WHERE emd_nm ~ '[0-9]가$')  AS 동N가지번_167707
FROM kr.jibun;
