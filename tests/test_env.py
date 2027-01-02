"""The light simulator against MuJoCo, and what the robot senses."""
import json
from dataclasses import replace
from pathlib import Path

import numpy as np
import pytest
import shapely
from test_drive import city, order, town

from seattle import drive, env, robot, seasons, train
from seattle.ground import BUILDING, CELL
from seattle.robot import hill, patch

ROWS = Path(__file__).parent / "fixtures" / "light_moves.json"
MIDDLE = 241 * CELL / 2


def light(season, v, w, seconds, turn=0.0, x=MIDDLE, z=MIDDLE, rolling=0.0):
    """As robot.run(): rows of the whole state, one for each 0.2 s. `rolling`: metres a second at the start."""
    g = env.whole(season)
    q = env.still(x, z, turn, g)
    q[env.EAST], q[env.SOUTH], q[env.ASKED] = rolling * np.cos(turn), rolling * np.sin(turn), rolling
    out = [q.copy()]
    for _ in range(round(seconds / drive.LOOK)):
        env.move(q, v, w, g)
        out.append(q.copy())
    return np.array(out)


def far(path):
    return float(np.hypot(*(path[-1, :2] - path[0, :2])))


def pace(x, z, turn, dt):
    """Turning, and speed ahead and to the right, on average."""
    turn, dx, dz = np.unwrap(turn), np.diff(x) / dt, np.diff(z) / dt
    c, s = np.cos(turn[:-1]), np.sin(turn[:-1])
    return np.array([(turn[-1] - turn[0]) / (len(dx) * dt), (dx * c + dz * s).mean(), (dz * c - dx * s).mean()])


def test_the_rows_for_the_page_are_these():
    rows, kept = env.move_cases(), json.loads(ROWS.read_text())
    assert len(rows) == len(kept) >= 30 and sum(r["hit"] for r in rows) >= 2
    for r, k in zip(rows, kept):
        assert (r["ground"], r["command"], r["hit"]) == (k["ground"], k["command"], k["hit"])
        for name in ("before", "after", "rolled", "pitch", "roll", "slid"):
            assert r[name] == pytest.approx(k[name], abs=1e-9), (r["ground"], name)


@pytest.mark.parametrize("grip, drag", [(.6, 0), (.4, 0), (.3, .05), (.25, .08), (.25, .1), (.3, .2), (.1, 0)])
def test_climbs_as_steep_as_grip_less_drag(grip, drag):  # measured: both within 0.01 of the theory, from 0.6 down to 0.1
    for off, climbs in ((-.012, True), (.01, False)):
        season = hill(grip - drag + off, grip=grip, drag=drag)
        ours, theirs = light(season, 1, 0, 6, x=4.0), robot.run(season, 1, 0, 6, x=4.0)
        assert (ours[-1, 0] - ours[-6, 0] > .1) == (theirs[-1, 0] - theirs[-200, 0] > .1) == climbs


@pytest.mark.parametrize("grade, grip, drag, turn", [(.22, .15, 0, 0), (.22, .15, 0, .8), (.15, .1, 0, 1.57), (.22, .1, .05, 0), (.1, .05, 0, 1.57)])
def test_slides_as_far(grade, grip, drag, turn):  # measured: 3.9 to 5.5 m in 4 s, at most 3% apart
    season = hill(grade, grip=grip, drag=drag)
    ours, theirs = far(light(season, 0, 0, 4, turn, x=8)), far(robot.run(season, 0, 0, 4, x=8, turn=turn))
    assert ours == pytest.approx(theirs, rel=.05) and theirs > 2


def test_holds_when_grip_beats_grade():
    assert far(light(hill(.22, grip=.3), 0, 0, 5)) < .06 and far(light(hill(.1, grip=.05, drag=.08), 0, 0, 5)) < .15


def stop(season):
    """Metres from full speed to a stand: MuJoCo, light."""
    m = robot.build(season)
    d = robot.place(m, season, 3, MIDDLE, 0)
    v = drive.SPEEDS[1]
    for _ in range(300):
        robot.drive(m, d, v, 0)
        robot.step(m, d, season)
    x, speed, g = d.qpos[0], d.qvel[0], env.whole(season)
    for _ in range(900):
        v = max(v - drive.SLOWER * robot.STEP, 0)
        robot.drive(m, d, v, 0)
        robot.step(m, d, season)
    q = env.still(x, MIDDLE, 0, g)
    q[env.EAST], q[env.ASKED] = speed, drive.SPEEDS[1]
    for _ in range(23):
        env.move(q, 0, 0, g)
    return d.qpos[0] - x, q[0] - x


@pytest.mark.parametrize("grip, drag, grade", [(.8, 0, 0), (.6, 0, -.1), (.3, 0, 0), (.25, .1, 0), (.25, .1, -.1), (.1, 0, 0), (.15, 0, -.1)])
def test_stops_in_the_same_distance(grip, drag, grade):  # measured: 0.31 to 2.30 m, 1 to 4 cm apart, but 9 cm (0.45 and 0.36) at grip 0.3, which is just what braking needs
    theirs, ours = stop(hill(grade, grip=grip, drag=drag))
    assert ours == pytest.approx(theirs, abs=.10 if grip == .3 else .06)


@pytest.mark.parametrize("grip, drag", [(.8, 0), (.6, 0), (.25, .1), (.1, 0)])
def test_turns_alike(grip, drag):  # measured over 64 commands: 0.05 rad/s, 0.02 and 0.04 m/s apart on average; at most 0.2 m/s, sideways on ice
    off = []
    for v, w in ((0, .5), (0, 1.5), (1, .3), (1, .75), (1.5, .75), (1, 1.5)):
        season = patch(np.zeros((241, 241)), grip=grip, drag=drag)
        theirs, ours = robot.run(season, v, w, 3)[319:], light(season, v, w, 3)[8:]  # from 1.6 s on
        off.append(pace(*ours[:, :3].T, drive.LOOK) - pace(*theirs.T, robot.STEP))
    assert (np.abs(off).mean(0) < (.10, .05, .08)).all() and (np.abs(off).max(0) < (.27, .15, .22)).all()


@pytest.mark.parametrize("turn", [0, 1.57])
def test_turning_on_a_snowy_hill_slips_down_it(turn):  # a wheel that skids round does not hold the hill. Measured: 0.11 to 0.35 m/s in both, 0.03 apart
    season = hill(.1, grip=.25)
    for w in (.5, 1.5):
        ours, theirs = light(season, 0, w, 3, turn), robot.run(season, 0, w, 3, turn=turn)
        assert (ours[8, 0] - ours[-1, 0]) / 1.4 == pytest.approx((theirs[319, 0] - theirs[-1, 0]) / 1.4, abs=.06)
        assert ours[8, 0] - ours[-1, 0] > .1


@pytest.mark.parametrize("grip, angle, climbs, stops", [(.8, 0, .12, .18), (.25, 0, .06, .10), (.1, 0, .03, .08), (.6, 60, .06, .11)])
def test_steps(grip, angle, climbs, stops):
    """MuJoCo at 1 m/s: 14, 14, 11, 8 and 5 cm with grip 0.8, 0.6, 0.4, 0.25 and 0.1; about two thirds of it at 60 degrees. Ours is within 2 cm."""
    for height, over in ((climbs, True), (stops, False)):
        H = np.zeros((161, 161))
        H[:, 80:] = height
        a, middle = np.radians(angle), 161 * CELL / 2
        path = light(patch(H, grip=grip), 1, 0, 6, a, middle - 1.2 * np.cos(a), middle - 1.2 * np.sin(a))
        assert (path[:, 0] > middle + .45).any() == over == robot.climbs(height, 1, angle, grip=grip)[0]


def test_what_it_slid_and_rolled():
    icy, dry = light(hill(-.15, grip=.1), 0, 0, 4, x=4), light(hill(-.1), 1.5, 0, 4, x=3)
    assert icy[-1, env.SLID] == pytest.approx(far(icy), rel=.1) and dry[-1, env.SLID] == 0
    assert abs(icy[-1, env.ROLLED]) < .1 and dry[-1, env.ROLLED] == pytest.approx(1.5, abs=.02)


def test_hits_as_in_mujoco():
    wall = np.zeros((241, 241), bool)
    wall[:, 150:] = True
    for turn in (0, .5):
        season = patch(np.zeros(wall.shape))
        g, q = env.whole(season, env.clear(wall)), env.still(6, 6, turn, env.whole(season))
        m = robot.build(season, wall)
        d = robot.place(m, season, 6, 6, turn)
        for _ in range(100):
            if env.move(q, 1, 0, g):
                break
        for _ in range(1000):
            robot.drive(m, d, 1, 0)
            robot.step(m, d, season)
            if robot.touches(m, d, wall):
                break
        assert q[0] == pytest.approx(d.qpos[0], abs=.10) and q[0] > 6.3
        assert not env.hits(g.clear, 6, 6, turn)


# The ground, kept small

def test_a_season_in_two_bytes_is_the_same():
    g = town(slope=.05)
    g = replace(g, H=g.H[:, :800], S=g.S[:, :800], Q=g.Q[:, :800], x=g.x[:800])
    plan = seasons.lay(g, [], [])
    for name, case, depth in (("summer", "normal", .02), ("winter", "low", .055), ("winter", "high", .01)):
        season = seasons.make(g, [], [], name, case, plan=plan, depth=depth)
        none, zone = env.clear(np.zeros(g.S.shape, bool)), np.zeros(g.S.shape, np.uint8)
        a, b = env.whole(season), env.small(season, g.H, none, zone)
        rng = np.random.default_rng(0)
        for x, z, turn in zip(rng.uniform(2, 38, 300), rng.uniform(2, 38, 300), rng.uniform(-3, 3, 300)):
            assert env._height(a, x, z, True) == pytest.approx(env._height(b, x, z, True), abs=5e-4)
            assert env._height(a, x, z, False) == pytest.approx(env._height(b, x, z, False), abs=5e-4)
            assert env.under(a, x, z, turn)[2:4] == pytest.approx(env.under(b, x, z, turn)[2:4], abs=1e-6)


# Senses

CLEAR = np.array([6.0, 99.0, 0.0, 0.0])  # eyes that miss nothing


def sensed(season, x=6.0, z=6.0, turn=0.0, blocked=None, eyes=CLEAR, mirror=False, line=((6, 6), (11, 6)), **how):
    g, o = env.whole(season, None if blocked is None else env.clear(blocked)), np.zeros(env.SENSES, np.float32)
    q, r = env.still(x, z, turn, g), env.route(line)
    state = dict(v=0.0, w=0.0, asked=0.0, asked_turn=0.0, rolled=0.0, pitch=q[env.PITCH], roll=q[env.ROLL]) | how
    at = env.advance(r, len(r), 0, 0.0, x, z)
    env.sense(g, x, z, turn, *state.values(), r, len(r), *at, mirror, eyes, o)
    return o[:36] * env.FAR, o[36:81].reshape(5, 9) / 5, o[81:]


def box(rows, cols):
    b = np.zeros((241, 241), bool)
    b[rows, cols] = True
    return b


def test_rays():
    flat = patch(np.zeros((241, 241)))
    east = box(slice(None), slice(180, None))  # from x = 9 on
    rays = sensed(flat, blocked=east)[0]
    assert rays[0] == pytest.approx(3, abs=.15) and rays[18] == pytest.approx(6) and rays[3] == pytest.approx(3 / np.cos(np.pi / 6), abs=.2)
    assert sensed(flat, turn=np.pi / 2, blocked=east)[0][27] == pytest.approx(3, abs=.15)  # now on its left
    assert sensed(flat, turn=np.pi / 2, blocked=east, mirror=True)[0][9] == pytest.approx(3, abs=.15)
    assert (sensed(flat, blocked=east, eyes=np.array([.45, 99, 0, 0]))[0] == 6).all()  # rain: it sees 2.7 m
    assert (sensed(flat, blocked=east, eyes=np.array([6, 99, 0, 1.0]))[0] == 6).all()


def test_heights_are_against_the_plane_it_stands_on():
    assert np.abs(sensed(hill(.2))[1]).max() < 1e-3 and np.abs(sensed(hill(.2), turn=.7)[1]).max() < 1e-3
    H = np.zeros((241, 241))
    H[:, 140:] = .15  # a curb from x = 7
    seen = sensed(patch(H))[1]
    assert seen[1, 4] == pytest.approx(0, abs=.001) and seen[2, 4] == pytest.approx(.15, abs=.001)
    side = sensed(patch(H), turn=np.pi / 2)[1]  # the curb is on its left, at the first spokes
    assert side[3, 0] == pytest.approx(.15, abs=.001) and side[3, 8] == pytest.approx(0, abs=.001)
    assert sensed(patch(H), turn=np.pi / 2, mirror=True)[1][3, 8] == pytest.approx(.15, abs=.001)


def test_snow_hides_the_curb_and_the_grip_stays_secret():
    H = np.zeros((241, 241))
    H[:, 140:] = .05
    snow = np.where(H > 0, 0, .05)
    season = patch(H, snow=snow)
    assert sensed(season)[1][2, 4] == pytest.approx(sensed(season)[1][0, 4], abs=.001)
    a, b = (np.concatenate([o.ravel() for o in sensed(patch(H, grip=m, drag=c))]) for m, c in ((.8, 0), (.1, .1)))
    assert np.array_equal(a, b)


def test_it_does_not_see_beyond_what_sight_allows():
    season = patch(np.cumsum(np.full((241, 241), .002), 0) ** 2)
    near = sensed(season, eyes=np.array([6, 1.5, 0, 0]))[1]
    assert np.any(near[:3] != 0) and not near[3:].any()
    assert sensed(season, eyes=np.array([6, 1.5, 0, 0]))[2][-1] == pytest.approx(1.5 / 2.4)
    env.seed(1)
    noise = np.concatenate([sensed(patch(np.zeros((241, 241))), eyes=np.array([6, 99, .02, 0]))[1].ravel() for _ in range(50)])
    assert noise.std() == pytest.approx(.02, rel=.1)
    missed = np.concatenate([sensed(patch(np.zeros((241, 241))), eyes=np.array([6, 99, .02, .3]))[1].ravel() for _ in range(50)])
    assert (missed == 0).mean() == pytest.approx(.3, abs=.04)


def test_route_and_slip():
    _, _, o = sensed(hill(.1, grip=.25), v=.5, rolled=1.2, asked=1.5, asked_turn=-.75, w=.3)
    assert o[0] * 4 == pytest.approx(3, abs=.15) and o[1] == pytest.approx(1) and o[2] == pytest.approx(0, abs=1e-6) and o[3] * 4 == pytest.approx(5, abs=.1)
    assert o[6] * 5 == pytest.approx(2, abs=.15) and o[7:11] == pytest.approx([1 / 3, .2, 1, -.5])
    assert o[11] == pytest.approx(5 * np.arctan(.1), abs=1e-3) and o[13] == pytest.approx(.7)
    south = sensed(hill(.1), line=((6, 6), (6, 11)))[2]
    assert south[2] == pytest.approx(1)  # on its right


def test_sights_of_practice():
    all_ = env.every_sight()
    assert all_.shape == (75, 4) and all_[:, 0].min() == pytest.approx(5.2, abs=.05) and all_[:, 0].max() == 6 and all_[:, 1].min() == 1 and all_[:, 2].max() == .06 and all_[:, 3].max() == .15


# Practice and brains

@pytest.fixture(scope="module")
def place():
    g = town()
    w = city(g)
    return w, drive.deliveries(g, w.blocked, 12, 1, w.map)


def practice(place, n=32, seed=0, **how):
    w, ds = place
    return env.Practice([env.whole(w.season("summer"), env.clear(w.blocked), env.zones(w))], ds, w.map.edge, n, seed, **how)


def toward(p):
    """A hand-made driver that sees only the senses: it turns to the aim, and goes when it faces it."""
    o = p.obs[:, 81:]
    off = np.arctan2(o[:, 2], o[:, 1])
    v = np.where(np.abs(off) < .6, .7, 0) * np.minimum(1, .3 + o[:, 0] * 2)
    return np.column_stack([v - .5, np.clip(off * 1.6, -1, 1)])


def test_practice_can_be_solved_from_the_senses(place):
    w, ds = place
    level = [d for d in ds if (d.start[1] - 20) * (d.goal[1] - 20) > 0]  # it knows nothing of curbs
    p, ends, paid = practice((w, level)), np.zeros(len(env.ENDS), int), []
    for _ in range(900):
        _, r, e = p.step(toward(p))
        ends += np.bincount(e, minlength=len(env.ENDS))
        paid += r[e == 1].tolist()
        p.reset(np.flatnonzero(e))
    assert ends[1] > 20 and ends[1] / ends[1:].sum() > .9 and 9 < min(paid) and max(paid) < 11


def test_practice_pays_for_progress_and_ends(place):
    p = practice(place, pay=(.5, 7.0))
    idle = np.tile([-.5, 0.0], (32, 1))
    for k in range(75):
        _, r, e = p.step(idle)
        assert np.allclose(r[e == 0], -.02, atol=.01)
    assert (e == 3).all() and np.allclose(r, -7.02, atol=.01)  # stuck after 15 s


def test_a_metre_nearer_pays_one(place):
    """Less 0.02 for each look and the price of a changed command."""
    p = practice(place, 1, sights=CLEAR[None])
    line = p.lines[0]
    p.q[0] = env.still(line[0, 0], line[0, 1], np.arctan2(*(line[9, :2] - line[0, :2])[::-1]), p.grounds[0])
    p.errand[0], p.count[0], p.mirror[0], p.last[0] = 0, 0, False, (0, 0)
    p.count[0, 0], *p.aim[0] = env.advance(line, p.ns[0], 0, 0.0, *line[0, :2])
    before, paid = env._left(p.q[0], line, p.count[0, 0], *p.aim[0]), 0.0
    for _ in range(15):
        paid += p.step(np.array([[0.0, 0.0]]))[1][0] + .02
    gone = before - env._left(p.q[0], line, p.count[0, 0], *p.aim[0])
    assert gone > .8 and paid == pytest.approx(gone, rel=.01)


def test_practice_ends_where_it_would_tip(place):
    """A ledge of 12 cm under its left wheels leans it 14 degrees, which is allowed. One of 25 cm, 28 degrees, is not."""
    w, _ = place
    for high, ends in ((.12, False), (.25, True)):
        season = patch(np.zeros(w.g.S.shape))
        p = practice(place, 1, sights=CLEAR[None])
        for a in (season.ride, season.top):
            a[:510] += high  # north of z = 25.5
        p.grounds[0] = env.whole(season, env.clear(w.blocked), env.zones(w))
        p.q[0] = env.still(10, 25.5, 0, p.grounds[0])
        p.aim[0], p.count[0], p.errand[0] = (0, 1), 0, 0
        assert (p.step(np.array([[-.5, 0]]))[2][0] == 6) == ends


def test_practice_repeats_with_its_seed(place):
    a = practice(place, seed=5)
    acts = np.random.default_rng(0).uniform(-1, 1, (20, 32, 2))
    one = [a.step(x)[1].copy() for x in acts]
    b = practice(place, seed=5)
    assert np.array_equal(one, [b.step(x)[1].copy() for x in acts])


def small_brain(file):
    """Turns to the aim, nearly as toward() does, and looks a little at everything else."""
    w0, w1, w2 = np.zeros((128, env.SENSES)), np.eye(128), np.zeros((2, 128))
    w0[0, 81 + 2], w0[1, 81 + 1] = 1, 1  # sine and cosine of the way to the aim
    w0[2, :81] = .1
    w2[1, 0], w2[0, 1], w2[1, 2] = 1.6, .8, .01
    np.savez(file, w0=w0, w1=w1, w2=w2, b0=np.zeros(128), b1=np.zeros(128), b2=np.array([-.5, 0]), curve=np.zeros((1, 6)))


def test_a_brain_drives_in_mujoco(place, tmp_path):
    w, _ = place
    small_brain(tmp_path / "b.npz")
    d = order((10, 25.5), (40, 25.5), 2.0, w)
    brain = env.Brain(tmp_path / "b.npz")
    a = drive.run(d, "summer", world=w, act=brain)
    assert a.end == "arrived" and a.seconds < 60
    assert np.array_equal(a.path, drive.run(d, "summer", world=w, act=brain).path)  # the noise comes from the delivery
    dark = env.Brain(tmp_path / "b.npz", "snowfall", 1.0, lit=False, case="low")
    assert dark.eyes.tolist() == [pytest.approx(5.19, abs=.01), 1, .06, .15] and not np.array_equal(drive.run(d, "summer", world=w, act=dark).path, a.path)


def test_a_brain_and_practice_sense_the_same(place, tmp_path):
    """The same place gives the same numbers, whether the robot is in practice or in a State."""
    w, ds = place
    small_brain(tmp_path / "b.npz")
    p = practice(place, sights=CLEAR[None])
    brain = env.Brain(tmp_path / "b.npz")
    brain.eyes = CLEAR
    for e in np.flatnonzero(~p.mirror)[:5]:
        q, d = p.q[e], ds[p.errand[e]]
        brain(drive.State(q[0] + w.map.edge[0], q[1] + w.map.edge[1], q[2], 0., 0., (0., 0.), 0., q[env.PITCH], q[env.ROLL], np.array(d.route), d, w, w.season("summer")))
        same = np.r_[36:81, 88:96]  # not the rays, which have noise, and not the route: practice may begin on the way
        assert np.allclose(brain.o[same], p.obs[e][same], atol=1e-5)


def test_practice_never_sees_the_test(place):
    """Neither a test delivery nor its way back, nor the street that the test keeps for itself."""
    w, _ = place
    w.g.streets[drive.HELD] = shapely.LineString([(0, 28), (70, 28)])
    kept = train.CHOOSING
    train.CHOOSING = 2
    try:
        learn, choose = train.errands(w)
    finally:
        train.CHOOSING = kept
        del w.g.streets[drive.HELD]
    assert all(z < 20 for d in learn + choose for _, z in d.route)
    assert len(choose) == 2 and len(learn) >= 4
    pairs = [{frozenset((d.start, d.goal)) for d in ds} for ds in (learn, choose)]
    assert not pairs[0] & pairs[1]


@pytest.mark.parametrize("yard, ends", [(27.3, True), (26.5, False)])
def test_practice_ends_in_a_yard_too(place, yard, ends):
    """The rule of drive.py: 2 seconds with its middle off the sidewalk."""
    p = practice(place, 1, sights=CLEAR[None])
    p.q[0] = env.still(8, yard, 0, p.grounds[0])
    p.aim[0], p.count[0], p.errand[0] = (0, 1), 0, 0
    got = [p.step(np.array([[-.5, 0]]))[2][0] for _ in range(10)]
    assert got == [0] * 9 + [env.ENDS.index("left_path") if ends else 0]


def test_sliding_is_the_same_rule_as_in_drive():
    for ahead, aside, rolled in ((-.01, 0, 1.5), (-1, 0, .5), (1.5, 0, 1), (0, .3, 0), (1, .5, 1.5), (1.5, 0, -.5)):
        assert env.unasked(ahead, aside, rolled) == pytest.approx(drive._unasked(ahead, aside, rolled))


def test_possible():
    """Grip 0.25 less drag 0.1 climbs 15%. At 1.5 m/s it also gets over a little more than a metre of 24%, and MuJoCo says the same."""
    n = 401
    for long, can in ((.8, True), (3, False)):
        east = np.arange(n) * CELL
        season = patch(np.tile(.24 * np.clip(east - 10, 0, long), (n, 1)), grip=.25, drag=.1)
        line = env.route([(2, 10), (18, 10)])
        assert env.possible(env.whole(season), line, len(line)) == can
        assert (robot.run(season, 1.5, 0, 14, x=2, z=10)[-1, 0] > 10 + long + .5) == can
        assert (light(season, 1.5, 0, 14, x=2, z=10)[-1, 0] > 10 + long + .5) == can
    assert env.possible(env.whole(hill(.24, size=n)), line, len(line)) and not env.possible(env.whole(hill(.16, size=n, grip=.25, drag=.1)), line, len(line))


@pytest.mark.parametrize("over, can", [(.05, True), (.2, False)])
def test_a_sideways_slope_takes_grip_from_a_climb(over, can):
    """Grip 0.25 holds 0.15 uphill and 0.1 of drag only where little of it is needed sideways."""
    n = 401
    X, Z = np.meshgrid(np.arange(n) * CELL, np.arange(n) * CELL)
    line = env.route([(2, 10), (18, 10)])
    assert env.possible(env.whole(patch(.12 * X + over * Z, grip=.25, drag=.1)), line, len(line)) == can


def test_practice_leaves_out_what_nobody_can_do(place):
    w, ds = place
    steep = env.whole(patch(np.tile(np.arange(1400) * CELL * .3, (800, 1)), grip=.2, drag=.1), env.clear(w.blocked), env.zones(w))
    with pytest.raises(ValueError, match="no delivery is possible"):
        env.Practice([steep], [d for d in ds if d.goal[0] > d.start[0] + 10], w.map.edge, 4)


def test_the_winter_on_show_is_never_practised(monkeypatch):
    """Even if the dice would choose it every time."""
    asked = []

    class Dice:
        choice = lambda self, of, n, replace: asked.append(of) or of[:n]
        uniform = lambda self, *a: .02
    monkeypatch.setattr(np.random, "default_rng", lambda seed: Dice())
    train.winters(1)
    assert seasons.SEED not in asked[0] and len(asked[0]) > 9000


def test_practice_winters():
    made = train.winters(1)
    assert len(made) == 24 and {c for c, *_ in made} == set(seasons.CASES) and seasons.SEED not in {s for *_, s in made}
    assert .01 <= min(d for _, d, _ in made) < .02 and .05 < max(d for _, d, _ in made) <= .06
    assert made != train.winters(2)


@pytest.mark.parametrize("file", sorted(train.BRAINS.glob("*.npz")), ids=lambda f: f.stem)
def test_brains_on_disk(file):
    assert file.stem.rsplit("_", 1)[0] in train.PRACTICES
    with np.load(file) as f:
        assert f["w0"].shape == (128, env.SENSES) and f["w2"].shape == (2, 128) and f["curve"].shape[1] == 1 + len(train.CURVE)
        assert all(np.isfinite(f[k]).all() for k in f.files)
