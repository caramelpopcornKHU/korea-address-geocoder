"""오타 보정용 이름 유사도.

한글을 자모로 풀어(NFD) 3글자 조각(trigram)이 얼마나 겹치는지로 잰다. 음절 단위로 자르면 짧은 한글 이름에서
오타 하나가 조각 대부분을 망가뜨리기 때문이다 (논현로 vs 논헌로: 음절 0.14, 자모 0.50).
"""
import re
import unicodedata

# 도로명 = 기본 이름 + 길 번호. 길 번호(30길, 43가길, 155번안길)는 오타로 고치지 않는다.
GIL = re.compile(r"^(?P<base>.+?(?:대로|로|길))(?P<gil>\d+[가-힣]{0,3}길)?$")


def trigrams(s: str) -> frozenset[str]:
    s = f"  {unicodedata.normalize('NFD', s)} "
    return frozenset(s[i:i + 3] for i in range(len(s) - 2))


def sim_t(a: frozenset, b: frozenset) -> float:
    """두 조각 묶음의 겹침 비율 (Jaccard)."""
    return len(a & b) / len(a | b) if (a or b) else 0.0


def sim(a: str, b: str) -> float:
    return sim_t(trigrams(a), trigrams(b))


def split_road(road: str) -> tuple[str, str]:
    """'논현로30길' → ('논현로', '30길'), '테헤란로' → ('테헤란로', '')"""
    m = GIL.match(road)
    return (m["base"], m["gil"] or "") if m else (road, "")


class TrigramIndex:
    """이름 목록과 각 이름의 조각 묶음. similar()로 비슷한 이름을 찾는다."""

    def __init__(self, names):
        self.entries = [(n, trigrams(n)) for n in names]
        self.names = frozenset(n for n, _ in self.entries)

    def similar(self, target: str, threshold: float, k: int = 3) -> list[tuple[float, str]]:
        """target과 가장 비슷한 k개 중 threshold 이상만 (점수, 이름)으로, 점수 높은 순. target 자신은 뺀다.
        (전체 목록을 한 줄씩 비교하므로 건물명처럼 큰 목록에서는 느리다)"""
        t = trigrams(target)
        scored = sorted(((sim_t(t, tb), n) for n, tb in self.entries if n != target), reverse=True)
        return [(s, n) for s, n in scored[:k] if s >= threshold]
