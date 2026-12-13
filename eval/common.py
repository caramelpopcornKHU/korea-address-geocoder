"""평가 스크립트들이 같이 쓰는 것: 경로, 시험지 읽기, 결과 파일 이름, 채점, 같은 지번 주소.

채점 결과는 세 가지다.
    correct   정답
    wrong     다른 곳으로 답함 (오답)
    no_answer 답하지 않음 (모호·못 찾음)

결과 행 파일에는 좌표를 쓰지 않는다(내비게이션용DB 이용 조건).
"""
import csv
import math
from datetime import datetime
from pathlib import Path

from engine.model import GeocodeResult, ReverseResult

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data/eval"
RESULTS = ROOT / "eval/results"

CORRECT, WRONG, NO_ANSWER = "correct", "wrong", "no_answer"
CONFIRMED = ("ok", "no_coords")          # 주소 하나로 확정한 상태


def read_rows(path, split=None) -> list[dict]:
    """시험지 CSV를 읽는다. split을 주면 그 분할(dev·test3)의 행만."""
    with open(path, encoding="utf-8-sig", newline="") as fp:
        return [r for r in csv.DictReader(fp) if split is None or r["split"] == split]


def result_path(prefix: str) -> Path:
    """eval/results/{prefix}_{날짜_시각}.csv"""
    RESULTS.mkdir(parents=True, exist_ok=True)
    return RESULTS / f"{prefix}_{datetime.now():%Y%m%d_%H%M}.csv"


def pct(xs, p):
    """백분위: 정렬해서 int(n·p)번째 (상가 대량 평가·test3 LOT 거리)."""
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(len(xs) * p))]


def pct_nearest_rank(xs, p):
    """백분위: nearest-rank, 값이 없으면 None (역지오코딩 오차 거리)."""
    if not xs:
        return None
    s = sorted(xs)
    return s[max(0, math.ceil(p * len(s)) - 1)]


# ---------------------------------------------------------------- 채점
def judge_answer(mgmt_no, pnu, ok: set, expect="answer", truth_pnu="") -> str:
    """mgmt_no: 확정한 주소 관리번호, pnu: 필지로 답했으면 그 필지 번호 (둘 다 없으면 답하지 않은 것)

    expect=answer : ok(정답 관리번호들) 중 하나를 답하면 정답
    expect=none   : 답하지 않아야 정답 (없는 주소·여러 곳·건물 없는 땅)
    expect=parcel : 정답 필지(truth_pnu)로 답하면 정답, 다른 필지·건물 주소면 오답
    """
    returned = mgmt_no or pnu
    if expect == "none":
        return WRONG if returned else CORRECT
    if not returned:
        return NO_ANSWER
    if expect == "parcel":
        return CORRECT if pnu and pnu == truth_pnu else WRONG
    return CORRECT if mgmt_no in ok else WRONG


def judge(r: GeocodeResult, ok: set, expect="answer", truth_pnu="", parcel_counts=True) -> str:
    """지오코딩 채점. 필지(PARCEL) 답도 '답'이다.
    parcel_counts=False: 필지 답을 답하지 않은 것으로 센다 (상가 대량 평가·강남구 회귀 시험이 쓰는 판정)."""
    mgmt_no = r.mgmt_no if r.status in CONFIRMED else None
    pnu = r.parcel.pnu if parcel_counts and r.status == "ok" and r.parcel else None
    return judge_answer(mgmt_no, pnu, ok, expect, truth_pnu)


def judge_truth(r: GeocodeResult, truth: str, parcel_counts=True) -> str:
    """정답이 관리번호 하나인 시험지. 정답 칸이 비어 있으면 '답하지 않음'이 정답."""
    return judge(r, {truth}, "answer" if truth else "none", parcel_counts=parcel_counts)


def judge_reverse(r: ReverseResult, ok: set, expect="answer") -> str:
    """역지오코딩 채점: 건물 주소로 답한 것만 답으로 본다(필지 답은 답하지 않은 것)."""
    return judge_answer(r.mgmt_no if r.status == "ok" else None, None, ok, expect)


# ---------------------------------------------------------------- 주소DB 도우미
SQL_SAME_LOT = """
SELECT DISTINCT o.mgmt_no
FROM kr.jibun t
JOIN kr.jibun o ON (o.bjd_cd, o.san, o.jb_bon, o.jb_bu) = (t.bjd_cd, t.san, t.jb_bon, t.jb_bu) AND o.retired_on IS NULL
JOIN kr.addr a ON a.mgmt_no = o.mgmt_no AND a.retired_on IS NULL
WHERE t.mgmt_no = %s AND t.is_rep AND t.retired_on IS NULL"""


def same_lot(cur, mgmt_no) -> set:
    """그 주소의 대표 지번에 붙은 모든 현재 주소(자기 자신 포함). 같은 지번의 다른 건물로 답해도 맞는 답으로 볼 때 쓴다."""
    cur.execute(SQL_SAME_LOT, (mgmt_no,))
    return {x[0] for x in cur.fetchall()}


def known(cur, ids) -> set:
    """주소DB(kr.addr, 폐지 포함)에 있는 관리번호들. 시험지를 만든 뒤 사라진 정답을 가려낼 때 쓴다."""
    cur.execute("SELECT mgmt_no FROM kr.addr WHERE mgmt_no = ANY(%s)", (list(ids),))
    return {x[0] for x in cur.fetchall()}
