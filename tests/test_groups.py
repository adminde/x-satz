import pytest

from xsatz.groups import Group, matches, members

PARTS = ["Trumpet 1", "Trumpet 2", "Trombone", "Snare", "Bass Drum"]


def test_patterns_match_part_names_without_regard_to_case():
    assert matches("Trumpet 2", ["trumpet*"])
    assert not matches("Trombone", ["Trumpet*"])
    assert Group("Brass", ["Trumpet*", "Trombone"]).holds("TROMBONE")


def test_a_group_gets_files_when_it_holds_some_but_not_all_parts():
    groups = [
        Group("Drums", ["Snare", "Bass Drum"]),
        Group("Brass", ["Trumpet*", "Trombone", "Horn"]),
        Group("Horns", ["Horn*"]),
        Group("Low Brass", ["Trombone", "Tuba"]),
        Group("Band", ["*"]),
    ]

    found = members(groups, PARTS)

    # In the order of the settings, with the parts in the order of the piece. A group with
    # one part repeats that part, a group with every part the full score and the band.
    assert [(group.name, held) for group, held in found] == [
        ("Drums", [3, 4]),
        ("Brass", [0, 1, 2]),
    ]


def test_a_group_with_the_name_of_a_part_is_refused():
    with pytest.raises(ValueError, match="'snare' has the name of a part"):
        members([Group("snare", ["Snare", "Bass Drum"])], PARTS)
