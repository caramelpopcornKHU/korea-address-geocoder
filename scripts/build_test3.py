"""전국 최종 시험지 test3 (봉인) + 같은 방식의 dev.

python -m scripts.build_test3 local   # DB·로컬 파일만 (몇 분)
python -m scripts.build_test3 ext     # 외부 API로 정답 합의 (오래 걸림, 이어서 실행 가능)

원칙
- 원본마다 고유번호의 md5로 dev / test3 반반. 상가정보는 기존과 같은 건물관리번호 분할(split_of).
- 이 스크립트는 건수·분포만 출력한다. 행 내용(입력·정답)은 출력하지 않는다(봉인).
- test3는 eval/run_test3.py --split test3 --i-mean-test3 로 개선을 마친 뒤 한 번만 연다.
- 좌표: 역지오코딩 행의 좌표는 상가정보 공개 좌표(내비게이션용DB 아님). data/eval에만 둔다.
- 외부 API: 주소 문자열만 보낸다. 응답 원문·좌표는 저장하지 않고, 우리 관리번호로 바꾼 판정만 남긴다.

정답 표기 (열)
  expect  = answer  : truth_mgmt_no 또는 truth_alt(같은 지번의 다른 주소) 중 하나를 답하면 정답
            none    : 답하지 않아야 정답(모호함·못 찾음). 위치를 내면 오답
            unknown : 외부끼리도 엇갈려 정답 불명 → 정답률 계산에서 빼고 건수만 센다
출력
  data/eval/t3_local.csv    상가 A, 합성 C, 단지 E, 인허가 대지위치 F
  data/eval/t3_ext.csv      음식점 B, 병원·약국 H, 주차장 G (외부 합의)
  data/eval/t3_reverse.csv  역지오코딩 D (0/5/10/20m 옮긴 점)
"""
import csv, glob, hashlib, heapq, math, random, re, sys, zipfile
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree as ET

from engine.db import conn
from scripts.build_eval_sbiz import ROOT, SRC, floor_text, split_of, used_truths

EXT = ROOT / "data/raw/ext"
OUT_LOCAL = ROOT / "data/eval/t3_local.csv"
OUT_EXT = ROOT / "data/eval/t3_ext.csv"
OUT_REV = ROOT / "data/eval/t3_reverse.csv"
COLS = ["id", "source", "type", "input", "expect", "truth_mgmt_no", "truth_alt", "label_method", "split"]


def h(s):
    return int(hashlib.md5(s.encode()).hexdigest(), 16)


def split2(key):
    return "dev" if h(key) % 2 == 0 else "test3"


def pick(rows, n, salt):
    """결정적 표본: (salt+키)의 md5가 작은 순서로 n개. 원본을 다 읽지 않고 heap으로."""
    return heapq.nsmallest(n, rows, key=lambda kr: h(salt + kr[0]))


# ---------------------------------------------------------------- DB 도우미
cur = conn().cursor()

SQL_LOT = """
SELECT DISTINCT o.mgmt_no
FROM kr.jibun t
JOIN kr.jibun o ON (o.bjd_cd, o.san, o.jb_bon, o.jb_bu) = (t.bjd_cd, t.san, t.jb_bon, t.jb_bu) AND o.retired_on IS NULL
JOIN kr.addr a ON a.mgmt_no = o.mgmt_no AND a.retired_on IS NULL
WHERE t.mgmt_no = %s AND t.is_rep AND t.retired_on IS NULL"""


def lot_alt(mg):
    cur.execute(SQL_LOT, (mg,))
    return sorted({r[0] for r in cur.fetchall()} - {mg})


SQL_ROAD = """
SELECT DISTINCT a.mgmt_no, r.sgg_nm FROM kr.addr a JOIN kr.road r USING (road_cd, emd_seq)
WHERE r.sido_nm = %s AND r.road_nm = %s AND a.ug = %s AND a.bon = %s AND a.bu = %s AND a.retired_on IS NULL"""

SQL_ROAD_SGG_N = """
SELECT count(DISTINCT r.sido_nm || ' ' || r.sgg_nm) FROM kr.addr a JOIN kr.road r USING (road_cd, emd_seq)
WHERE r.road_nm = %s AND a.ug = %s AND a.bon = %s AND a.bu = %s AND a.retired_on IS NULL"""

SQL_LOT_CODE = """
SELECT j.mgmt_no, bool_or(j.is_rep) FROM kr.jibun j
JOIN kr.addr a ON a.mgmt_no = j.mgmt_no AND a.retired_on IS NULL
WHERE j.bjd_cd = %s AND j.san = %s AND j.jb_bon = %s AND j.jb_bu = %s AND j.retired_on IS NULL
GROUP BY 1"""

SQL_BONS = "SELECT DISTINCT jb_bon FROM kr.jibun WHERE bjd_cd = %s AND san = %s"


def road_truth(sido, text):
    """'시도 시군구 [구] 도로명 [지하] 번호[-부번]' → 주소DB에서 글자 그대로 찾은 관리번호 1개 (엔진을 거치지 않음)."""
    t = re.sub(r"\(.*?\)", " ", text).split(",")[0]
    m = re.search(r"(\S+(?:로|길))\s*(지하\s*)?(\d+)(?:-(\d+))?\s*$", t.strip())
    if not m:
        return None
    cur.execute(SQL_ROAD, (sido, m.group(1), 1 if m.group(2) else 0, int(m.group(3)), int(m.group(4) or 0)))
    rows = cur.fetchall()
    if len(rows) > 1:
        rows = [r for r in rows if all(w in t for w in r[1].split())]
    return rows[0][0] if len(rows) == 1 else None


def lot_truth(bjd, san, bon, bu):
    """법정동코드·산·본번·부번 → (expect, truth, alt). 엔진 규칙(대표 1개면 확정)과 무관하게
    같은 지번의 주소는 모두 정답(2026-12-10 결정). 주소DB에 없으면 '답하지 않아야 정답'."""
    cur.execute(SQL_LOT_CODE, (bjd, san, bon, bu))
    rows = cur.fetchall()
    if not rows:
        return "none", "", []
    reps = [m for m, rep in rows if rep]
    main = reps[0] if len(reps) == 1 else ""
    return "answer", main, sorted(m for m, _ in rows if m != main)


# ---------------------------------------------------------------- 상가정보 (A, C, D)
def load_store(want_split):
    """건물관리번호 → (시도파일명, 행). 건물당 첫 행."""
    out = {}
    for f in sorted(glob.glob(str(SRC / "*.csv"))):
        sido = re.search(r"정보_(.+?)_2026", Path(f).name).group(1)
        with open(f, encoding="utf-8-sig", newline="") as fp:
            for r in csv.DictReader(fp):
                b = r["건물관리번호"].strip()
                if b and split_of(b) == want_split and b not in out:
                    out[b] = (sido, r)
    return out


PER_SIDO_A = {"R_도로명": 350, "J_지번": 200, "F_도로명층": 75}
OLD_SIDO = {"강원특별자치도": ["강원도"], "전북특별자치도": ["전라북도"]}
GWANGJU_GU = {"동구", "서구", "남구", "북구", "광산구"}


def bundle_A(store, rnd):
    rows = []
    by_sido = {}
    for b, (s, r) in store.items():
        by_sido.setdefault(s, []).append(b)
    for s in sorted(by_sido):
        keys = sorted(by_sido[s]); taken = set()
        for typ, n in PER_SIDO_A.items():
            cand = [b for b in keys if b not in taken]
            if typ == "F_도로명층":
                cand = [b for b in cand if floor_text(store[b][1]["층정보"])]
            for b in rnd.sample(cand, min(n, len(cand))):
                taken.add(b); r = store[b][1]
                text = {"R_도로명": r["도로명주소"], "J_지번": r["지번주소"],
                        "F_도로명층": f'{r["도로명주소"]} {floor_text(r["층정보"])}'}[typ]
                rows.append((f"A상가/{s}", typ, text, "answer", b, lot_alt(b), "상가정보 건물관리번호"))
    return rows


def bundle_C(store, rnd, per, only=None):
    """합성 유형. 원본은 상가 건물(같은 분할)."""
    rows = []
    keys = sorted(store)
    rnd.shuffle(keys)
    got = Counter()

    def add(typ, text, expect, b, method):
        if got[typ] < per and (only is None or typ in only):
            got[typ] += 1
            rows.append(("C합성/" + typ, typ, text, expect, b if expect == "answer" else "",
                         lot_alt(b) if expect == "answer" else [], method))

    for b in keys:
        if all(got[t] >= per for t in (only or ("시군구생략_여러곳", "시군구생략_유일", "옛시도명", "세종_사람표기",
                                                   "붙여쓴지역", "로빠짐", "범위지번", "리지번", "없는지번"))):
            break
        s, r = store[b]
        road, jibun = r["도로명주소"].strip(), r["지번주소"].strip()
        rn = (r["도로명"].split() or [""])[-1]   # 원본 칸은 "시도 시군구 도로명" 형태
        ug = 1 if "지하" in road else 0
        try:
            bon, bu = int(r["건물본번지"] or 0), int(r["건물부번지"] or 0)
        except ValueError:
            continue
        toks = road.split()
        if rn and rn in toks:
            tail = " ".join(toks[toks.index(rn):])
            cur.execute(SQL_ROAD_SGG_N, (rn, ug, bon, bu))
            n_sgg = cur.fetchone()[0]
            if n_sgg > 1:
                add("시군구생략_여러곳", tail, "none", b, f"같은 도로명·번호가 {n_sgg}개 시군구에 있음 → 모호가 정답")
            elif n_sgg == 1:
                add("시군구생략_유일", tail, "answer", b, "전국에 하나뿐인 도로명·번호")
            # 로 빠짐: '…로 123' → '… 123' (길은 제외)
            if rn.endswith("로") and len(rn) >= 3 and not rn[:-1].endswith(("대", "번")):
                add("로빠짐", road.replace(rn, rn[:-1], 1), "answer", b, "도로명 끝 '로' 삭제")
        sido_full = toks[0] if toks else ""
        if sido_full in OLD_SIDO:
            add("옛시도명", road.replace(sido_full, rnd.choice(OLD_SIDO[sido_full]), 1), "answer", b, "옛 시도명")
        elif sido_full == "전남광주통합특별시" and len(toks) > 1:
            old = "광주광역시" if toks[1] in GWANGJU_GU else rnd.choice(["전라남도", "전남"])
            add("옛시도명", road.replace(sido_full, old, 1), "answer", b, "옛 시도명(통합 전)")
        if sido_full == "세종특별자치시":
            body = re.sub(r"^세종특별자치시\s+세종특별자치시\s+", "", road)
            body = re.sub(r"^세종특별자치시\s+", "", body)
            add("세종_사람표기", f'{rnd.choice(["세종특별자치시", "세종시", "세종"])} {body}', "answer", b,
                "세종 한 번만 쓰기")
        if len(toks) >= 4 and toks[1].endswith(("시", "군", "구")):
            k = 3 if toks[2].endswith("구") and toks[1].endswith("시") else 2
            add("붙여쓴지역", "".join(toks[:k]) + " " + " ".join(toks[k:]), "answer", b, "시도·시군구 붙여 씀")
        if re.search(r"\d\s*$", jibun):
            add("범위지번", jibun + rnd.choice([" 외 2필지", " 외 1필지", " 일원"]), "answer", b, "지번 범위 표현")
            if re.search(r"\s[가-힣]+리\s", jibun):
                add("리지번", jibun, "answer", b, "읍·면·리 지번")
            # 주소DB에 없는 본번으로 바꾼다 → 답하지 않아야 정답
            bjd, san = r["법정동코드"].strip(), r["대지구분코드"].strip() == "2"
            try:
                jb = int(r["지번본번지"])
            except ValueError:
                jb = None
            if bjd and jb:
                cur.execute(SQL_BONS, (bjd, san))
                bons = {x[0] for x in cur.fetchall()}
                for d in (17, 23, 31, 41, 53, 67):
                    if jb + d not in bons and jb + d < 10000:
                        fake = re.sub(r"(산\s*)?\d+(?:-\d+)?\s*$", f'{"산 " if san else ""}{jb + d}', jibun)
                        add("없는지번", fake, "none", b, "주소DB에 없는 지번(건물 없는 땅일 수 있음)")
                        break
    return rows


def bundle_D(store, rnd, per_sido):
    rows = []
    by = {}
    for b, (s, r) in store.items():
        if r["경도"].strip() and r["위도"].strip():
            by.setdefault(s, []).append(b)
    for s in sorted(by):
        for b in rnd.sample(sorted(by[s]), min(per_sido, len(by[s]))):
            r = store[b][1]
            x, y = float(r["경도"]), float(r["위도"])
            for d in (0, 5, 10, 20):
                t = rnd.uniform(0, 2 * math.pi)
                dx = d * math.sin(t) / (111320 * math.cos(math.radians(y)))
                dy = d * math.cos(t) / 111320
                rows.append((s, f"옮김{d}m", f"{x + dx:.7f}", f"{y + dy:.7f}", b))
    return rows


# ---------------------------------------------------------------- 단지 (E)
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}


def xlsx_dicts(p):
    z = zipfile.ZipFile(p)
    ss = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.parse(z.open("xl/sharedStrings.xml")).getroot().findall("m:si", NS):
            ss.append("".join(t.text or "" for t in si.iter("{%s}t" % NS["m"])))
    sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    hdr = None
    for _, el in ET.iterparse(z.open(sheet)):
        if not el.tag.endswith("}row"):
            continue
        row = {}
        for c in el.findall("m:c", NS):
            col = 0
            for ch in re.match(r"[A-Z]+", c.get("r")).group():
                col = col * 26 + ord(ch) - 64
            v = c.find("m:v", NS); t = c.get("t")
            if t == "s" and v is not None:
                row[col - 1] = ss[int(v.text)]
            elif t == "inlineStr":
                row[col - 1] = "".join(x.text or "" for x in c.iter("{%s}t" % NS["m"]))
            else:
                row[col - 1] = v.text if v is not None else ""
        el.clear()
        if not row:
            continue
        vals = [str(row.get(i, "") or "") for i in range(max(row) + 1)]
        if hdr is None:
            if sum(1 for v in vals if v) >= 5:
                hdr = vals
            continue
        yield dict(zip(hdr, vals + [""] * (len(hdr) - len(vals))))


def bundle_E(want, n_each):
    src = next(EXT.glob("*단지_기본정보*.xlsx"))
    cand = [(r["단지코드"], r) for r in xlsx_dicts(src) if r.get("단지코드") and split2("단지" + r["단지코드"]) == want]
    rows, miss = [], 0
    for typ in ("단지명", "단지_지번"):
        k = 0
        for code, r in pick(cand, len(cand), "E" + typ):
            if k >= n_each:
                break
            mg = road_truth(r["시도"].strip(), r["도로명주소"])
            if not mg:
                miss += 1; continue
            name = r["단지명"].strip()
            sgg = r["시군구"].strip()
            text = f"{sgg} {name}" if typ == "단지명" else r["법정동주소"].strip()
            if not name or not text:
                continue
            rows.append((f"E단지/{r['시도'].strip()}", typ, text, "answer", mg, lot_alt(mg),
                         "단지 목록의 도로명주소를 주소DB에서 글자 그대로 찾음"))
            k += 1
    return rows, miss


# ---------------------------------------------------------------- 건축인허가 대지위치 (F)
def bundle_F(want, n):
    cand = []
    for f in sorted(EXT.glob("16. 대지위치_*.csv")):
        with open(f, encoding="utf-8-sig", newline="") as fp:
            for r in csv.DictReader(fp):
                key = r["관리대지위치관리번호"].strip()
                if key and split2("대지" + key) == want and r["대지구분코드"].strip() in ("0", "1", ""):
                    cand.append((key, r))
    rows = []
    seen = set()
    for key, r in pick(cand, len(cand), "F"):
        if len(rows) >= n:
            break
        try:
            bon, bu = int(r["번"] or 0), int(r["지"] or 0)
        except ValueError:
            continue
        if bon == 0:
            continue
        san = r["대지구분코드"].strip() == "1"
        bjd = r["시군구코드"].strip() + r["법정동코드"].strip()
        if (bjd, san, bon, bu) in seen:
            continue
        seen.add((bjd, san, bon, bu))
        loc = re.sub(r"\s+", " ", r["대지위치"]).strip()
        # 대지위치에 번지까지 들어 있는 행이 많다(…리 1886-10번지) → 그대로 쓴다. 없을 때만 번·지를 붙인다.
        text = loc if re.search(r"\d", loc) else f'{loc} {"산 " if san else ""}{bon}{f"-{bu}" if bu else ""}'
        expect, mg, alt = lot_truth(bjd, san, bon, bu)
        typ = ("대표지번" if r["대표여부"].strip() == "1" else "관련지번") + ("_주소DB없음" if expect == "none" else "")
        rows.append((f"F인허가/{r['시군구코드'].strip()}", typ, text, expect, mg, alt,
                     "인허가 법정동코드·번·지로 주소DB 지번 조회(같은 지번 주소 모두 정답, 없으면 답하지 않아야 정답)"))
    return rows


# ---------------------------------------------------------------- 외부 합의 (B, H, G)
def ext_candidates(want, sizes):
    """(id, source, type, input) 목록. 결정적."""
    out = []
    # B 음식점
    f = EXT / "식품_일반음식점.csv"
    groups = {"영업_도로명": [], "영업_지번": [], "폐업_지번": []}
    with open(f, encoding="cp949", errors="replace", newline="") as fp:
        for r in csv.DictReader(fp):
            k = r["관리번호"].strip()
            if not k or split2("음식점" + k) != want:
                continue
            road, jib = r["도로명주소"].strip(), r["지번주소"].strip()
            if r["영업상태명"].startswith("영업"):
                if road and h("B1" + k) % 2 == 0:
                    groups["영업_도로명"].append((k, road))
                elif jib:
                    groups["영업_지번"].append((k, jib))
            elif r["영업상태명"].startswith("폐업") and jib:
                groups["폐업_지번"].append((k, jib))
    for typ, lst in groups.items():
        for k, text in pick(lst, sizes["B_" + typ], "B" + typ):
            out.append((f"B음식점:{k}", "B음식점", typ, text))
    # H 병원·약국
    d = next(EXT.glob("건강보험심사평가원_전국 병의원 및 약국 현황_*"))
    for fn, typ in (("1.병원정보서비스", "병원"), ("2.약국정보서비스", "약국")):
        lst = []
        with open(next(d.glob(fn + "*.csv")), encoding="cp949", errors="replace", newline="") as fp:
            for r in csv.DictReader(fp):
                k = r["암호화요양기호"].strip()
                if k and r["주소"].strip() and split2("요양" + k) == want:
                    lst.append((k, r["주소"].strip()))
        for k, text in pick(lst, sizes["H_" + typ], "H" + typ):
            out.append((f"H{typ}:{h(k) % 10**12:012d}", "H병원약국", typ, text))
    # G 주차장 (노외, 지번 주소)
    lst = []
    with open(EXT / "전국주차장정보표준데이터.csv", encoding="cp949", errors="replace", newline="") as fp:
        for r in csv.DictReader(fp):
            k = r["주차장관리번호"].strip()
            if k and r["주차장유형"] == "노외" and r["소재지지번주소"].strip() and split2("주차" + k) == want:
                lst.append((k, r["소재지지번주소"].strip()))
    for k, text in pick(lst, sizes["G_노외지번"], "G"):
        out.append((f"G주차장:{k}", "G주차장", "노외지번", text))
    return out


def clean_for_label(text):
    """정답을 만들 때만 쓰는 정리(외부 API가 읽기 쉽게): 괄호·쉼표 뒤·범위 표현 삭제."""
    t = re.sub(r"\(.*?\)", " ", text).split(",")[0]
    t = re.sub(r"\s*(외\s*\d*\s*필지|외\s*$|일원|[~∼]\s*\d+(-\d+)?)", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def ext_label(text):
    """주소API 관리번호 + (카카오 또는 네이버 동의) → 정답. 둘 다 '건물 없음'이면 none. 나머지 unknown."""
    from engine.geocoder import Geocoder
    from eval.external import juso_api, kakao_api, naver_api

    def to_mgmt_by_engine(addr):
        if not addr:
            return None
        a = re.sub(r"\(.*?\)", "", addr).split()
        nums = [i for i, t in enumerate(a) if re.fullmatch(r"\d+(?:-\d+)?", t)]
        if nums:
            a = a[:nums[-1] + 1]
        res = Geocoder().geocode(" ".join(a))
        return res.mgmt_no if res.status in ("ok", "no_coords") else None

    q = clean_for_label(text)
    j = juso_api.lookup(q)
    jrows = j.via == "search"                    # 주소API가 결과를 냈나
    j_mg = None
    if jrows:
        bd = j.bldg_mgmt_no
        cur.execute("SELECT mgmt_no FROM kr.building WHERE bldg_mgmt_no = %s", (bd,))
        row = cur.fetchone()
        if not row:
            cur.execute("SELECT mgmt_no FROM kr.addr WHERE mgmt_no = %s AND retired_on IS NULL", (bd,))
            row = cur.fetchone()
        j_mg = row[0] if row else None
    ka = kakao_api.search_address(q)
    docs = ka is not None                        # 카카오 주소 검색이 결과를 냈나
    k_road = bool(ka and ka.has_road)
    k_mg = to_mgmt_by_engine(ka.addr) if k_road else None
    if j_mg:
        ok = {j_mg} | set(lot_alt(j_mg))
        if k_mg in ok:
            return "answer", j_mg, lot_alt(j_mg), "주소API 관리번호 + 카카오 동의"
        n = naver_api.lookup(q)
        n_mg = to_mgmt_by_engine(n.addr) if n.via == "address" else None
        if n_mg in ok:
            return "answer", j_mg, lot_alt(j_mg), "주소API 관리번호 + 네이버 동의"
        return "unknown", j_mg, [], "주소API와 카카오·네이버가 엇갈림"
    if not jrows and docs and not k_road:
        return "none", "", [], "주소API 결과 없음 + 카카오는 지번만(건물 없음)"
    if not jrows and not docs:
        if naver_api.lookup(q).via == "none":
            return "none", "", [], "주소API·카카오·네이버 모두 결과 없음"
    return "unknown", "", [], "주소API 결과 없음, 다른 곳은 건물 주소를 냄(또는 주소API 관리번호가 주소DB에 없음)"


# ---------------------------------------------------------------- 실행
def write(path, rows, mode="w"):
    new = mode == "w" or not path.exists()
    with open(path, mode, encoding="utf-8-sig" if new else "utf-8", newline="") as fp:
        w = csv.writer(fp)
        if new:
            w.writerow(COLS)
        for r in rows:
            w.writerow(r)


def run_local():
    rnd = random.Random(20261213)
    used = used_truths() | {r["truth_mgmt_no"] for r in csv.DictReader(
        open(ROOT / "data/eval/sbiz_kr_geocode.csv", encoding="utf-8-sig"))}
    out, rev = [], []
    for want, perC, nE, nF, perD in (("test3", 150, 300, 600, 200), ("dev", 100, 150, 300, 50)):
        store = load_store(want)
        if want == "dev":
            store = {b: v for b, v in store.items() if b not in used}
        bundles = []
        if want == "test3":
            bundles += bundle_A(store, rnd)
        bundles += bundle_C(store, rnd, perC)
        e, miss = bundle_E(want, nE)
        bundles += e
        bundles += bundle_F(want, nF)
        for i, (src, typ, text, expect, mg, alt, how) in enumerate(bundles, 1):
            out.append([f"T3{want[0].upper()}{i:05d}", src, typ, text, expect, mg, ";".join(alt), how, want])
        for i, (s, typ, x, y, b) in enumerate(bundle_D(store, rnd, perD), 1):
            rev.append([f"T3R{want[0].upper()}{i:05d}", s, typ, x, y, 4326, b, want])
        c = Counter((r[1].split("/")[0], r[2], r[4]) for r in out if r[8] == want)
        print(f"[{want}] 단지 정답 못 만든 행(건너뜀) {miss}")
        for k in sorted(c):
            print(f"  {k[0]:<8}{k[1]:<16}{k[2]:<8}{c[k]:>6}")
        print(f"  역지오코딩 {sum(1 for r in rev if r[7] == want):,}행")
    write(OUT_LOCAL, out)
    with open(OUT_REV, "w", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(["id", "source", "type", "x", "y", "srid", "truth_mgmt_no", "split"])
        w.writerows(rev)
    print(f"→ {OUT_LOCAL} ({len(out):,}행), {OUT_REV} ({len(rev):,}행)")


def run_ext():
    sizes = {"test3": {"B_영업_도로명": 500, "B_영업_지번": 200, "B_폐업_지번": 300,
                       "H_병원": 400, "H_약국": 200, "G_노외지번": 400},
             "dev": {"B_영업_도로명": 100, "B_영업_지번": 50, "B_폐업_지번": 50,
                     "H_병원": 80, "H_약국": 40, "G_노외지번": 100}}
    done = set()
    if OUT_EXT.exists():
        done = {r["id"] for r in csv.DictReader(open(OUT_EXT, encoding="utf-8-sig"))}
    todo = []
    for want in ("dev", "test3"):
        todo += [(want, *c) for c in ext_candidates(want, sizes[want])]
    todo = [t for t in todo if f"T3X:{t[1]}" not in done]
    print(f"외부 정답 만들 행 {len(todo):,} (이미 끝난 행 {len(done):,})", flush=True)
    st = Counter()
    for i, (want, key, src, typ, text) in enumerate(todo, 1):
        expect, mg, alt, how = ext_label(text)
        write(OUT_EXT, [[f"T3X:{key}", src, typ, text, expect, mg, ";".join(alt), how, want]], mode="a")
        st[(want, src, expect)] += 1
        if i % 100 == 0:
            print(f"  {i:,}/{len(todo):,}", flush=True)
    for k in sorted(st):
        print(f"  {k[0]:<6}{k[1]:<10}{k[2]:<8}{st[k]:>6}")
    print(f"→ {OUT_EXT}")


def run_patch_c():
    """1차 실행에서 '도로명' 칸 형식 때문에 0건이 된 합성 3유형만 만들어 t3_local.csv 뒤에 붙인다."""
    only = ("시군구생략_여러곳", "시군구생략_유일", "로빠짐")
    rnd = random.Random(20261214)
    used = used_truths() | {r["truth_mgmt_no"] for r in csv.DictReader(
        open(ROOT / "data/eval/sbiz_kr_geocode.csv", encoding="utf-8-sig"))}
    out = []
    for want, perC in (("test3", 150), ("dev", 100)):
        store = load_store(want)
        if want == "dev":
            store = {b: v for b, v in store.items() if b not in used}
        rows = bundle_C(store, rnd, perC, only)
        for i, (src, typ, text, expect, mg, alt, how) in enumerate(rows, 1):
            out.append([f"T3{want[0].upper()}C{i:04d}", src, typ, text, expect, mg, ";".join(alt), how, want])
        c = Counter((r[2], r[4]) for r in out if r[8] == want)
        print(f"[{want}]", dict(c))
    write(OUT_LOCAL, out, mode="a")
    print("→", OUT_LOCAL, f"+{len(out)}행")


def run_patch_f():
    """1차 실행에서 대지위치에 번지가 이미 있는데 한 번 더 붙인 입력을 고친다: 인허가 행을 지우고 다시 만든다."""
    rows = list(csv.DictReader(open(OUT_LOCAL, encoding="utf-8-sig")))
    keep = [[r[c] for c in COLS] for r in rows if not r["source"].startswith("F인허가")]
    devi = set()
    for f in (ROOT / "data/eval").glob("*.csv"):
        if f.name in ("t3_reverse.csv",) or f.name.startswith("t3_"):
            continue
        devi |= {r["input"].strip() for r in csv.DictReader(open(f, encoding="utf-8-sig")) if r.get("input")}
    new = []
    for want, nF in (("dev", 300), ("test3", 600)):
        fr = bundle_F(want, nF)
        if want == "dev":
            devi |= {t for _, _, t, *_ in fr}
        for i, (src, typ, text, expect, mg, alt, how) in enumerate(fr, 1):
            sp = "test3_drop" if want == "test3" and text.strip() in devi else want
            new.append([f"T3{want[0].upper()}F{i:04d}", src, typ, text, expect, mg, ";".join(alt), how, sp])
        print(f"[{want}]", dict(Counter((r[2], r[4], r[8]) for r in new if r[8].startswith(want))))
    write(OUT_LOCAL, keep + new)
    print("→", OUT_LOCAL, f"인허가 {len(new)}행 새로 씀")


if __name__ == "__main__":
    {"local": run_local, "ext": run_ext, "patch_c": run_patch_c, "patch_f": run_patch_f}[sys.argv[1]]()
