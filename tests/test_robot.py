import mujoco
import numpy as np
import pytest

from seattle import robot, seasons
from seattle.ground import CELL
from seattle.robot import STEP, hill, patch, run

G = 9.81


def went(path):
    return float(np.hypot(*(path[-1, :2] - path[0, :2])))


def moved_when_parked(grade, grip, **how):
    return went(run(hill(grade, grip=grip), 0, 0, 5, **how))


def climbs_hill(grade, grip, drag, **how):
    """Whether it goes on up at the end of 6 seconds, not only on the speed it came with."""
    path = run(hill(grade, grip=grip, drag=drag), 1, 0, 6, x=2, **how)
    return path[-1, 0] - path[-200, 0] > 0.1


def flat(size=241, **how):
    return patch(np.zeros((size, size)), **how)


def test_elm_street_steps():  # their result: 8 cm always, 18 cm never
    assert robot.climbs(.08)[0] and not robot.climbs(.18)[0]


def test_weight_and_balance():
    season = flat()
    for load, middle in ((0, .25), (10, (38 * .25 + 10 * .38) / 48)):
        m = robot.build(season, load=load)
        d = robot.place(m, season, 6, 6, 0)
        assert sum(m.body_mass) == pytest.approx(38 + load, abs=.01)
        assert d.subtree_com[0][2] - d.qpos[2] == pytest.approx(middle, abs=.002)
        for _ in range(200):
            robot.step(m, d, season)
        assert robot.loads(m, d).sum() == pytest.approx((38 + load) * G, rel=.01)
        assert abs(d.qpos[2]) < .005  # the load does not press it down
    assert robot.EMPTY < 54.4  # Washington law, without cargo


def test_tips_where_its_balance_says():
    """A stiff robot would tip at 45 degrees empty and 42 full. The springs give way, and ours tips at 40 and 36 sideways."""
    for load, stiff, stands in ((0, 45, 40), (10, 42, 36)):
        middle = (38 * robot.MIDDLE + load * robot.LOAD_MIDDLE) / (38 + load)
        assert np.degrees(np.arctan(.25 / middle)) == pytest.approx(stiff, abs=.5)
        for lean, falls in ((stands - 1, False), (stands + 2, True)):  # on a slope that grips like glue
            season = hill(np.tan(np.radians(lean)), grip=3)
            m = robot.build(season, load=load)
            d = robot.place(m, season, 6, 6, np.pi / 2)
            for _ in range(600):
                robot.step(m, d, season)
            assert (robot.pose(d)[3] < np.cos(np.radians(lean + 15))) == falls, (load, lean)


def test_speed_and_turning():
    path = run(flat(), 1.5, 0, 3, x=2)
    assert (path[-1, 0] - path[-200, 0]) / (199 * STEP) == pytest.approx(1.5, abs=.03)
    for v, w in ((0, 1), (1, .5), (1.5, 1)):
        turn = np.unwrap(run(flat(), v, w, 4)[:, 2])
        assert (turn[-1] - turn[300]) / (499 * STEP) == pytest.approx(w, rel=.15), (v, w)  # and to the south, as asked


def test_holds_when_grip_beats_grade():
    assert moved_when_parked(grade=.22, grip=.30) < .05
    assert moved_when_parked(grade=.22, grip=.30, turn=np.pi / 2) < .05


def test_the_brake_holds_for_minutes():  # motors alone creep: 5 mm a second and more on this hill
    path = run(hill(.22, grip=.8), 0, 0, 60)
    assert np.hypot(*(path[-1, :2] - path[400, :2])) < .02


def test_slides_when_grade_beats_grip():
    assert moved_when_parked(grade=.22, grip=.15) > .5


def test_drag_adds_to_the_hill():
    assert climbs_hill(.10, grip=.3, drag=.05) and not climbs_hill(.22, grip=.3, drag=.15)


@pytest.mark.parametrize("grip, drag", [(.25, .08), (.3, .2), (.6, .0)])
def test_climbs_as_steep_as_grip_less_drag(grip, drag):  # the rule of seasons.py and reach.py
    assert climbs_hill(grip - drag - .02, grip, drag) and not climbs_hill(grip - drag + .01, grip, drag)


def test_weak_motors_stop_before_the_grip_does():
    most = 6 * 4 / .12 / (38 * G)  # as a share of its weight
    assert most == pytest.approx(.536, abs=.001)
    assert climbs_hill(.45, .8, 0, torque=4) and not climbs_hill(.62, .8, 0, torque=4) and climbs_hill(.62, .8, 0, torque=8)


def test_drag_slows_but_never_pushes():
    assert went(run(flat(drag=.3), 0, 0, 3)) < .01
    season = flat(grip=.3, drag=.2)
    m = robot.build(season)
    d = robot.place(m, season, 6, 6, 0)
    m.actuator_gainprm[:] = m.actuator_biasprm[:] = 0  # free wheels, already rolling
    d.qvel[0], d.qvel[robot._own(m)["dofs"]], d.ctrl[:] = 1.5, 1.5 / robot.WHEEL, 1
    for _ in range(600):
        robot.step(m, d, season)
    far = d.qpos[0] - 6
    assert far == pytest.approx(1.5**2 / 2 / (.2 * G), rel=.2) and abs(d.qvel[0]) < .02


def test_grip_in_use_is_the_one_asked_for():  # MuJoCo takes the higher priority's, or else the larger of two
    season = flat()
    season.grip[:, 120:] = .07
    m = robot.build(season)
    d = robot.place(m, season, 6, 6, 0)
    for _ in range(100):
        robot.step(m, d, season)
    own, seen = robot._own(m), {True: set(), False: set()}
    for c in d.contact[:d.ncon]:
        wheel = next(g for g in c.geom if g in own["geoms"])
        ahead = d.geom_xpos[wheel][0] - 6
        if abs(ahead) > .1:
            seen[bool(ahead > 0)].add(round(float(c.friction[0]), 4))
    assert seen == {True: {.07}, False: {.8}}


def yaw_drift(left_grip, right_grip):
    season = flat(grip=left_grip)
    season.grip[121:] = right_grip  # south, which is right of a robot that faces east
    return abs(np.unwrap(run(season, 1.5, 0, 1.5, x=2, z=121 * CELL)[:, 2])[-1])


def test_grip_changes_under_each_wheel():
    assert yaw_drift(.8, .08) > yaw_drift(.8, .8) + .02


def test_hits_what_blocks_the_way_but_not_a_curb():
    season = flat()
    wall, none = np.zeros((241, 241), bool), np.zeros((241, 241), bool)
    wall[:, 150:] = True
    m = robot.build(season, wall)
    d = robot.place(m, season, 6, 6, 0)
    for _ in range(600):
        robot.drive(m, d, 1, 0)
        robot.step(m, d, season)
        if robot.touches(m, d, wall):
            break
    assert 0 < 150 * CELL - d.qpos[0] - robot.LENGTH / 2 < .06 and not robot.touches(m, d, none)


@pytest.mark.parametrize("gap", [.03, .05])
def test_a_wheel_on_the_ground_close_to_a_wall_is_no_hit(gap):
    season, wall = flat(), np.zeros((241, 241), bool)
    wall[150:] = True
    m = robot.build(season, wall)
    d = robot.place(m, season, 4, 150 * CELL - robot.WIDTH / 2 - gap, 0)
    for _ in range(400):
        robot.drive(m, d, 1, 0)
        robot.step(m, d, season)
        assert not robot.touches(m, d, wall)
    assert d.qpos[0] > 5


def test_snow_under_its_front_lifts_its_front():
    season = flat(grip=.5)
    season.top[:, 121:] += .09  # deep enough for the belly, and none of it under the wheels
    m = robot.build(season)
    d = robot.place(m, season, 121 * CELL, 6, 0)
    for _ in range(300):
        robot.drive(m, d, 0, 0)
        robot.step(m, d, season)
    assert d.xmat[1].reshape(3, 3)[2, 0] > .003


def belly_cost(depth, **how):
    """Share of its weight that holds it back beyond the drag on its wheels, from how steep it still climbs."""
    season = flat(grip=.5, snow=depth)
    m = robot.build(season)
    d = robot.place(m, season, 2, 6, 0)
    lift, back = [], []
    for k in range(800):
        robot.drive(m, d, 1, 0)
        robot.step(m, d, season, **how)
        if k > 400:
            lift.append(d.xfrc_applied[1, 2])
            back.append(-d.xfrc_applied[1, 0])
    return np.mean(lift) / (38 * G), np.mean(back) / (38 * G)


def test_belly_drags_in_deep_snow_only():
    limit = robot.CLEARANCE / seasons.SINK
    assert limit == pytest.approx(.075)
    assert belly_cost(.05) == (0, 0) and belly_cost(.07)[1] < .01
    shallow, deep = belly_cost(.085), belly_cost(.10)
    assert 0 < shallow[1] < deep[1] and 0 < shallow[0] < deep[0]
    assert belly_cost(.10, snow=(3000, 10000, .1))[1] > 1.5 * deep[1]  # the strength of snow is a guess


def test_no_snow_no_belly_drag_over_a_curb():
    H = np.zeros((161, 161))
    H[:, 80:] = .08
    season = patch(H)
    m = robot.build(season)
    d = robot.place(m, season, 3, 4, 0)
    for _ in range(400):
        robot.drive(m, d, 1, 0)
        robot.step(m, d, season)
        assert not d.xfrc_applied[1].any()


def test_a_window_is_the_same_ground():
    rng = np.random.default_rng(0)
    season = patch(np.cumsum(rng.normal(0, .0005, (400, 400)), 1))
    window = slice(100, 300), slice(50, 350)
    ends = []
    for w in (None, window):
        m = robot.build(season, window=w)
        d = robot.place(m, season, 8, 10, .3)
        for _ in range(400):
            robot.drive(m, d, 1, .2)
            robot.step(m, d, season)
        ends.append(robot.pose(d))
    assert np.allclose(*ends, atol=.02)  # the heights are rounded differently, and bumps make that grow


# What the reach model takes for granted, asked of the driven robot in 2 cm of snow

GRIP, DRAG = .25, .10


def steered(season, seconds, aim, x=8.0, z=None, v=1.0):
    """Metres gained uphill, and the farthest it strays sideways, with a driver that keeps the heading aim(x, side) asks for."""
    middle = season.ride.shape[0] * CELL / 2 if z is None else z
    m = robot.build(season)
    d, far = robot.place(m, season, x, middle, aim(x, 0.0)), 0.0
    for k in range(int(seconds / STEP)):
        if k % 20 == 0:
            at, side, turn, _ = robot.pose(d)
            off = (aim(at, side - middle) - turn + np.pi) % (2 * np.pi) - np.pi
            robot.drive(m, d, v if abs(off) < .5 else .3 * v, float(np.clip(2.5 * off, -1.5, 1.5)))
        robot.step(m, d, season)
        far = max(far, abs(robot.pose(d)[1] - middle))
    return robot.pose(d)[0] - x, far


def zigzag(slope, half, angle=55, seconds=40):
    """Metres gained uphill in a lane that leaves the robot's middle `half` a metre to each side."""
    way = [1]

    def aim(x, side):
        if way[0] * side > half:
            way[0] = -way[0]
        return way[0] * np.radians(angle)
    return steered(hill(slope, size=601, grip=GRIP, drag=DRAG), seconds, aim)[0]


def test_zigzag_helps_on_wide_ground_but_hardly_on_a_sidewalk():
    assert not climbs_hill(.18, GRIP, DRAG)  # straight up it needs 15% or less
    assert zigzag(.18, half=3) > 5
    assert zigzag(.18, half=.55) < 2  # every turn slides back what the slant won
    assert 2 < zigzag(.16, half=.55) < 8


def test_ice_counts_by_the_mean_of_six_wheels_only_in_small_patches():
    """reach.py takes the mean. A whole side on ice stops the robot even on the flat, as the other side then only turns it."""
    def gains(slope, ice):
        season = hill(slope, size=401, grip=GRIP, drag=DRAG)
        season.grip[ice] = .1
        return steered(season, 12, lambda x, side: -np.clip(side, -.2, .2), x=4)[0]

    def patches(seed, share, cells):
        on = np.random.default_rng(seed).random((401 // cells + 1,) * 2) < share
        return np.repeat(np.repeat(on, cells, 0), cells, 1)[:401, :401]
    assert GRIP - .15 / 6 - DRAG == pytest.approx(.125)  # what the mean allows with a sixth of the ground icy
    small, wide = ([gains(.06, patches(seed, 1 / 6, cells)) for seed in range(6)] for cells in (3, 8))  # 15 and 40 cm
    assert min(small) > 8 and sum(q < 3 for q in wide) >= 2
    assert min(gains(.10, patches(seed, .02, 8)) for seed in range(6)) > 8  # our share of ice
    side = np.zeros((401, 401), bool)
    side[:200] = True
    assert gains((GRIP + .1) / 2 - DRAG - .025, side) < 1


def test_a_short_run_up_is_enough():
    """Half a metre of good ground gives the speed that carries it over what RISE of reach.py allows."""
    def over(slope, long, room):
        x = np.arange(401) * CELL
        season = patch(np.tile(np.clip(x - 10, 0, long) * slope, (401, 1)), grip=GRIP, drag=DRAG)
        return run(season, 1.5, 0, 10, x=10 - .37 - room)[-1, 0] > 10 + long + .4
    assert over(.25, 1, .5) and not over(.25, 1, .1)  # lacks 10 cm of height, of 11.5
    assert not over(.25, 1.5, 2)  # lacks 15


def test_the_belly_costs_slope_beyond_the_wheels():
    def climbs_in(depth, slope):
        season = hill(slope, size=401, grip=GRIP, drag=seasons.drag("fresh snow", 1, depth), snow=depth)
        path = run(season, 1, 0, 8, x=10)
        return path[-1, 0] - path[-300, 0] > .1
    free = .25 - seasons.drag("fresh snow", 1, .09)
    assert free == pytest.approx(-.11) and not climbs_in(.09, free - .015) and climbs_in(.09, free - .06)
    assert climbs_in(.07, -.045)  # the belly is clear: grip less drag is -0.03
