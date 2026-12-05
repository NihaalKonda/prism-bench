import pytest

from app.robot.commands import ALL_MOTIONS, CommandError, parse_command, validate_plan

ALL = set(ALL_MOTIONS)


def test_twelve_directed_pours():
    assert len(ALL_MOTIONS) == 12 and len(ALL) == 12
    assert "pour_00_11" in ALL and "pour_11_00" in ALL and "pour_00_00" not in ALL


@pytest.mark.parametrize("text", ["POUR (0,0) -> (1,1)", "pour(0,0)->(1,1)", "  Pour ( 0 , 0 )  ->  ( 1 , 1 ) ", "POUR (0,0) to (1,1)"])
def test_parse_variants(text):
    cmd = parse_command(text)
    assert cmd.src == (0, 0) and cmd.dst == (1, 1)
    assert cmd.motion_key == "pour_00_11"


@pytest.mark.parametrize(
    "text, msg",
    [
        ("POUR (2,0) -> (1,1)", "not a cup"),
        ("POUR (1,1) -> (1,1)", "same cup"),
        ("MOVE (0,0) -> (1,1)", "Not a valid command"),
        ("POUR (0,0)", "Not a valid command"),
    ],
)
def test_parse_rejects(text, msg):
    with pytest.raises(CommandError, match=msg):
        parse_command(text)


def test_non_string_command_is_rejected():
    with pytest.raises(CommandError):
        parse_command({"from": [0, 0], "to": [1, 1]})


def test_valid_plan():
    v = validate_plan(["POUR (0,0) -> (1,0)", "POUR (0,1) -> (1,0)"], ALL, max_commands=6)
    assert v.valid and [c.motion_key for c in v.commands] == ["pour_00_10", "pour_01_10"]


def test_one_bad_command_invalidates_the_whole_plan():
    v = validate_plan(["POUR (0,0) -> (1,0)", "POUR (0,0) -> (0,0)"], ALL, max_commands=6)
    assert not v.valid
    assert [c.valid for c in v.checks] == [True, False]


def test_unmapped_motion_is_rejected():
    v = validate_plan(["POUR (0,0) -> (1,0)"], available_motions={"pour_01_10"}, max_commands=6)
    assert not v.valid and "No recorded motion" in v.checks[0].error


def test_command_limit():
    v = validate_plan(["POUR (0,0) -> (1,0)", "POUR (1,0) -> (0,0)"] * 2, ALL, max_commands=3)
    assert not v.valid and any("exceeds the limit" in e for e in v.errors)
