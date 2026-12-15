from web.services.review import apply_bulk, paginate, toggle


def test_paginate_clamps_and_slices():
    rows = list(range(2, 62))   # 60 rows
    first = paginate(rows, 1, 25)
    assert (first.rows[0], len(first.rows), first.pages, first.first, first.last) == (2, 25, 3, 1, 25)
    last = paginate(rows, 99, 25)
    assert (last.page, len(last.rows), last.last) == (3, 10, 60)


def test_paginate_rejects_unknown_page_size():
    assert paginate([1, 2], 1, 7).per_page == 25


def test_paginate_empty():
    sl = paginate([], 1, 25)
    assert (sl.pages, sl.first, sl.last) == (1, 0, 0)


def test_bulk_actions_only_touch_their_rows():
    selected = frozenset({100})
    section, page = [1, 2, 3, 4], [1, 2]
    assert apply_bulk(selected, section, page, "select_page") == {100, 1, 2}
    assert apply_bulk(frozenset({1, 2, 3, 100}), section, page, "clear_page") == {3, 100}
    assert apply_bulk(selected, section, page, "select_all") == {100, 1, 2, 3, 4}
    assert apply_bulk(frozenset({1, 3, 100}), section, page, "clear_all") == {100}


def test_toggle():
    assert toggle(frozenset(), 5, True) == {5}
    assert toggle(frozenset({5}), 5, False) == frozenset()
