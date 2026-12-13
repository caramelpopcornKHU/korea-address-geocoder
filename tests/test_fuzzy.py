from engine.fuzzy import sim, split_road


def test_jamo_sim_typo_beats_other_road():
    assert sim("논현로", "논헌로") > sim("논현로", "테헤란로")
    assert sim("논현로", "논헌로") >= 0.4


def test_split_road():
    assert split_road("논현로30길") == ("논현로", "30길")
    assert split_road("강남대로94길") == ("강남대로", "94길")
    assert split_road("테헤란로") == ("테헤란로", "")
    assert split_road("남부순환로365길") == ("남부순환로", "365길")


def test_split_road_suffix():
    assert split_road("성내천로43가길") == ("성내천로", "43가길")
    assert split_road("은구비로155번안길") == ("은구비로", "155번안길")
    assert split_road("흥덕2로75번길") == ("흥덕2로", "75번길")
