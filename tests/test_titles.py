from douban_tracker.titles import split_subject_title, is_latin_text

def test_split():
    assert split_subject_title("奥德赛 The Odyssey (2026)") == ("奥德赛", "The Odyssey", 2026)
    assert split_subject_title("寄生虫 기생충 (2019)") == ("寄生虫", "기생충", 2019)
    zh, orig, y = split_subject_title("三块广告牌 Three Billboards Outside Ebbing, Missouri (2017)")
    assert y == 2017 and orig.startswith("Three Billboards")
    assert split_subject_title("放牛班的春天 Les choristes (2004)")[1] == "Les choristes"

def test_latin():
    assert is_latin_text("The Odyssey")
    assert not is_latin_text("기생충")
    assert not is_latin_text("寄生虫")

def test_magnet():
    from douban_tracker.downloader import make_magnet
    m = make_magnet("A" * 40, "Coherence 2013")
    assert m.startswith("magnet:?xt=urn:btih:") and "tr=" in m