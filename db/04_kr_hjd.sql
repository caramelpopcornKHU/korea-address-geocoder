-- 04. 행정동 → 법정동 대응표 (엔진이 켤 때마다 640만 주소를 집계하던 것을 미리 테이블로)
-- 실행: docker cp db geo-postgis:/tmp/
--       docker exec geo-postgis psql -U geo -d geo -v ON_ERROR_STOP=1 -f /tmp/db/04_kr_hjd.sql
-- 전제: 02_kr.sql (03_kr_ri.sql과 무관)
-- 다시 돌릴 때: 주소DB를 새 달 자료로 바꾸거나 일변동을 반영한 뒤에는 이 파일도 다시 돌린다.
-- 내용: 주소의 행정동(addr.hjd_nm)별로 그 주소들의 대표 지번 법정동(jibun.emd_nm)을 모은다.
--       법정동과 이름이 같은 행정동은 뺀다(법정동으로 먼저 찾으므로) — 엔진 hjd_map()의 예전 계산과 같다.
-- 기대: 행정동 1,376개 (2026-12-10, 엔진 메모리 계산과 비교해 차이 0)

DROP TABLE IF EXISTS kr.hjd_map;
CREATE TABLE kr.hjd_map AS
SELECT a.hjd_nm, array_agg(DISTINCT j.emd_nm ORDER BY j.emd_nm) AS emd_nms
FROM kr.addr a
JOIN kr.jibun j ON j.mgmt_no = a.mgmt_no AND j.is_rep AND j.retired_on IS NULL
WHERE a.retired_on IS NULL AND a.hjd_nm IS NOT NULL
  AND a.hjd_nm NOT IN (SELECT DISTINCT emd_nm FROM kr.jibun)
GROUP BY a.hjd_nm;
ALTER TABLE kr.hjd_map ADD PRIMARY KEY (hjd_nm);
ANALYZE kr.hjd_map;

SELECT count(*) AS 행정동_1376 FROM kr.hjd_map;
