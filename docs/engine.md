# 엔진 구조

주소 문자열 → 좌표(지오코딩), 좌표 → 주소(역지오코딩). 전국 주소DB(kr 스키마)와 연속지적도를 로컬 PostgreSQL에서 읽는다.

## 파일

| 파일 | 하는 일 |
|---|---|
| `engine/model.py` | 주고받는 값의 모양: `Query`(정규화한 입력), `RoadAddr`·`DongLot`·`RiLot`·`BareAddr`(읽어 낸 주소), `GeocodeResult`·`ReverseResult`(답) |
| `engine/normalize.py` | 입력 정규화: 전각→반각, 줄표·공백 정리, 쉼표 뒤 떼기, 시도·시군구 읽기 → `Query` |
| `engine/region.py` | 시도·시군구 이름 읽기(붙여 쓴 지역, '시' 뺀 시+구, 개편 전 이름) |
| `engine/parse.py` | 주소 모양 읽기: `ROAD`·`DONG_LOT`·`RI_LOT`·`BARE`, 지번 범위 `RANGE` |
| `engine/names.py` | 건물명 키, 동·층·호 떼기, 브랜드 표기, 오타 보정을 막는 규칙 |
| `engine/fuzzy.py` | 오타 보정용 이름 유사도(자모 trigram), `TrigramIndex` |
| `engine/repo.py` | 주소DB SQL(`AddressRepository`)과 처음 한 번 읽는 참조표 |
| `engine/parcel.py` | 연속지적도 SQL(`ParcelStore`): 지번→필지, 점→필지, 후보들의 공통 필지 |
| `engine/matchers.py` | 찾기 단계(아래 순서)와 단계들이 함께 쓰는 찾기 함수 |
| `engine/geocoder.py` | `Geocoder`: 단계를 차례로 시도하고 표시(level·flags·reason_code)를 붙인다 |
| `engine/reverse.py` | `ReverseGeocoder`: 점이 든 건물(전자지도 도형), 없으면 가장 가까운 건물 경계, 300m 밖이면 필지. `accuracy_m`(점의 불확실 반지름) 안에 주소가 여럿이면 ambiguous + 추천 1순위·후보 |
| `engine/detail.py` | 관리번호 → 도로명·지번 주소, 지역(법정동 코드·행정동 이름), 좌표, 이름표(label) (응답용) |
| `api/main.py` | FastAPI. 엔진의 답을 JSON으로 바꾼다 (127.0.0.1 전용) |

## 지오코딩 순서

![지오코딩 전체 흐름](img/geocode_flow_1.png)

예시로 따라가기 (지금 엔진에 넣어 확인한 결과, 좌표는 넣지 않음):

| 예시 | 입력 | 멈춘 단계 | 답 |
|---|---|---|---|
| [도로명주소](img/geocode_flow_2.png) | 서울 강남구 테헤란로 152, 3층 | 1 도로명 | ok · ROAD |
| [지번주소](img/geocode_flow_3.png) | 서울 강남구 역삼동 737 | 2 지번 | ok · JIBUN |
| [도로명 오타](img/geocode_flow_4.png) | 서울 강남구 테헤렌로 152 | 3 도로명 오타 | ok · ROAD + TYPO |
| [건물 없는 땅](img/geocode_flow_5.png) | 서울 강남구 세곡동 76-3 | 4 필지 | ok · PARCEL |
| [같은 지번 건물 여러 채](img/geocode_flow_6.png) | 서울 강남구 개포동 155 | 2 지번 | ambiguous · LOT |

그림은 `python -m scripts.draw_geocode_flow`로 다시 만든다(SVG). PNG는 브라우저로 SVG를 열어 저장한다.

```
입력 → normalize → Query
  1 RoadMatcher      도로명주소 정확히 (지상 번호가 없으면 같은 번호의 지하 주소)
  2 LotMatcher       리 지번 / 동 지번 정확히 (행정동이면 법정동으로, 대표지번이 하나면 그 주소)
  3 RoadTypoMatcher  도로명 모양인데 없으면 도로 이름 오타로        ← 지번 모양이 아니면 여기서 끝
  4 ParcelMatcher    지번 모양인데 주소DB에 없으면 연속지적도 필지로 ← 지번 모양이면 여기서 끝
  5 BareMatcher      '로·동' 빠진 '이름 번호'
  6 NameMatcher      건물·단지 이름 → 브랜드 표기 → 이름 오타
→ Geocoder._label: flags 정리, 모호한 이유(SAME_LOT이면 필지 점), 못 찾은 이유
```

- 단계마다 후보를 입력의 시도·시군구로 좁힌다. 좁혀서 0개면 다음 단계로 간다(다른 지역 주소로 확정하지 않는다).
- 번호 뒤에 해석 못 한 숫자가 남으면('테헤란로 152 4') 확정하지 않는다(UNPARSED_TAIL).
- 응답 코드(level·flags·reason_code)의 뜻은 `engine/model.py`의 `GeocodeResult` 설명과 API 응답의 `note`에 있다.

## 참조표와 다시 시작

행정동 대응표, 시군구 이름, 오타 보정용 도로명·건물명 목록은 처음 쓸 때 한 번 읽어 둔다.
주소DB를 갱신(`db/05_kr_daily.sql`)한 뒤에는 API를 다시 시작해야 반영된다.

## 바꿀 때 확인

1. `python -m pytest -q` (DB가 떠 있어야 한다)
2. 답이 바뀌면 안 되는 정리라면: 바꾸기 전에 `python -m eval.snapshot save`, 바꾼 뒤 `python -m eval.snapshot check` → 달라진 것 0개
3. 답을 바꾸는 개선이라면: `python -m eval.run_test3`(dev), `python -m eval.run_geocode`, `python -m eval.run_bulk data/eval/sbiz_kr_geocode.csv`로 바뀐 행을 확인

## 평가 코드

| 파일 | 하는 일 |
|---|---|
| `eval/common.py` | 경로, 시험지 읽기, 결과 파일 이름, 채점(`judge`·`judge_reverse`), 같은 지번 주소 |
| `eval/run_test3.py` | 전국 시험지 (dev는 언제든, test3는 개선을 마친 뒤 한 번) |
| `eval/run_geocode.py` | 강남구 시험지를 회귀 시험으로 |
| `eval/run_bulk.py` | 상가 1만 건: 정답률과 1건당 시간 |
| `eval/run_reverse.py` | 역지오코딩 dev |
| `eval/snapshot.py` | 답이 바뀌면 안 되는 정리 전후의 응답 지문 비교 |
| `eval/sweep_fuzzy.py` | 오타 보정 임계값 고르기 |
| `eval/external/base.py` | 외부 API 공통 부모(`ExternalGeocoder`)와 답 모양(`ExtAnswer`) |
| `eval/external/kakao.py` 등 4개 | 카카오·주소API·네이버·브이월드 |
| `eval/external/match.py` | 외부 주소 글자 → 우리 관리번호·필지 |
| `eval/external/run_ambiguous.py`, `run_hard.py` | 우리가 모호·못 찾음으로 남긴 dev 행을 외부에 물어보기 |

필지(PARCEL) 답은 `run_test3`에서는 '답'으로, `run_bulk`·`run_geocode`에서는 '답하지 않음'으로 센다
(`judge(..., parcel_counts=False)`).
