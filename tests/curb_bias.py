"""Prints how well curbs.find reads curbs of known height on made-up streets.

    OMP_NUM_THREADS=1 uv run python tests/curb_bias.py [streets per row]

The streets come from test_curbs.block: 2.4 ground points/m2, 2.5 cm noise, road crown, shrubs.
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).parents[1]), str(Path(__file__).parent)]
import test_curbs as t  # noqa: E402

from seattle import curbs  # noqa: E402


def one(job):
    seed, height, blur, cars = job
    t.BLUR = blur
    p = t.block(height=height, seed=10_000 + seed)
    if cars:
        t.add_cars(p, cars, seed)
    return [(c.source == "measured", c.height, c.half_gap) for c in curbs.find([t.street()], p)]


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 50
    print("true cm | smear sigma m | cars | measured | mean error cm | spread cm | halves within 5 cm")
    with ProcessPoolExecutor() as pool:
        for blur, cars in ((0.13, 0), (0.39, 0), (0.39, 0.3)):
            for height in (0, 0.05, 0.07, 0.10, 0.152, 0.20):
                jobs = [(s, height, blur, cars) for s in range(n)]
                sides = [c for r in pool.map(one, jobs, chunksize=5) for c in r]
                h = np.array([c[1] for c in sides if c[0]])
                even = np.mean([c[2] is not None and c[2] <= 0.05 for c in sides if c[0]]) if len(h) else np.nan
                error, spread = ((h - height).mean() * 100, h.std() * 100) if len(h) else (np.nan, np.nan)
                print(f"{height * 100:7.1f} | {blur:13.2f} | {cars:4.0%} | {len(h) / len(sides):8.0%} | "
                      f"{error:+13.1f} | {spread:9.1f} | {even:.0%}")


if __name__ == "__main__":
    main()
