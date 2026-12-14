# 공공 주소 데이터로 만든 전국 지오코더

주소 문자열을 좌표로 바꾸는 지오코딩 서버입니다. 상용 API를 감싸지 않고, 행정안전부 주소DB·내비게이션용DB와 국토교통부 연속지적도를 내 PC의 PostgreSQL + PostGIS에 직접 넣어 만들었습니다.

- 전국 주소 643만 개, 필지 3,990만 개
- 하나로 정할 수 없으면 고르지 않고 **후보와 이유**를 돌려줍니다 (모르는 것과 틀린 것을 구분)
- 어떻게 찾았는지(도로명·지번·필지·오타 보정 등)를 응답에 표시합니다

![지오코딩 전체 흐름](docs/img/geocode_flow_1.png)

## 어떻게 동작하나

입력 한 줄이 네 단계를 지납니다.

1. **다듬기**: 공백·줄표 정리, 시도·시군구 읽기, 쉼표 뒤(층·호) 떼어 두기
2. **모양 읽기**: 도로명 / 동 지번 / 리 지번 / 그 밖
3. **찾기**: 여섯 단계를 위에서부터 시도하고 찾으면 멈춤 (도로명 → 지번 → 도로명 오타 → 연속지적도 필지 → '로·동' 빠짐 → 건물명)
4. **표시 붙이기**: `level`(무엇으로 찾았나), `flags`(고쳐 읽은 것), `reason_code`(하나로 못 정한 이유)

| 예시 | 입력 | 결과 |
|---|---|---|
| [도로명주소](docs/img/geocode_flow_2.png) | 서울 강남구 테헤란로 152, 3층 | ok · ROAD |
| [지번주소](docs/img/geocode_flow_3.png) | 서울 강남구 역삼동 737 | ok · JIBUN |
| [도로명 오타](docs/img/geocode_flow_4.png) | 서울 강남구 테헤렌로 152 | ok · ROAD + TYPO |
| [건물 없는 땅](docs/img/geocode_flow_5.png) | 서울 강남구 세곡동 76-3 | ok · PARCEL (참고용) |
| [같은 지번에 건물 여러 채](docs/img/geocode_flow_6.png) | 서울 강남구 개포동 155 | ambiguous · LOT (후보 2개) |

자세한 구조는 [docs/engine.md](docs/engine.md)에 있습니다.

## API

```
GET /geocode?q=서울 강남구 테헤란로 152, 3층
```
```json
{
  "query": "서울 강남구 테헤란로 152, 3층",
  "status": "ok",
  "result": {
    "mgmt_no": "1168010100107370000023659",
    "road_addr": "서울특별시 강남구 테헤란로 152",
    "jibun_addr": "서울특별시 강남구 역삼동 737",
    "zip": "06236",
    "bldg_nm": "강남파이낸스센터",
    "center": {"lat": "…", "lon": "…"},
    "entrance": {"lat": "…", "lon": "…"}
  },
  "level": "ROAD",
  "flags": ["DETAIL_IGNORED"]
}
```

| 값 | 뜻 |
|---|---|
| `status` | `ok` 하나로 확정 / `no_coords` 주소는 찾았지만 좌표 없음 / `ambiguous` 후보 여럿 / `not_found` |
| `level` | `ROAD` · `JIBUN` · `LOT`(같은 지번 건물 여러 채) · `PARCEL`(건물 없는 땅, 참고용) · `NAME` |
| `flags` | `TYPO` `UNDERGROUND` `ADMIN_DONG` `RANGE` `BRAND` `MISSING_RO` `OLD_REGION` `DETAIL_IGNORED` |
| `reason_code` | 모호: `SAME_LOT` `MULTI_REGION` `SAME_REGION` / 못 찾음: `UNPARSED_TAIL` `NOT_IN_DB` `REGION_MISMATCH` `NO_MATCH` |

`GET /reverse?lat=…&lon=…&accuracy_m=…`(좌표 → 주소, 불확실하면 후보)와 `GET /address/{관리번호}`(주소 상세·출입구)도 있습니다. `/docs`에서 모든 응답 형식을 볼 수 있습니다.

## 직접 만들기

자료 받기부터 DB 구축, 서버 실행까지 [docs/setup.md](docs/setup.md)에 복사해 붙여넣을 수 있는 명령으로 정리했습니다. 이 문서만 보고 빈 DB에서 다시 구축해 원래 DB와 테이블 건수, 응답 30,870개가 같은 것을 확인했습니다.

필요한 것: Docker(PostGIS), Python 3.12, QGIS(연속지적도 적재), 7-Zip

```
db/        적재 SQL 7개 (01_raw → 07_kr_bjd)
engine/    지오코딩·역지오코딩 엔진
api/       FastAPI 서버 (127.0.0.1 전용)
scripts/   연속지적도 적재, 시험지 생성, 흐름 그림 생성
eval/      정답률 평가, 외부 API 비교, 응답 지문 비교
tests/     pytest (DB가 떠 있어야 함)
docs/      설치 안내, 엔진 구조, 그림
```

## 자료와 이용 조건

이 저장소에는 **코드만** 있습니다. 주소 자료와 시험지는 들어 있지 않으니 각 제공처에서 직접 받아야 합니다.

| 자료 | 제공처 | 이용 조건 |
|---|---|---|
| 주소DB 전체분·일변동 | 행정안전부 [주소기반산업지원서비스](https://business.juso.go.kr/) | 제공처 이용 조건을 따름 |
| 내비게이션용DB | 행정안전부 주소기반산업지원서비스 (신청·승인) | 좌표를 인터넷 등으로 표시할 수 없고, 국외로 반출할 수 없음 |
| 연속지적도형정보 | 국토교통부 [브이월드](https://www.vworld.kr/) | 측량 효력 없음. 답에는 '참고용'으로 표시 |

내비게이션용DB 조건 때문에 이 서버는 **공개 서비스로 운영할 수 없습니다.** DB와 API는 127.0.0.1에만 열리도록 고정되어 있습니다. 자세한 내용은 [docs/setup.md](docs/setup.md)의 "이 서버를 공개 서비스로 운영할 수 없는 이유"를 보세요.

## 라이선스

코드는 [MIT License](LICENSE)입니다. 위 자료에는 각 제공처의 이용 조건이 따로 적용됩니다.
