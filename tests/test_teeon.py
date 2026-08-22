from golf_dashboard.teeon import _players_available_from_text


def test_empty_cell_means_the_slot_is_wide_open():
    assert _players_available_from_text("") == 4
    assert _players_available_from_text("   ") == 4


def test_comma_separated_names_count_as_occupied_seats():
    assert _players_available_from_text("John Smith") == 3
    assert _players_available_from_text("Member, Golfer") == 2
    assert _players_available_from_text("Member, Golfer, Guest") == 1
    assert _players_available_from_text("A, B, C, D") == 0


def test_more_than_four_names_cannot_go_negative():
    assert _players_available_from_text("A, B, C, D, E") == 0
