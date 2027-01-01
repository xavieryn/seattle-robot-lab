"""Crown width of a tree from its trunk, for trees whose crown the laser could not measure.

The numbers are least squares fits (ours, on logarithms) to the park trees of Portland, Oregon; no row of that list is here.
Park trees grow wider than street trees: a fit is never used as it is, but scaled by what the laser saw on this block.
"""
import numpy as np

INCH = 0.0254
CREDITS = [dict(name="City of Portland, Parks tree inventory", what="crown width and height by trunk width: only our fitted numbers, none of their rows",
                licence="City of Portland Data Distribution Policy, provided as is; no named open licence", date="read 2026-12-31",
                url="https://services.arcgis.com/quVN97tn06YNGj9s/arcgis/rest/services/Park_Tree_Assessment/FeatureServer/0")]
SCALE = (0.5, 1.2)  # a tree lower or taller than its trunk promises has a narrower or wider crown, within this
# genus: crown a, b and height a, b, in metres from a trunk in inches: a * trunk ** b; then the thinnest and widest trunk in the fit
FITS = {
    "Prunus": (1.994, 0.569, 3.657, 0.365, 2, 32), "Crataegus": (2.554, 0.483, 3.697, 0.389, 1, 32),
    "Acer": (1.859, 0.649, 2.291, 0.644, 2, 52), "Aesculus": (1.295, 0.715, 2.199, 0.648, 2, 50),
    "Salix": (1.636, 0.622, 3.387, 0.420, 2, 53), "Pinus": (1.196, 0.696, 1.561, 0.798, 2, 39),
    "Malus": (1.988, 0.599, 2.109, 0.524, 2, 23), "Robinia": (1.799, 0.621, 5.105, 0.412, 1, 57),
    "Cornus": (1.782, 0.648, 2.518, 0.600, 1, 25), "Parrotia": (0.886, 1.036, 2.814, 0.522, 1, 20),
    "Fagus": (1.022, 0.861, 2.414, 0.702, 2, 48), "Quercus": (1.294, 0.783, 2.923, 0.626, 1, 58),
    "Gleditsia": (1.940, 0.685, 2.876, 0.566, 1, 24), "Magnolia": (1.530, 0.681, 2.650, 0.522, 1, 33),
    "Thuja": (1.683, 0.527, 2.642, 0.621, 1, 54),
    "small": (1.873, 0.601, 3.025, 0.444, 1, 31), "large": (1.522, 0.713, 2.584, 0.635, 1, 53), "conifer": (1.410, 0.618, 2.031, 0.798, 2, 60),
}
SMALL = {"Prunus", "Crataegus", "Malus", "Cornus", "Arbutus", "Ligustrum", "Parrotia"}
CONIFERS = {"Pinus", "Thuja", "Juniperus", "Taxus"}


def kind(genus):
    return "conifer" if genus in CONIFERS else "small" if genus in SMALL else "large"


def table(genus, trunk_m):
    """Height and crown width of a Portland park tree with this trunk."""
    a, b, c, d, least, most = FITS.get(genus) or FITS[kind(genus)]
    inches = np.clip(trunk_m / INCH, least, most)
    return float(c * inches**d), float(a * inches**b)


def seen(genus, trunk_m, height, floor=0.0):
    """Crown width of a tree whose height the laser measured; `floor` is the least width it saw."""
    tall, wide = table(genus, trunk_m)
    return max(wide * float(np.clip(height / tall, *SCALE)), floor)


def unseen(genus, trunk_m, measured):
    """Height and crown width of a tree the laser says nothing about.

    `measured`: (genus, trunk, height, crown or None) of the block's measured trees. The table is scaled by their
    middle ratio, of the same kind if there are three or more, else of all.
    """
    out = []
    for k, guess in enumerate(table(genus, trunk_m)):
        ratios = [(kind(m[0]), m[2 + k] / table(m[0], m[1])[k]) for m in measured if m[2 + k]]
        same = [r for name, r in ratios if name == kind(genus)]
        ratio = same if len(same) >= 3 else [r for _, r in ratios]
        out.append(guess * float(np.median(ratio)) if ratio else guess)
    return tuple(out)


def compare(trees, fit):
    """Each measured crown guessed without that tree: metres off, by the block fit, the table and the scaled table.

    `fit` is things._fit: a power law through trunks and crowns.
    """
    known = [t for t in trees if t.crown_from == "LiDAR"]
    off = {"block fit": [], "table and height": [], "table scaled by the block": [], "table alone": []}
    for t in known:
        rest = [o for o in known if o is not t]
        off["block fit"].append(fit([o.trunk_m for o in rest], [o.crown_m for o in rest])(t.trunk_m) - t.crown_m)
        off["table and height"].append(seen(t.genus, t.trunk_m, t.height) - t.crown_m)
        off["table scaled by the block"].append(unseen(t.genus, t.trunk_m, [(o.genus, o.trunk_m, o.height, o.crown_m) for o in rest])[1] - t.crown_m)
        off["table alone"].append(table(t.genus, t.trunk_m)[1] - t.crown_m)
    return {k: dict(mean_size=float(np.abs(v).mean()), median=float(np.median(v)), worst=float(np.abs(v).max())) for k, v in off.items()}
