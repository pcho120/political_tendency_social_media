from match_profiles import name_match, _clean_display_title, stage1_score


def test_name_match_exact():
    assert name_match('John', 'Doe', 'John Doe') == 100


def test_name_match_initial_last():
    assert name_match('Mary', 'Smith', 'M Smith') == 75


def test_name_match_nickname():
    # depends on inline nickname map (robert -> bob)
    assert name_match('Robert', 'Brown', 'Bob Brown') == 90


def test_clean_display_title_rejects_snippet():
    t = 'Plaintiff attorney Adam Deutsch represented the client in 2020 - X'
    assert _clean_display_title(t) == ''


def test_clean_display_title_accepts_name():
    t = 'Amy Feinberg (@SimplyFein) / Posts / X - Twitter'
    assert _clean_display_title(t) == 'Amy Feinberg'


def test_stage1_score_rejects_no_match():
    out = stage1_score('unknownhandle', 'Some Org LLP', '', 'Alice', 'Smith', 'SomeFirm')
    assert isinstance(out, dict)
    assert out.get('score', 0) == 0
    assert out.get('breakdown') == 'REJECT_NAME_GATE'


def test_stage1_score_accepts_display_match():
    out = stage1_score('someone', 'Alice Smith', '', 'Alice', 'Smith', 'SomeFirm')
    assert out.get('score') > 0
    assert out.get('name_match_source') in ('HANDLE', 'DISPLAY_NAME', 'HANDLE+DISPLAY_NAME')
