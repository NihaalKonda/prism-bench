import pytest

from app.sim.world import SimWorld


def world(**cups):
    state = {"(0,0)": "empty", "(1,0)": "empty", "(0,1)": "empty", "(1,1)": "empty"}
    state.update({f"({k[1]},{k[2]})": v for k, v in cups.items()})
    return SimWorld(state)


@pytest.mark.parametrize(
    "a, b, expected",
    [("red", "blue", "purple"), ("blue", "yellow", "green"), ("red", "yellow", "orange"), ("green", "blue", "green")],
)
def test_mixing(a, b, expected):
    w = world(c00=a, c10=b)
    w.pour((0, 0), (1, 0))
    assert w.labels()["(1,0)"] == expected
    assert w.labels()["(0,0)"] == "empty"


def test_clear_water_dilutes():
    w = world(c00="red", c10="clear water")
    w.pour((0, 0), (1, 0))
    assert w.labels()["(1,0)"] == "light red"


def test_pouring_an_empty_cup_changes_nothing():
    w = world(c10="blue")
    assert w.pour((0, 0), (1, 0)) == (0.0, 0.0)
    assert w.labels()["(1,0)"] == "blue"


def test_overflow_spills():
    w = world(c00="red", c10="blue", c01="yellow", c11="clear water")
    w.pour((0, 0), (1, 1))
    w.pour((1, 0), (1, 1))
    moved, spilled = w.pour((0, 1), (1, 1))
    assert moved == pytest.approx(1.0) and spilled == pytest.approx(1.0)


def test_bad_state_changes_nothing():
    w = world(c00="red")
    with pytest.raises(ValueError):
        w.set_state({"(1,0)": "blue", "(0,1)": "chartreuse"})
    assert w.labels()["(1,0)"] == "empty"


def test_render_size():
    assert world(c00="red").render(640, 480).size == (640, 480)
