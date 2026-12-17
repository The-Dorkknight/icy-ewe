# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Made-up Kinect-v2-style depth frames of a room with an object on a turntable.

NOT real Kinect data. A ray-casting simulator: 512x424 depth, 70 x 60 degree view, a room (back wall,
side wall, table, floor, shelf, a laptop near the edge of the view, a chair), a turntable and a random
object. Noise: per-pixel Gaussian with sigma = (0.6 + 0.7 z) mm (the centre-patch figures published for the
Kinect v2: 1.1 mm at 0.8 m, 1.4 at 1.5 m, 2.7 at 3 m) times a corner factor up to 4 (published corner
values are several times the centre's; the exact factor is an ASSUMPTION), no depth at grazing angles
(most pixels below 12 degrees), 0.3% random dropouts, and mixed "flying" pixels at depth edges.
Used only by tools/bg_bench.py and the tests."""
import numpy as np

W, H = 512, 424
FX = FY = 366.0
CX, CY = 255.5, 211.5
PITCH = np.deg2rad(12.0)              # the camera looks down at the table a little
TURNTABLE_C = np.array([0.0, 0.31, 1.0])     # world: x right, y down, z forward; camera at the origin
TURNTABLE_R = 0.17


def intrinsics():
    return np.array([[FX, 0, CX], [0, FY, CY], [0, 0, 1.0]])


def _rot_x(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


def _rot_y(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def rays(yaw_deg=0.0):
    """World ray directions with z-component 1 in camera space (so t is the depth)."""
    u, v = np.meshgrid(np.arange(W), np.arange(H))
    d = np.stack([(u - CX) / FX, (v - CY) / FY, np.ones_like(u, dtype=float)], -1).reshape(-1, 3)
    R = _rot_y(np.deg2rad(yaw_deg)) @ _rot_x(-PITCH)
    return d, d @ R.T


def _plane(o, dw, n, c):
    den = dw @ n
    with np.errstate(divide="ignore", invalid="ignore"):
        t = (c - o @ n) / den
    return np.where((den != 0) & (t > 0), t, np.inf), den


def _box(o, dw, lo, hi):
    with np.errstate(divide="ignore", invalid="ignore"):
        t1, t2 = (lo - o) / dw, (hi - o) / dw
    tn = np.minimum(t1, t2).max(axis=-1)
    tf = np.maximum(t1, t2).min(axis=-1)
    return np.where((tn <= tf) & (tf > 0), np.where(tn > 0, tn, tf), np.inf)


def _ellipsoid(o, dw, c, r):
    oc = (o - c) / r
    dd = dw / r
    a = (dd * dd).sum(-1)
    b = 2 * (oc * dd).sum(-1)
    cc = (oc * oc).sum(-1) - 1
    disc = b * b - 4 * a * cc
    with np.errstate(invalid="ignore", divide="ignore"):
        t = (-b - np.sqrt(disc)) / (2 * a)
    return np.where((disc > 0) & (t > 0), t, np.inf)


def random_object(rng):
    """A few ellipsoids and boxes piled up on the turntable, as (kind, centre, size) in turntable space
    (y up is negative y, the turntable top is y = 0)."""
    parts = []
    for _ in range(int(rng.integers(2, 5))):
        r = rng.uniform(0.035, 0.085, 3)
        c = np.array([rng.uniform(-0.05, 0.05), -rng.uniform(0.03, 0.14), rng.uniform(-0.05, 0.05)])
        c[1] = min(c[1], -r[1] * 0.8)
        parts.append((str(rng.choice(["ellipsoid", "box"])), c, r))
    return parts


def render(angle_deg, parts, with_object=True, yaw_deg=0.0, rng=None, noise=True, scale=1.0,
           cam=None, center=None, turntable=True):
    """One depth frame (uint16 millimetres) and the object's pixel mask."""
    rng = rng or np.random.default_rng(0)
    d_cam, dw = rays(yaw_deg)
    o = np.zeros(3)
    if cam is not None:                       # hand-held: any camera pose (R, t), camera-to-world
        dw = d_cam @ np.asarray(cam[0]).T
        o = np.asarray(cam[1], float)
    base = TURNTABLE_C if center is None else np.asarray(center, float)    # where the object stands
    best = np.full(dw.shape[0], np.inf)
    # --- the room (static) ---
    t_floor, den_f = _plane(o, dw, np.array([0, 1.0, 0]), 1.15)
    t_table, den_t = _plane(o, dw, np.array([0, 1.0, 0]), 0.35)
    hit = o + dw * t_table[:, None]
    on_table = (np.abs(hit[:, 0]) < 0.85) & (hit[:, 2] > 0.35) & (hit[:, 2] < 1.7)
    t_table = np.where(on_table, t_table, np.inf)
    t_back, den_b = _plane(o, dw, np.array([0, 0, 1.0]), 2.8)
    t_left, den_l = _plane(o, dw, np.array([1.0, 0, 0]), -1.35)
    t_right, den_r = _plane(o, dw, np.array([1.0, 0, 0]), 1.45)
    layers = [(t_floor, den_f), (t_table, den_t), (t_back, den_b), (t_left, den_l), (t_right, den_r)]
    t_static = np.inf * np.ones_like(best)
    grazing = np.zeros(best.shape, dtype=bool)
    for t, den in layers:
        closer = t < t_static
        t_static = np.where(closer, t, t_static)
        # incidence angle between the ray and the surface: small = grazing
        nrm = np.linalg.norm(dw, axis=1)
        grazing = np.where(closer, np.abs(den) / nrm < np.sin(np.deg2rad(12)), grazing)
    for lo, hi in [((0.6, -0.3, 1.6), (1.2, 0.35, 2.0)),      # shelf
                   ((-1.0, 0.0, 1.2), (-0.6, 0.9, 1.5)),      # chair
                   ((-0.95, 0.12, 0.55), (-0.45, 0.35, 0.72)),    # laptop on the table, near the left of the view
                   ((0.45, 0.2, 0.5), (0.7, 0.35, 0.65))]:    # a box on the table, right of the object
        t_b = _box(o, dw, np.array(lo), np.array(hi))
        closer = t_b < t_static
        t_static = np.where(closer, t_b, t_static)
        grazing = np.where(closer, False, grazing)
    # the turntable: a flat cylinder, top at TURNTABLE_C[1]
    top = TURNTABLE_C[1]
    t_top, _ = _plane(o, dw, np.array([0, 1.0, 0]), top)
    hit = o + dw * t_top[:, None]
    in_disc = (hit[:, 0] - TURNTABLE_C[0]) ** 2 + (hit[:, 2] - TURNTABLE_C[2]) ** 2 < TURNTABLE_R ** 2
    t_disc = np.where(in_disc & bool(turntable), t_top, np.inf)
    closer = t_disc < t_static
    t_static = np.where(closer, t_disc, t_static)
    grazing = np.where(closer, False, grazing)
    t = t_static.copy()
    mask_obj = np.zeros(t.shape, dtype=bool)
    if with_object:
        Ry = _rot_y(np.deg2rad(angle_deg))
        o_l = (o - base) @ Ry.T
        d_l = dw @ Ry.T
        t_obj = np.full(t.shape, np.inf)
        for kind, c, r in parts:
            if kind == "ellipsoid":
                tt = _ellipsoid(o_l, d_l, c, r)
            else:
                tt = _box(o_l, d_l, c - r, c + r)
            t_obj = np.minimum(t_obj, tt)
        mask_obj = t_obj < t
        t = np.minimum(t, t_obj)
        grazing = np.where(mask_obj, False, grazing)
    valid = np.isfinite(t)
    z = np.where(valid, t, 0.0)
    if noise:
        uu, vv = np.meshgrid(np.arange(W), np.arange(H))
        rho = np.sqrt(((uu - CX) / 256.0) ** 2 + ((vv - CY) / 212.0) ** 2).ravel() / np.sqrt(2)
        sigma = (0.6 + 0.7 * z) * 1e-3 * (1 + 3 * np.clip(rho, 0, 1) ** 2.5) * scale
        z = z + rng.normal(0, 1, z.shape) * sigma
        valid &= ~(grazing & (rng.random(z.shape) < 0.7))
        valid &= rng.random(z.shape) > 0.003
    depth = np.where(valid, z, 0).reshape(H, W)
    obj = mask_obj.reshape(H, W)
    if noise:                                         # mixed pixels at depth edges
        dm = np.abs(np.diff(depth, axis=1)) > 0.04
        dm &= (depth[:, 1:] > 0) & (depth[:, :-1] > 0)
        pick = rng.random(dm.shape)
        a, b = depth[:, :-1].copy(), depth[:, 1:].copy()
        mix = rng.random(dm.shape)
        depth[:, 1:] = np.where(dm & (pick < 0.5), a * mix + b * (1 - mix), depth[:, 1:])
        depth[:, 1:] = np.where(dm & (pick > 0.85), 0, depth[:, 1:])
    mm = np.clip(np.round(depth * 1000), 0, 65535).astype(np.uint16)
    return mm, obj


def empty_scene(n=20, seed=0, yaw_deg=0.0, scale=1.0):
    rng = np.random.default_rng(seed)
    return [render(0, [], with_object=False, yaw_deg=yaw_deg, rng=rng, scale=scale)[0] for _ in range(n)]


def look_at(position, target):
    """Camera-to-world (R, t) for a camera at `position` looking at `target` (x right, y down, z forward)."""
    p, c = np.asarray(position, float), np.asarray(target, float)
    f = (c - p) / np.linalg.norm(c - p)
    x = np.cross([0, 1.0, 0], f)
    x /= np.linalg.norm(x)
    y = np.cross(f, x)
    return np.stack([x, y, f], axis=1), p
