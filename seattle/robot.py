"""The robot, and the MuJoCo model it drives in. Adapted from Elm Street Lab (MIT, see NOTICE), robot/src/robot.py.

A cooler on six driven wheels. It turns like a tank, by driving the left and right wheels at different speeds.
In MuJoCo x is east, y is north and z is up, in metres from the north-west corner of the season's grids, so x = column and -y = row.
Every number is listed in docs/ASSUMPTIONS.md with its source or the word "guess".
"""
from types import SimpleNamespace

import mujoco
import numpy as np
from numba import njit

from seattle.ground import CELL
from seattle.seasons import SINK

EMPTY, LOADS = 38.0, (0.0, 3.5, 10.0)  # kg
LENGTH, WIDTH, HEIGHT = 0.70, 0.57, 0.57  # metres, of the body; the wheels stand out 2 cm more in front and behind
WHEEL, TREAD, WHEEL_MASS = 0.12, 0.09, 1.0  # radius and width in metres, kg
AXLES, TRACK = (0.25, 0.0, -0.25), (WIDTH - TREAD) / 2  # metres ahead of and beside the middle
CLEARANCE = 0.06  # metres under the belly
BELLY = 0.60, 2 * TRACK - TREAD - 0.02  # metres, its length and its width between the wheels
MIDDLE, LOAD_MIDDLE = 0.25, 0.38  # metres above the ground, centres of mass of the empty robot and of its load
TORQUE, TORQUES = 8.0, (4.0, 8.0, 12.0)  # N m at each wheel
GAIN = 30.0  # N m for each radian a second that a wheel is too slow
STIFF, DAMP, TRAVEL = 3000.0, 150.0, 0.05  # N/m, N s/m and metres, of the spring at each wheel
STEP = 0.005  # seconds of physics
SKID = 2.1  # a robot that skids round turns this much less than its wheels ask for, on dry concrete; set from the model itself
SQUEEZE, PLOUGH, RUB = 1000.0, 3000.0, 0.1  # of fresh snow: Pa under the belly when half flat, Pa against its front, grip on its skin
STILL = 0.03  # metres a second, below which drag fades, so that it never pushes
PARKED = 0.05  # metres a second: the wheels lock when told to stop and slower than this
WALL = 1.0  # metres that whatever blocks the way stands above the ground


def _xml(rows, cols, rise, at, load, torque):
    box = lambda name, long, wide, low, high, extra: (
        f'<geom name="{name}" type="box" size="{long / 2} {wide / 2} {(high - low) / 2}" pos="0 0 {(high + low) / 2}" {extra}/>')
    sprung = EMPTY - 6 * WHEEL_MASS
    middle = (EMPTY * MIDDLE - 6 * WHEEL_MASS * WHEEL) / sprung  # of what the springs carry
    sag = (sprung + load) * 9.81 / 6 / STIFF  # so that every load rides equally high
    ghost = 'contype="0" conaffinity="0"'
    wheels = "".join(
        f'<body name="w{k}{s}" pos="{x} {y} {WHEEL}"><joint name="s{k}{s}" type="slide" axis="0 0 1" range="-{TRAVEL} {TRAVEL}" stiffness="{STIFF}" damping="{DAMP}" springref="{-sag}"/>'
        f'<joint name="j{k}{s}" axis="0 1 0" damping=".002" armature=".01" frictionloss=".001" solimpfriction=".9999 .9999 .001"/>'
        f'<geom name="g{k}{s}" type="cylinder" size="{WHEEL} {TREAD / 2}" euler="90 0 0" mass="{WHEEL_MASS}" priority="1" friction="1 .005 .0001"/></body>'
        for k, x in enumerate(AXLES) for s, y in (("l", TRACK), ("r", -TRACK)))
    motors = "".join(f'<velocity joint="j{k}{s}" kv="{GAIN}" forcerange="-{torque} {torque}"/>' for k in range(3) for s in "lr")
    return f'''<mujoco><option timestep="{STEP}" integrator="implicitfast" cone="elliptic" impratio="10"/><size memory="64M"/>
<asset><hfield name="ground" nrow="{rows}" ncol="{cols}" size="{(cols - 1) * CELL / 2} {(rows - 1) * CELL / 2} {rise} .1"/></asset>
<worldbody><geom name="ground" type="hfield" hfield="ground" pos="{at[0]} {at[1]} {at[2]}" contype="1" conaffinity="1" friction="0 0 0"/>
<body name="robot"><freejoint name="root"/>
{box("belly", *BELLY, CLEARANCE, 2 * WHEEL + .02, 'mass="0" friction=".3"')}{box("body", LENGTH, WIDTH, 2 * WHEEL + .02, HEIGHT, 'mass="0" friction=".3"')}
{box("machine", .6, .4, middle - .1, middle + .1, f'mass="{sprung}" {ghost}')}{box("load", .4, .32, LOAD_MIDDLE - .17, LOAD_MIDDLE + .17, f'mass="{max(load, 1e-6)}" {ghost}')}
{wheels}</body></worldbody><actuator>{motors}</actuator></mujoco>'''


def build(season, blocked=None, load=0.0, torque=TORQUE, window=None):
    """The model for this season. What is `blocked` stands up like a wall. `window`, slices of rows and columns, cuts out a part to save memory."""
    rows, cols = window or (slice(0, season.ride.shape[0]), slice(0, season.ride.shape[1]))
    H = season.ride[rows, cols].astype(float)
    if blocked is not None:
        H = H + WALL * blocked[rows, cols]
    low, rise = H.min(), max(np.ptp(H), 0.001)
    middle = (cols.start + H.shape[1] / 2) * CELL, -(rows.start + H.shape[0] / 2) * CELL, low  # must be in the text: MuJoCo finds what is near by where things were when it read it
    m = mujoco.MjModel.from_xml_string(_xml(*H.shape, rise, middle, load, torque))
    m.hfield_data[:] = ((H - low) / rise)[::-1].ravel()
    return m


def place(m, season, x, z, turn):
    """The robot standing still at (x, z), metres from the corner of the grid, facing `turn`, which goes from east to south."""
    d = mujoco.MjData(m)
    c, s = np.cos(turn), np.sin(turn)
    under = [(x + a * c - b * s, z + a * s + b * c) for a in AXLES for b in (-TRACK, TRACK)]
    y = [float(season.ride[int(q / CELL), int(p / CELL)]) for p, q in under]
    A = np.column_stack([np.ones(6), np.array(under) - (x, z)])
    level, east, south = np.linalg.lstsq(A, np.array(y), rcond=None)[0]
    up = np.array([-east, south, 1.0]) / np.sqrt(1 + east**2 + south**2)
    ahead = np.array([c, -s, 0.0])
    ahead -= up * (ahead @ up)
    ahead /= np.linalg.norm(ahead)
    mujoco.mju_mat2Quat(d.qpos[3:7], np.column_stack([ahead, np.cross(up, ahead), up]).ravel())
    d.qpos[:3] = x, -z, level + max(0, np.max(np.array(y) - A @ (level, east, south))) + 0.002
    mujoco.mj_forward(m, d)
    return d


def drive(m, d, v, w):
    """Ask for `v` metres a second ahead and `w` radians a second from east to south."""
    left, right = (v + w * TRACK * SKID) / WHEEL, (v - w * TRACK * SKID) / WHEEL
    d.ctrl[:] = (left, right) * 3


def pose(d):
    """x, z, turn, and how upright it is: 1 standing, 0 on its side."""
    q = d.qpos[3:7]
    turn = -np.arctan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2]**2 + q[3]**2))
    return d.qpos[0], -d.qpos[1], turn, 1 - 2 * (q[1]**2 + q[2]**2)


@njit(cache=True)
def _forces(at, load, R, spot, v, spin, top, ride, grip, drag, squeeze, plough, rub, mu, force, body):
    """Grip under each wheel into `mu`, drag on each into `force`, and the snow's push on the belly into `body` (force, then torque)."""
    rows, cols = ride.shape
    for k in range(6):
        i = min(max(int(-at[k, 1] / CELL), 0), rows - 1)
        j = min(max(int(at[k, 0] / CELL), 0), cols - 1)
        mu[k] = grip[i, j]
        a, b, c = at[k] - spot
        vx, vy = v[0] + spin[1] * c - spin[2] * b, v[1] + spin[2] * a - spin[0] * c
        pull = -drag[i, j] * load[k] / max(np.hypot(vx, vy), STILL)
        force[k, 0], force[k, 1] = pull * vx, pull * vy
    body[:] = 0
    slower = max(np.hypot(v[0], v[1]), STILL)
    n, across = 6, 3
    for p in range(n):
        for q in range(across):
            a, b = (0.5 - p / (n - 1)) * BELLY[0], (q / (across - 1) - 0.5) * BELLY[1]
            arm = R[:, 0] * a + R[:, 1] * b + R[:, 2] * CLEARANCE
            x, y, h = spot + arm
            i = min(max(int(-y / CELL), 0), rows - 1)
            j = min(max(int(x / CELL), 0), cols - 1)
            snow = (top[i, j] - ride[i, j]) / SINK
            into = top[i, j] - h
            if snow <= 1e-4 or into <= 0:
                continue
            into = min(into, 0.9 * snow)
            lift = squeeze * into / (snow - into) * BELLY[0] * BELLY[1] / (n * across)
            back = rub * lift
            if p == 0:  # its front pushes the snow away
                back += plough * into * BELLY[1] / across
            f = np.array([-back * v[0] / slower, -back * v[1] / slower, lift])
            body[:3] += f
            body[3:] += np.cross(arm, f)


def _own(m):
    """Numbers of the parts that step() touches: they are the same in every model that build() makes."""
    if not _own.found:
        names = [f"{k}{s}" for k in range(3) for s in "lr"]
        _own.found.update(robot=m.body("robot").id, bodies=np.array([m.body("w" + n).id for n in names]), geoms=np.array([m.geom("g" + n).id for n in names]),
                          dofs=np.array([m.joint("j" + n).dofadr[0] for n in names]), skin=np.array([m.geom(n).id for n in ("belly", "body")]), ground=m.geom("ground").id)
    return _own.found


_own.found = {}


def loads(m, d):
    """Newtons on each wheel, in the order of the motors."""
    own, n = _own(m), d.ncon
    pair, at = d.contact.geom[:n], d.contact.efc_address[:n]
    push = np.where(at >= 0, d.efc_force[np.maximum(at, 0)], 0.0) if n else np.zeros(0)
    return np.array([push[(pair == g).any(1)].sum() for g in own["geoms"]]) if n else np.zeros(6)


def step(m, d, season, snow=(SQUEEZE, PLOUGH, RUB)):
    """One step of physics on this season: grip and drag as they are under each wheel now, and snow against the belly."""
    own = _own(m)
    mu, force, body = np.empty(6), np.empty((6, 2)), np.empty(6)
    R = d.xmat[own["robot"]].reshape(3, 3).copy()
    _forces(d.geom_xpos[own["geoms"]], loads(m, d), R, d.qpos[:3].copy(), d.qvel[:3].copy(), R @ d.qvel[3:6], season.top, season.ride, season.grip, season.drag, *snow, mu, force, body)
    m.geom_friction[own["geoms"], 0] = np.maximum(mu, 1e-5)
    d.xfrc_applied[own["bodies"], :2] = force
    d.xfrc_applied[own["robot"], :3] = body[:3]
    d.xfrc_applied[own["robot"], 3:] = body[3:] - np.cross(d.xipos[own["robot"]] - d.qpos[:3], body[:3])  # MuJoCo pushes at the centre of mass
    stop = not d.ctrl.any() and np.abs(d.qvel[own["dofs"]]).max() * WHEEL < PARKED
    m.dof_frictionloss[own["dofs"]] = m.actuator_forcerange[0, 1] if stop else 0.001
    mujoco.mj_step(m, d)


def touches(m, d, blocked):
    """Whether its skin or a wheel touches the side of something that blocks the way. Scraping a curb is not that, nor is standing on the ground beside a wall."""
    own, n = _own(m), d.ncon
    if not n:
        return False
    skin = np.isin(d.contact.geom[:n], np.concatenate([own["skin"], own["geoms"]])).any(1) & (np.abs(d.contact.frame[:n, 2]) < 0.7)  # pushed aside, not up
    for x, y, _ in d.contact.pos[:n][skin]:
        i, j = int(-y / CELL), int(x / CELL)
        if blocked[max(i - 1, 0):i + 2, max(j - 1, 0):j + 2].any():
            return True
    return False


# Test grounds

def patch(H, grip=0.8, drag=0.0, snow=0.0):
    """A made-up season on the ground H: the same everywhere, or grids."""
    full = lambda a: np.broadcast_to(np.asarray(a, np.float32), H.shape).copy()
    top = full(H + snow)
    return SimpleNamespace(top=top, ride=full(top - SINK * np.asarray(snow)), grip=full(grip), drag=full(drag))


def hill(grade, size=241, **how):
    """Ground that rises `grade` towards the east."""
    return patch(np.tile(np.arange(size) * CELL * grade, (size, 1)), **how)


def climbs(height, speed=1.0, angle=0.0, down=False, **how):
    """Whether the whole robot gets over a step, and how far it leaned, in degrees."""
    n = 161
    H = np.zeros((n, n))
    H[:, n // 2:] = -height if down else height
    season, a, middle = patch(H, grip=how.pop("grip", 0.8)), np.radians(angle), n * CELL / 2
    m = build(season, **how)
    d, least = place(m, season, middle - 1.2 * np.cos(a), middle - 1.2 * np.sin(a), a), 1.0
    for _ in range(int(6 / STEP)):
        drive(m, d, speed, 0)
        step(m, d, season)
        least = min(least, pose(d)[3])
        if d.qpos[0] > middle + 1.2:
            break
    return bool(d.qpos[0] > middle + 0.45 and pose(d)[3] > 0.7), float(np.degrees(np.arccos(np.clip(least, -1, 1))))


def run(season, v, w, seconds, x=None, z=None, turn=0.0, **how):
    """Drive with one command, from the middle of a made-up ground. Rows of x, z, turn, one for each step."""
    m = build(season, **how)
    middle = season.ride.shape[0] * CELL / 2
    d = place(m, season, middle if x is None else x, middle if z is None else z, turn)
    out = []
    for _ in range(int(seconds / STEP)):
        drive(m, d, v, w)
        step(m, d, season)
        out.append(pose(d)[:3])
    return np.array(out)
