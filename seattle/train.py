"""Teach one robot to drive, in the light simulator, with PPO from stable-baselines3. Adapted from Elm Street Lab (MIT, see NOTICE), robot/src/train.py.

    uv run --group train python -m seattle.train <practice> <seed> [million steps]

Practice is summer, winter or mixed. The brain goes to data/brains/<practice>_<seed>.npz: weights w0 to w2, biases b0 to b2, and `curve`,
the share of practice deliveries that ended each way (rows of: steps, then CURVE). Nothing here is a result: those are driven in MuJoCo.

No practice delivery comes onto the street of the test (drive.HELD), so none is a test delivery or its way back, and no robot has driven there.
Nor does it meet the winter on show (seasons.SEED). It is the same block, though, and the same corners.
SEATTLE_BLOCK may name a pickle of (g, buildings, trees, plan, ...), to start faster.
"""
import os
import sys
import time
from pathlib import Path

for name in ("NUMBA_NUM_THREADS", "OMP_NUM_THREADS"):  # one process for each brain
    os.environ.setdefault(name, "1")

import numpy as np

from seattle import drive, env, seasons, things

BRAINS = Path(__file__).resolve().parent.parent / "data" / "brains"
PRACTICES = "summer", "winter", "mixed"
CURVE = env.ENDS[1:]  # columns of `curve`, after the steps
SHUFFLE = 2  # the seed of the practice deliveries
CHOOSING = 24  # practice deliveries kept aside, to choose between versions
WINTERS = 24  # different winters in one practice
DEPTHS = 0.01, 0.06  # metres of snow
ROBOTS = 512
PAY = 0.2, 10.0  # taken for each metre slid; given for arriving, and taken for every other end


def block():
    """Ground, buildings, trees and the plan of the snow, from the real data."""
    if os.environ.get("SEATTLE_BLOCK"):
        import pickle
        return pickle.loads(Path(os.environ["SEATTLE_BLOCK"]).read_bytes())[:4]
    from seattle import fetch, ground
    g, points = ground.build(), fetch.lidar()
    buildings = things.buildings(fetch.layer("buildings"), points, g)
    trees = things.trees(fetch.layer("trees"), points, g, fetch.flown())
    return g, buildings, trees, seasons.lay(g, buildings, trees)


def errands(world):
    """(deliveries to practise, deliveries to choose between versions with): all that fit on the block and never come onto the street of the test. A pair of places is in one of them only, both ways."""
    all_ = lambda n: drive.deliveries(world.g, world.blocked, n, SHUFFLE, world.map, drive.HELD, on=False)
    try:
        found = all_(10**6)
    except ValueError as e:  # it says how many there are
        found = all_(int(str(e).split()[1]))
    pairs = list(dict.fromkeys(frozenset((d.start, d.goal)) for d in found))
    kept = set(pairs[:CHOOSING // 2])
    return [d for d in found if frozenset((d.start, d.goal)) not in kept], [d for d in found if frozenset((d.start, d.goal)) in kept]


def winters(seed, n=WINTERS):
    """(case, depth, draw) of each practice winter."""
    rng = np.random.default_rng(seed)
    draws = rng.choice(np.setdiff1d(np.arange(1, 10_000), [seasons.SEED]), n, replace=False)
    return [(seasons.CASES[k % 3], round(float(rng.uniform(*DEPTHS)), 3), int(draws[k])) for k in range(n)]


def grounds(world, practice, seed):
    """The Grounds to practise on. In mixed practice half of the deliveries are in summer."""
    if practice not in PRACTICES:
        raise ValueError(f"no practice {practice!r}")
    base, far, zone = world.g.H.astype(np.float32), env.clear(world.blocked), env.zones(world)
    summer = [env.small(world.make("summer", "normal", seasons.DEPTH, 0), base, far, zone)]
    if practice == "summer":
        return summer
    winter = [env.small(world.make("winter", *w), base, far, zone) for w in winters(seed)]
    return winter + summer * (len(winter) if practice == "mixed" else 0)


def vector(practice):
    """The Practice as stable-baselines3 wants it."""
    import gymnasium as gym
    from stable_baselines3.common.vec_env import VecEnv

    class Vec(VecEnv):
        def __init__(self):
            self.log = []
            super().__init__(practice.n, gym.spaces.Box(-10, 10, (env.SENSES,), np.float32), gym.spaces.Box(-1, 1, (2,), np.float32))

        def reset(self):
            practice.reset(np.arange(practice.n))
            return practice.obs.copy()

        def step_async(self, actions):
            self.actions = actions

        def step_wait(self):
            o, r, end = practice.step(self.actions)
            r, done, ids, info = r.copy(), end > 0, np.flatnonzero(end), [{} for _ in range(practice.n)]
            for e in ids:
                info[e] = {"terminal_observation": o[e].copy(), "TimeLimit.truncated": False}
            self.log += end[ids].tolist()
            practice.reset(ids)
            return practice.obs.copy(), r, done, info

        def close(self):
            pass

        def get_attr(self, name, indices=None):
            return [None] * self.num_envs

        def set_attr(self, *args, **how):
            pass

        def env_method(self, *args, **how):
            return [None] * self.num_envs

        def env_is_wrapped(self, *args, **how):
            return [False] * self.num_envs

    return Vec()


def train(practice, seed, millions=12.0, out=BRAINS, pay=PAY):
    import torch
    from stable_baselines3 import PPO
    from stable_baselines3.common.callbacks import BaseCallback
    torch.set_num_threads(1)
    torch.manual_seed(seed)
    begun = time.time()
    g, buildings, trees, plan = block()
    world = drive.world(g, buildings, trees, plan, things.blocked(g, buildings, trees))
    vec = vector(env.Practice(grounds(world, practice, seed), errands(world)[0], world.map.edge, ROBOTS, seed, pay))
    print(f"{practice} {seed}: ready after {time.time() - begun:.0f} s", flush=True)
    total, curve = int(millions * 1e6), []

    class Log(BaseCallback):
        def _on_step(self):
            return True

        def _on_rollout_end(self):
            if len(vec.log) > 3000 or self.num_timesteps >= total:
                share = np.bincount(vec.log, minlength=len(env.ENDS))[1:] / max(len(vec.log), 1)
                curve.append((self.num_timesteps, *share))
                vec.log = []
                print(f"{practice} {seed}: {self.num_timesteps / 1e6:.1f}M " + " ".join(f"{n} {100 * s:.1f}%" for n, s in zip(CURVE, share)) + f" {time.time() - begun:.0f} s", flush=True)

    model = PPO("MlpPolicy", vec, seed=seed, n_steps=64, batch_size=4096, n_epochs=4, learning_rate=lambda left: 7e-4 * left + 5e-5, gamma=0.99,
                gae_lambda=0.95, clip_range=0.2, ent_coef=0.001, max_grad_norm=0.5, device="cpu",
                policy_kwargs=dict(net_arch=[128, 128], activation_fn=torch.nn.Tanh, log_std_init=-0.5))
    model.learn(total, Log())
    p = model.policy
    layers = [p.mlp_extractor.policy_net[0], p.mlp_extractor.policy_net[2], p.action_net]
    Path(out).mkdir(parents=True, exist_ok=True)
    file = Path(out) / f"{practice}_{seed}.npz"
    np.savez(file, curve=np.array(curve), **{f"{k}{i}": getattr(q, n).detach().numpy() for i, q in enumerate(layers) for k, n in (("w", "weight"), ("b", "bias"))})
    return file


if __name__ == "__main__":
    train(sys.argv[1], int(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else 12.0)
