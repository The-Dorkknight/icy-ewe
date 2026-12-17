# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Appearance (colour / grey / IR / projector-IR pictures) for the made-up ray-cast scenes of tools/kinect_scene_sim.py.
ALL DATA IS MADE UP. No camera, no real ink, no real room, no real auto-exposure.

Why a second renderer: tools/kinect_scene_sim.render returns only depth and a truth mask (no surface id, no hit position, no
cylinder). This file re-uses its primitives (_plane, _box, _ellipsoid, look_at, rays) and the room layout, adds a cylinder, and
returns what shading needs. `kv2_depth_noise` is a COPY of the noise block of kinect_scene_sim.render (checked in the self-test)."""
import os
import sys
import time

os.environ.setdefault("SR305_SKIP_BOOTSTRAP", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import cv2                           # noqa: E402
import numpy as np                   # noqa: E402
import open3d as o3d                 # noqa: E402
import pipeline_lib as L             # noqa: E402  (also gives kinect_scene_sim as L.S, lock_bench as L.LB, target_lock as L.TL)
import kinect_scene_sim as S         # noqa: E402
import scantastic as app             # noqa: E402
from appearance_params import PARAMS, PALETTE, luma   # noqa: E402

P = PARAMS
SCALE = 0.001
BASE = L.LB.CENTRE.copy()            # (0, 0.35, 1.0): where hand-held objects stand (table top y = 0.35)
BOXES = L.BOXES
W0, H0 = 512, 424
ID_FLOOR, ID_TABLE, ID_BACK, ID_LEFT, ID_RIGHT, ID_BOX0, ID_OBJ0 = 0, 1, 2, 3, 4, 5, 10
reg = o3d.pipelines.registration


# ============================================================================ geometry
def _cyl_t(o, d, c, r):
    """Vertical cylinder (axis = y), r = (R, half_height, R). Nearest hit t > 0 (d not normalised: t is the depth)."""
    R, hh = r[0], r[1]
    ox, oy, oz = o[..., 0] - c[0], o[..., 1] - c[1], o[..., 2] - c[2]
    dx, dy, dz = d[..., 0], d[..., 1], d[..., 2]
    a = dx * dx + dz * dz
    b = 2 * (ox * dx + oz * dz)
    cc = ox * ox + oz * oz - R * R
    disc = b * b - 4 * a * cc
    best = np.full(np.broadcast(ox, dx).shape, np.inf)
    with np.errstate(invalid="ignore", divide="ignore"):
        sq = np.sqrt(np.where(disc > 0, disc, np.nan))
        for t in ((-b - sq) / (2 * a), (-b + sq) / (2 * a)):
            y = oy + t * dy
            good = (t > 1e-6) & (np.abs(y) <= hh)
            best = np.where(good & (t < best), t, best)
        for sgn in (-1.0, 1.0):
            t = (sgn * hh - oy) / dy
            x, z = ox + t * dx, oz + t * dz
            good = (t > 1e-6) & (x * x + z * z <= R * R)
            best = np.where(good & (t < best), t, best)
    return best


def part_t(o, d, part):
    kind, c, r = part
    if kind == "ellipsoid":
        return S._ellipsoid(o, d, np.asarray(c), np.asarray(r))
    if kind == "box":
        return S._box(o, d, np.asarray(c) - np.asarray(r), np.asarray(c) + np.asarray(r))
    if kind == "cyl":
        return _cyl_t(o, d, np.asarray(c), np.asarray(r))
    raise ValueError(kind)


def part_normal(p, part):
    """Outward normal of `part` at local points p (N,3)."""
    kind, c, r = part
    c, r = np.asarray(c, float), np.asarray(r, float)
    q = p - c
    if kind == "ellipsoid":
        n = q / (r * r)
    elif kind == "box":
        u = q / r
        ax = np.argmax(np.abs(u), axis=1)
        n = np.zeros_like(q)
        n[np.arange(len(q)), ax] = np.sign(u[np.arange(len(q)), ax])
        return n
    else:
        rad = np.sqrt(q[:, 0] ** 2 + q[:, 2] ** 2)
        e_side = np.abs(rad - r[0])
        e_cap = np.abs(np.abs(q[:, 1]) - r[1])
        n = np.zeros_like(q)
        side = e_side < e_cap
        n[side, 0] = q[side, 0] / np.maximum(rad[side], 1e-9)
        n[side, 2] = q[side, 2] / np.maximum(rad[side], 1e-9)
        n[~side, 1] = np.sign(q[~side, 1])
        return n
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def active_boxes(orbit_probe_positions):
    """Same rule as pipeline_lib.build_scene: a furniture box the camera path passes through is removed."""
    out = []
    for j, (lo, hi) in enumerate(BOXES):
        if any(all(lo[i] - 0.03 < p[i] < hi[i] + 0.03 for i in range(3)) for p in orbit_probe_positions):
            continue
        out.append(j)
    return out


def geom_pass(cam, parts, boxes_on, K=None, base=BASE):
    """Clean ray cast of the room + object from camera `cam=(R,t)` (camera-to-world). Returns dict(z (H,W) float32 depth in m, 0 where none,
    id (H,W) int8 (-1 none), graze (H,W) bool, P (H,W,3) float32 world hit points). Same layers/order as kinect_scene_sim.render."""
    d_cam = _DCAM
    R, o = np.asarray(cam[0]), np.asarray(cam[1], float)
    dw = d_cam @ R.T
    nrm = np.linalg.norm(dw, axis=1)
    layers = [(ID_FLOOR, S._plane(o, dw, np.array([0, 1.0, 0]), 1.15))]
    t_table, den_t = S._plane(o, dw, np.array([0, 1.0, 0]), 0.35)
    hit = o + dw * t_table[:, None]
    on_table = (np.abs(hit[:, 0]) < 0.85) & (hit[:, 2] > 0.35) & (hit[:, 2] < 1.7)
    layers.append((ID_TABLE, (np.where(on_table, t_table, np.inf), den_t)))
    layers += [(ID_BACK, S._plane(o, dw, np.array([0, 0, 1.0]), 2.8)), (ID_LEFT, S._plane(o, dw, np.array([1.0, 0, 0]), -1.35)),
               (ID_RIGHT, S._plane(o, dw, np.array([1.0, 0, 0]), 1.45))]
    t_s = np.full(len(dw), np.inf)
    ids = np.full(len(dw), -1, np.int8)
    graze = np.zeros(len(dw), bool)
    for i_, (t, den) in layers:
        closer = t < t_s
        t_s = np.where(closer, t, t_s)
        ids = np.where(closer, i_, ids).astype(np.int8)
        graze = np.where(closer, np.abs(den) / nrm < np.sin(np.deg2rad(12)), graze)
    for j in boxes_on:
        lo, hi = BOXES[j]
        t_b = S._box(o, dw, np.array(lo), np.array(hi))
        closer = t_b < t_s
        t_s = np.where(closer, t_b, t_s)
        ids = np.where(closer, ID_BOX0 + j, ids).astype(np.int8)
        graze = np.where(closer, False, graze)
    o_l = o - base
    for i_, part in enumerate(parts):
        tt = part_t(o_l, dw, part)
        closer = tt < t_s
        t_s = np.where(closer, tt, t_s)
        ids = np.where(closer, ID_OBJ0 + i_, ids).astype(np.int8)
        graze = np.where(closer, False, graze)
    ok = np.isfinite(t_s)
    z = np.where(ok, t_s, 0.0)
    Pw = o + dw * z[:, None]
    Hh, Ww = _DCAM_SHAPE
    return dict(z=z.reshape(Hh, Ww).astype(np.float32), id=np.where(ok, ids, -1).reshape(Hh, Ww).astype(np.int8),
                graze=graze.reshape(Hh, Ww), P=Pw.reshape(Hh, Ww, 3).astype(np.float32), cam=(R.copy(), o.copy()))


def _init_rays():
    global _DCAM, _DCAM_SHAPE
    _DCAM, _ = S.rays(0.0)
    _DCAM_SHAPE = (S.H, S.W)


S.W, S.H, S.FX, S.FY, S.CX, S.CY = 512, 424, 366.0, 366.0, 255.5, 211.5
_init_rays()
K = S.intrinsics()
H, W = S.H, S.W


def kv2_depth_noise(z, graze, rng):
    """COPY of the noise block of kinect_scene_sim.render (Kinect v2 model): z in m (H,W), 0 = no hit. Returns uint16 mm."""
    zf = z.ravel().astype(np.float64)
    valid = zf > 0
    uu, vv = np.meshgrid(np.arange(W), np.arange(H))
    rho = np.sqrt(((uu - S.CX) / 256.0) ** 2 + ((vv - S.CY) / 212.0) ** 2).ravel() / np.sqrt(2)
    sigma = (0.6 + 0.7 * zf) * 1e-3 * (1 + 3 * np.clip(rho, 0, 1) ** 2.5)
    z2 = zf + rng.normal(0, 1, zf.shape) * sigma
    valid &= ~(graze.ravel() & (rng.random(zf.shape) < 0.7))
    valid &= rng.random(zf.shape) > 0.003
    depth = np.where(valid, z2, 0).reshape(H, W)
    dm = np.abs(np.diff(depth, axis=1)) > 0.04
    dm &= (depth[:, 1:] > 0) & (depth[:, :-1] > 0)
    pick = rng.random(dm.shape)
    a, b = depth[:, :-1].copy(), depth[:, 1:].copy()
    mix = rng.random(dm.shape)
    depth[:, 1:] = np.where(dm & (pick < 0.5), a * mix + b * (1 - mix), depth[:, 1:])
    depth[:, 1:] = np.where(dm & (pick > 0.85), 0, depth[:, 1:])
    return np.clip(np.round(depth * 1000), 0, 65535).astype(np.uint16)


def clip_range(d_mm):
    return np.where((d_mm < P["min_range_mm"]) | (d_mm > P["range_max_m"] * 1000), 0, d_mm).astype(np.uint16)


# ============================================================================ scene (geometry + depth), compatible with pipeline_lib helpers
def sym_parts(kind):
    if kind == "cylinder":        # mug / can: radius 4 cm, height 11 cm
        return [("cyl", np.array([0, -0.055, 0.0]), np.array([0.04, 0.055, 0.04]))]
    if kind == "sphere":
        return [("ellipsoid", np.array([0, -0.07, 0.0]), np.array([0.07, 0.07, 0.07]))]
    if kind == "slab":            # flat box face: 20 x 14 x 2.4 cm standing slab (a book / cereal box)
        return [("box", np.array([0, -0.07, 0.0]), np.array([0.10, 0.07, 0.012]))]
    if kind == "card":            # low object: 9 x 0.3 x 6 cm card
        return [("box", np.array([0, -0.0015, 0.0]), np.array([0.045, 0.0015, 0.03]))]
    if kind == "coin":
        return [("cyl", np.array([0, -0.002, 0.0]), np.array([0.02, 0.002, 0.02]))]
    raise ValueError(kind)


def build_scene(name, parts, radius, height, seed, n_frames=None, want_cube=True):
    """Hand-held orbit round a fixed object on the table: n frames + 5 cube views + 6 hold frames, noisy Kinect v2 depth, clean geometry buffers.
    Returns an L.Scene-compatible object (sc.depth, sc.truth, sc.T_true, sc.cube, sc.hold, sc.gt_pts, sc.parts) plus sc.geo / sc.cams."""
    n = n_frames or P["n_frames"]
    rng = np.random.default_rng(seed + 555)
    sc = L.Scene()
    sc.name, sc.seed, sc.parts, sc.radius, sc.height, sc.mode = name, seed, parts, radius, height, "hand"
    probe = [BASE + np.array([radius * np.sin(np.deg2rad(a)), -height, -radius * np.cos(np.deg2rad(a))]) for a in range(0, 360, 5)]
    probe.append(BASE + np.array([0.0, -0.85, -0.12]))
    sc.boxes_on = active_boxes(probe)

    def cam(az, top=False):
        if top:
            pos = BASE + np.array([0.0, -0.85, -0.12])
        else:
            a_ = np.deg2rad(az)
            pos = BASE + np.array([radius * np.sin(a_), -height, -radius * np.cos(a_)])
        return S.look_at(pos, BASE + np.array([0, -0.07, 0]))

    def shot(az, top=False):
        R, t = cam(az, top)
        g = geom_pass((R, t), parts, sc.boxes_on)
        d = clip_range(kv2_depth_noise(g["z"], g["graze"], rng))
        truth = (g["id"] >= ID_OBJ0)
        return g, d, truth, L.LB.pose_matrix(R, t)

    Tw, sc.raw, sc.truth, sc.geo, sc.cams, sc.clean = [], [], [], [], [], []
    for k in range(n):
        g, d, tr, T = shot(360.0 * k / n)
        sc.raw.append(d); sc.truth.append(tr); sc.geo.append(g); Tw.append(T); sc.cams.append(T)
        sc.clean.append(np.where(g["z"] * 1000 < P["min_range_mm"], 0, np.round(g["z"] * 1000)).astype(np.uint16))
    T0inv = np.linalg.inv(Tw[0])
    sc.T_true = [T0inv @ T for T in Tw]
    sc.depth = [app.remove_depth_edges(d, SCALE, width_px=2) for d in sc.raw]
    sc.hold = [sc.depth[0]]
    g0 = sc.geo[0]
    for _ in range(5):
        sc.hold.append(app.remove_depth_edges(clip_range(kv2_depth_noise(g0["z"], g0["graze"], rng)), SCALE, width_px=2))
    sc.cube, sc.cube_geo = {}, {}
    if want_cube:
        for nm, (az, top) in dict(front=(0, False), left=(90, False), back=(180, False), right=(270, False), top=(0, True)).items():
            g, d, tr, T = shot(az, top)
            sc.cube[nm] = dict(raw=d, depth=app.remove_depth_edges(d, SCALE, width_px=2), truth=tr, T_true=T0inv @ T, T_world=T)
            sc.cube_geo[nm] = g
    pts, cols_idx = [], []
    for k in range(n):
        m = sc.truth[k] & (sc.clean[k] > 0)
        pts.append(L.to_world(L.backproject(sc.clean[k], m), sc.T_true[k]))
    sc.gt_pts = np.asarray(L.pcd_of(np.concatenate(pts), 0.003).points)
    sc.T0inv = T0inv
    return sc


def pile_scene(k):
    """Yesterday's random piles (same seeds/radius/height draws as pipeline_lib.build_scene)."""
    seed = P["seed"] + k
    rng = np.random.default_rng(seed)
    parts = S.random_object(rng)
    radius = float(rng.uniform(*P["orbit_radius_m"]))
    height = float(rng.uniform(*P["orbit_height_m"]))
    return build_scene(f"pile{k}", parts, radius, height, seed)


def sym_scene(kind):
    return build_scene(kind, sym_parts(kind), P["sym_orbit_radius_m"], P["sym_orbit_height_m"], dict(cylinder=2001, sphere=2002, slab=2003, card=2004, coin=2005)[kind])


# ============================================================================ textures
def _waves(rng, n, kmin, kmax):
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    return d * rng.uniform(kmin, kmax, (n, 1)), rng.uniform(0, 2 * np.pi, n)


def _wn(p, kw):
    k, ph = kw
    return np.sin(p @ k.T + ph).sum(1) / np.sqrt(len(ph) / 2)          # ~ unit variance


class Surf:
    """A surface albedo field in the coordinates it is given (object-local for the object, world for the room), so the texture sticks to the surface."""

    def __init__(self, rng, kind, c1, c2=None, contrast=1.0, ir_visible=True, ir_off=0.0, ir_gain=0.8, axis=None):
        self.kind, self.c1 = kind, np.asarray(c1, float)
        self.c2 = np.asarray(c2 if c2 is not None else c1, float)
        self.contrast, self.rng_kw = contrast, None
        self.axis = rng.normal(size=3) if axis is None else np.asarray(axis, float)
        self.axis /= np.linalg.norm(self.axis)
        self.axis2 = np.cross(self.axis, rng.normal(size=3))
        self.axis2 /= np.linalg.norm(self.axis2)
        self.ph = rng.uniform(0, 1000, 3)
        if kind == "text":
            self.rng_kw = _waves(rng, 7, 2 * np.pi / (P["text_blob_m"] * 2.2), 2 * np.pi / (P["text_blob_m"] * 0.9))
        elif kind == "low":
            self.rng_kw = _waves(rng, 6, 2 * np.pi / 0.35, 2 * np.pi / 0.08)
            self.grad = rng.normal(size=3)
            self.grad /= np.linalg.norm(self.grad)
        elif kind == "wood":
            self.rng_kw = _waves(rng, 5, 2 * np.pi / 0.25, 2 * np.pi / 0.05)
        self.ir_visible = ir_visible
        self.ir_gain = ir_gain if ir_visible else 0.0
        self.ir1 = float(np.clip(0.12 + 0.75 * luma(self.c1) + ir_off, 0.04, 0.95))
        self.ir2 = float(np.clip(0.12 + 0.75 * luma(self.c2) + ir_off + rng.normal(0, 0.05), 0.04, 0.95))

    def field(self, p):
        k = self.kind
        if k == "plain":
            return np.zeros(len(p))
        if k == "stripes":
            return (np.floor((p @ self.axis + self.ph[0]) / P["stripes_period_m"]) % 2).astype(float)
        if k == "checker":
            s = P["checker_m"]
            q = np.floor((p + self.ph) / s).sum(1)
            return (q % 2).astype(float)
        if k == "text":
            return 0.5 + 0.5 * np.tanh(2.5 * (_wn(p, self.rng_kw) - 0.55))
        if k == "low":                                                   # smooth gradient + faint noise; inherently weak
            return np.clip(0.5 + 0.35 * np.tanh(3.0 * (p @ self.grad)) + 0.12 * _wn(p, self.rng_kw), 0, 1) * 0.5
        if k == "wood":
            g = (p @ self.axis) / P["wood_period_m"] + 2.2 * _wn(p, self.rng_kw) * 0.5
            return 0.5 + 0.5 * np.sin(2 * np.pi * g)
        raise ValueError(k)

    def albedo(self, p):
        s = self.field(p)[:, None] * self.contrast
        return np.clip(self.c1 + (self.c2 - self.c1) * s, 0, 1)

    def ir(self, p):
        s = self.field(p) * self.contrast * self.ir_gain
        return self.ir1 + (self.ir2 - self.ir1) * s


class Posters:
    """A wall base surface plus rectangular posters (each a Surf), on world coordinates (u, v on the wall)."""

    def __init__(self, rng, base, rects, posters, axes):
        self.base, self.rects, self.posters, self.axes = base, rects, posters, axes

    def _which(self, p):
        a, b = self.axes
        out = np.full(len(p), -1)
        for i, (u0, u1, v0, v1) in enumerate(self.rects):
            m = (p[:, a] > u0) & (p[:, a] < u1) & (p[:, b] > v0) & (p[:, b] < v1)
            out = np.where(m & (out < 0), i, out)
        return out

    def albedo(self, p):
        a = self.base.albedo(p)
        w = self._which(p)
        for i, ps in enumerate(self.posters):
            m = w == i
            if m.any():
                a[m] = ps.albedo(p[m])
        return a

    def ir(self, p):
        a = self.base.ir(p)
        w = self._which(p)
        for i, ps in enumerate(self.posters):
            m = w == i
            if m.any():
                a[m] = ps.ir(p[m])
        return a


def make_appearance(sc, V, seed):
    """Per-surface Surf objects for scene `sc` and variant V (dict, see DEFAULT_V). Same seed => same textures (so one object keeps one look)."""
    rng = np.random.default_rng(seed)
    inv = P["ir_invisible_share"] if V.get("ir_invisible_share") is None else V["ir_invisible_share"]
    ctr = V.get("contrast") or P["contrast"]
    srf = {}

    def ir_vis():
        return rng.random() >= inv

    def off():
        return rng.normal(0, P["ir_material_offset_sd"])

    tb = np.asarray(PALETTE["table_busy"] if V["room"] == "busy" else PALETTE["table"])
    if V["room"] == "busy":
        srf[ID_TABLE] = Surf(rng, "wood", tb, tb * np.array([0.62, 0.55, 0.45]), 1.0, ir_visible=True, ir_off=off(), ir_gain=0.8)
        srf[ID_FLOOR] = Surf(rng, "low", PALETTE["floor"], np.array(PALETTE["floor"]) * 0.6, 1.0, ir_off=off())
        for wid, axes, ext in ((ID_BACK, (0, 1), (-1.3, 1.4, -0.5, 1.1)), (ID_LEFT, (2, 1), (0.3, 2.7, -0.5, 1.1)), (ID_RIGHT, (2, 1), (0.3, 2.7, -0.5, 1.1))):
            base = Surf(rng, "plain", PALETTE["wall"], ir_off=off())
            rects, posters = [], []
            for _ in range(5):
                cu, cv = rng.uniform(ext[0] + 0.3, ext[1] - 0.3), rng.uniform(ext[2] + 0.1, 0.5)
                w_, h_ = rng.uniform(0.25, 0.5), rng.uniform(0.3, 0.55)
                rects.append((cu - w_ / 2, cu + w_ / 2, cv - h_ / 2, cv + h_ / 2))
                c1 = rng.uniform(0.15, 0.95, 3)
                c2 = np.clip(1 - c1 + rng.normal(0, 0.1, 3), 0.05, 0.95)
                posters.append(Surf(rng, str(rng.choice(["checker", "text", "stripes"])), c1, c2, 1.0, ir_visible=ir_vis(), ir_off=off(), ir_gain=rng.uniform(*P["ir_pattern_gain"])))
            srf[wid] = Posters(rng, base, rects, posters, axes)
        for j in range(4):
            c = np.asarray(PALETTE["boxes"][j])
            srf[ID_BOX0 + j] = Surf(rng, "low", c, c * 0.6, 1.0, ir_off=off())
    else:
        srf[ID_TABLE] = Surf(rng, "plain", tb, ir_off=off())
        srf[ID_FLOOR] = Surf(rng, "plain", PALETTE["floor"], ir_off=off())
        for wid in (ID_BACK, ID_LEFT, ID_RIGHT):
            srf[wid] = Surf(rng, "plain", PALETTE["wall"], ir_off=off())
        for j in range(4):
            srf[ID_BOX0 + j] = Surf(rng, "plain", PALETTE["boxes"][j], ir_off=off())
    # the object: base colours per part; patterned objects get a pattern kind (same kind for all parts, own colours)
    kind = V["albedo"]                       # plain | low | patterned | stripes | checker | text | wood
    if kind == "patterned":
        kind = str(np.random.default_rng(seed + 7).choice(["stripes", "checker", "text", "wood"]))
    sc.pattern_kind = kind
    for i, _ in enumerate(sc.parts):
        c1 = np.asarray(PALETTE["obj_a"][i % 4] if V.get("obj_c1") is None else V["obj_c1"], float)
        c2 = np.asarray(PALETTE["obj_b"][i % 4] if V.get("obj_c2") is None else V["obj_c2"], float)
        visible = ir_vis() if kind not in ("plain",) else True
        srf[ID_OBJ0 + i] = Surf(rng, kind, c1, c2, ctr, ir_visible=visible, ir_off=V.get("obj_ir_off", off()), ir_gain=rng.uniform(*P["ir_pattern_gain"]))
    return srf


DEFAULT_V = dict(albedo="patterned", room="plain", contrast=None, exposure=None, wb_step=None, shadow=None, ir_invisible_share=None,
                 light="normal", obj_c1=None, obj_c2=None, rgb_noise=None, spec=0.0)


def V_(**kw):
    v = dict(DEFAULT_V)
    v.update(kw)
    return v


# ============================================================================ rendering the pictures
def _normals(Pw, ids, parts, boxes_on):
    n = np.zeros_like(Pw, dtype=np.float64)
    n[ids == ID_FLOOR] = (0, -1, 0)
    n[ids == ID_TABLE] = (0, -1, 0)
    n[ids == ID_BACK] = (0, 0, -1)
    n[ids == ID_LEFT] = (1, 0, 0)
    n[ids == ID_RIGHT] = (-1, 0, 0)
    for j in boxes_on:
        m = ids == ID_BOX0 + j
        if m.any():
            lo, hi = np.array(BOXES[j][0]), np.array(BOXES[j][1])
            n[m] = part_normal(Pw[m], ("box", (lo + hi) / 2, (hi - lo) / 2))
    for i, part in enumerate(parts):
        m = ids == ID_OBJ0 + i
        if m.any():
            n[m] = part_normal(Pw[m] - BASE, part)
    return n


def _dots_field(seed=3):
    rng = np.random.default_rng(seed)
    f = (rng.random((H + 64, W + 64)) < P["proj_dot_density"]).astype(np.float32)
    f = cv2.GaussianBlur(f, (0, 0), P["proj_dot_sigma_px"])
    return f / f.max()


_DOTS = None


def shade_frame(sc, g, srf, V, rng, wb, roi_mask=None, modes=("rgb", "ir", "pir", "poff"), cam=None):
    """All pictures of one frame. g: geometry buffers; roi_mask: bool (H,W) pixels to compute (others stay 0).
    wb: (r_gain, b_gain) state for this frame. Returns dict of float32 pictures (rgb 0-1 (H,W,3) with exposure/WB/noise, ir, pir, poff, ir_c) and 'gain'."""
    global _DOTS
    Hh, Ww = g["id"].shape
    sel = (g["id"] >= 0) if roi_mask is None else ((g["id"] >= 0) & roi_mask)
    idx = np.flatnonzero(sel.ravel())
    ids = g["id"].ravel()[idx].astype(int)
    Pw = g["P"].reshape(-1, 3)[idx].astype(np.float64)
    nrm = _normals(Pw, ids, sc.parts, sc.boxes_on)
    R, o = g["cam"]
    ray = Pw - o
    dist = np.linalg.norm(ray, axis=1)
    zc = g["z"].ravel()[idx].astype(np.float64)
    cosv = np.clip(-(ray * nrm).sum(1) / np.maximum(dist, 1e-9), 0, 1)
    alb = np.zeros((len(idx), 3))
    ira = np.zeros(len(idx))
    for i_ in np.unique(ids):
        m = ids == i_
        s = srf[i_]
        pp = Pw[m] - BASE if i_ >= ID_OBJ0 else Pw[m]
        alb[m] = s.albedo(pp)
        ira[m] = s.ir(pp)
    # ---- visible: Lambert from the room light + ambient + cast shadow from the object
    lp = np.array(P["light_pos_strong"] if V["light"] == "strong" else P["light_pos_rel_base"]) + BASE
    amb = P["ambient_strong"] if V["light"] == "strong" else P["ambient"]
    dif = P["diffuse_strong"] if V["light"] == "strong" else P["diffuse"]
    sh_str = P["shadow_strength"] if V["shadow"] is None else V["shadow"]
    lv = lp - Pw
    ld = np.linalg.norm(lv, axis=1, keepdims=True)
    lam = np.clip((nrm * lv / ld).sum(1), 0, 1)
    shad = np.zeros(len(idx), bool)
    elig = np.flatnonzero(((ids == ID_TABLE) | (ids >= ID_OBJ0)) & (np.linalg.norm(Pw - BASE, axis=1) < 0.6) & (lam > 0))
    if len(elig):
        o_l = Pw[elig] + nrm[elig] * 0.0015 - BASE
        d_l = lv[elig]
        occ = np.zeros(len(elig), bool)
        for part in sc.parts:
            t = part_t(o_l, d_l, part)
            occ |= (t > 1e-4) & (t < 1.0)
        shad[elig] = occ
    sh = np.where(shad, 1 - sh_str, 1.0)
    lc = np.array(P["light_colour"])
    irr = (amb + dif * lam * sh)[:, None] * lc
    rgb_clean = alb * irr
    spec = np.zeros(len(idx))
    if V.get("spec"):                                       # Blinn-Phong highlight on the object only (ks = V['spec'], exponent 40)
        vv = -ray / np.maximum(dist, 1e-9)[:, None]
        hv = lv / ld + vv
        hv /= np.maximum(np.linalg.norm(hv, axis=1, keepdims=True), 1e-9)
        spec = np.where(ids >= ID_OBJ0, V["spec"] * np.clip((nrm * hv).sum(1), 0, 1) ** 40 * (1 - 0.0 * shad) * np.where(shad, 1 - sh_str, 1.0), 0.0)
    rgb_diffuse = rgb_clean
    rgb_clean = rgb_clean + spec[:, None] * lc
    # ---- IR amplitude (light at the camera: albedo_ir * cos / z^2; no shadows, no room light, no exposure)
    A = ira * cosv / np.maximum(zc, 0.05) ** 2
    out = {}
    nz_ir = P["ir_noise"]

    def put(arr, ch=None):
        full = np.zeros((Hh * Ww,) + (() if ch is None else (ch,)), np.float32)
        full[idx] = arr
        return full.reshape((Hh, Ww) + (() if ch is None else (ch,)))
    if "rgb" in modes:
        ex = P["exposure_range"] if V["exposure"] is None else V["exposure"]
        gain = rng.uniform(1 - ex, 1 + ex) if ex > 0 else 1.0
        wbg = np.array([1 + wb[0], 1.0, 1 + wb[1]])
        nzs = P["rgb_noise"] if V["rgb_noise"] is None else V["rgb_noise"]
        lin = rgb_clean * gain * wbg
        lin = lin + rng.normal(0, 1, lin.shape) * nzs * (np.sqrt(np.clip(lin, 0, 1)) + 0.3)
        q = np.round(np.clip(lin, 0, 1) * 255) / 255
        out["rgb"] = put(q.astype(np.float32), 3)
        out["gain"] = gain
        out["truth_shadow"] = put(shad.astype(np.float32)) > 0
        out["truth_spec"] = put((spec > 0.12).astype(np.float32)) > 0
        out["clean_rgb"] = put(rgb_diffuse.astype(np.float32), 3)       # truth picture (no noise/exposure/WB), used by the texture-error metric
    if "ir" in modes:
        ir = np.sqrt(np.clip(A / P["ir_ref"], 0, 1)) + rng.normal(0, nz_ir, len(idx))
        out["ir"] = put(np.clip(ir, 0, 1).astype(np.float32))
        irc = np.sqrt(np.clip(ira * cosv / P["ir_ref"] * 1.0, 0, 1)) + rng.normal(0, nz_ir, len(idx))   # range-corrected (A * z^2): amplitude = albedo*cos
        out["ir_c"] = put(np.clip(irc, 0, 1).astype(np.float32))
    if "pir" in modes or "poff" in modes:
        if "pir" in modes:
            if _DOTS is None:
                _DOTS = _dots_field()
            Pc = (Pw - o) @ R                                   # world -> camera
            ue = K[0, 0] * (Pc[:, 0] - P["proj_baseline_m"]) / np.maximum(Pc[:, 2], 0.05) + K[0, 2] + 32      # +32: dot-field margin
            ve = K[1, 1] * Pc[:, 1] / np.maximum(Pc[:, 2], 0.05) + K[1, 2] + 32
            dots = _bilinear(_DOTS, ue, ve)
            Ap = A * (P["proj_bg"] + (1 - P["proj_bg"]) * dots)
            pir = np.sqrt(np.clip(Ap / P["ir_ref"], 0, 1)) + rng.normal(0, nz_ir, len(idx))
            out["pir"] = put(np.clip(pir, 0, 1).astype(np.float32))
        if "poff" in modes:                                     # emitter off: only ambient IR (weak, shadows, no 1/z^2, noisier)
            Ao = ira * (0.10 + 0.30 * lam * sh) * P["ir_ambient"] * 2.0
            po = np.clip(Ao, 0, 1) + rng.normal(0, P["ir_off_noise"], len(idx))
            out["poff"] = put(np.clip(po, 0, 1).astype(np.float32))
    out["alb"] = None
    return out


def _bilinear(img, x, y):
    x = np.clip(x, 0, img.shape[1] - 1.001)
    y = np.clip(y, 0, img.shape[0] - 1.001)
    x0, y0 = x.astype(int), y.astype(int)
    fx, fy = x - x0, y - y0
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x0 + 1] * fx * (1 - fy) + img[y0 + 1, x0] * (1 - fx) * fy + img[y0 + 1, x0 + 1] * fx * fy)


def luma_img(rgb):
    return (rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114).astype(np.float32)


def roi_mask_for(g, radius=0.40):
    """Pixels whose hit point is within `radius` of the object base (cheap: only these get shaded when only the object neighbourhood is needed)."""
    d = np.linalg.norm(g["P"] - BASE.astype(np.float32), axis=2)
    return (d < radius) & (g["id"] >= 0)


def render_set(sc, srf, V, seed, frames=True, cube=True, roi=None, modes=("rgb", "ir", "pir", "poff")):
    """Pictures for all scan frames and cube views. Returns dict(frames=[...], cube={name: ...}, gains=[...]). roi: radius (m) or None for full frames."""
    rng = np.random.default_rng(seed)
    ex_wb = P["wb_step"] if V["wb_step"] is None else V["wb_step"]
    ex_on = (P["exposure_range"] if V["exposure"] is None else V["exposure"]) > 0
    wb = np.zeros(2)
    out = dict(frames=[], cube={})
    if frames:
        for k, g in enumerate(sc.geo):
            wb = np.clip(wb + rng.normal(0, ex_wb, 2), -P["wb_clip"], P["wb_clip"]) if ex_on else np.zeros(2)
            rm = None if roi is None else roi_mask_for(g, roi)
            out["frames"].append(shade_frame(sc, g, srf, V, rng, wb, rm, modes))
    if cube:
        for nm, g in sc.cube_geo.items():
            wb = np.clip(wb + rng.normal(0, ex_wb, 2), -P["wb_clip"], P["wb_clip"]) if ex_on else np.zeros(2)
            rm = None if roi is None else roi_mask_for(g, roi + 0.1)
            out["cube"][nm] = shade_frame(sc, g, srf, V, rng, wb, rm, modes)
    return out


# ============================================================================ coloured point clouds + registration with colour (monkey-patch of pipeline_lib's two hooks)
_orig_pcd_of, _orig_icp = L.pcd_of, L._icp


def _pcd_col(Pn, voxel=None, normals=False, max_points=None):
    Pn = np.asarray(Pn)
    if Pn.ndim == 2 and Pn.shape[1] == 6:
        c = o3d.geometry.PointCloud()
        c.points = o3d.utility.Vector3dVector(Pn[:, :3].astype(np.float64))
        c.colors = o3d.utility.Vector3dVector(np.clip(Pn[:, 3:].astype(np.float64), 0, 1))
        if voxel:
            c = c.voxel_down_sample(voxel)
            if max_points and len(c.points) > max_points:
                c = c.select_by_index(np.random.default_rng(0).choice(len(c.points), max_points, replace=False))
        if normals and len(c.points) >= 5:
            c.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=2.5 * (voxel or 0.006), max_nn=30))
            c.orient_normals_towards_camera_location(np.zeros(3))
        return c
    return _orig_pcd_of(Pn, voxel, normals, max_points)


class ColourICP:
    """Context manager: pipeline_lib.register runs its unchanged chain / loop-closure / pose-graph / polish code, but ICP steps on clouds that carry colours use
    Open3D's coloured ICP (the app's `_colored_icp` call) and clouds are built with colours. match=True: before each ICP, scale the source colours so the median
    of the overlapping pairs equals the target's (Pasta Inspector pair_diff idea; per channel). Counts failures."""

    def __init__(self, match=False, lam=None, robust=True):
        self.robust = robust
        self.match, self.lam = match, P["colour_lambda"] if lam is None else lam
        self.fail = 0
        self.calls = 0

    def __enter__(self):
        L.pcd_of = _pcd_col
        L._icp = self._icp
        return self

    def __exit__(self, *a):
        L.pcd_of, L._icp = _orig_pcd_of, _orig_icp

    def _icp(self, src, tgt, init, dists, iters):
        if not (src.has_colors() and tgt.has_colors()):
            return _orig_icp(src, tgt, init, dists, iters)
        if self.match:
            src = o3d.geometry.PointCloud(src)
            try:
                cs = reg.evaluate_registration(src, tgt, dists[0], init).correspondence_set
                cs = np.asarray(cs)
                if len(cs) > 50:
                    a = np.asarray(src.colors)[cs[:, 0]]
                    b = np.asarray(tgt.colors)[cs[:, 1]]
                    ok = (a.mean(1) > 0.03) & (b.mean(1) > 0.03)
                    if ok.sum() > 50:
                        ratio = np.median(b[ok], 0) / np.maximum(np.median(a[ok], 0), 1e-3)
                        ratio = np.clip(ratio, 0.5, 2.0)
                        if getattr(self, "grey_mode", False):
                            ratio = np.full(3, float(np.median(b[ok].mean(1)) / max(np.median(a[ok].mean(1)), 1e-3)))
                        src.colors = o3d.utility.Vector3dVector(np.clip(np.asarray(src.colors) * ratio, 0, 1))
            except RuntimeError:
                pass
        T, r = init, None
        for d, it in zip(dists, iters):
            self.calls += 1
            try:
                r = reg.registration_colored_icp(src, tgt, d, T, (reg.TransformationEstimationForColoredICP(self.lam, reg.TukeyLoss(k=L.ROBUST_K)) if (self.robust and L.ROBUST_K) else reg.TransformationEstimationForColoredICP(self.lam)),
                                                 reg.ICPConvergenceCriteria(relative_fitness=1e-6, relative_rmse=1e-6, max_iteration=it))
                T = r.transformation
            except RuntimeError:
                self.fail += 1
                break
        if r is None:                                           # no correspondences at all: return a null result like a failed ICP
            r = reg.evaluate_registration(src, tgt, dists[-1], init)
        return r


def cloud6(depth, mask, img):
    """Camera-frame points of the pixels in `mask` (and depth > 0) with their picture values appended: (N,6) [x y z r g b]. img (H,W) grey or (H,W,3)."""
    ok = (depth > 0) & mask
    z = depth[ok].astype(np.float32) * SCALE
    xyz = np.stack([L.XR[ok] * z, L.YR[ok] * z, z], 1)
    c = img[ok]
    if c.ndim == 1:
        c = np.repeat(c[:, None], 3, 1)
    return np.concatenate([xyz, c.astype(np.float32)], 1)


# ============================================================================ outlines from pictures (Q2)
def _grad_mag(img, sigma):
    """Gradient magnitude (Di Zenzo-style sum over channels) of an (H,W) or (H,W,C) picture."""
    if img.ndim == 2:
        img = img[..., None]
    gm = np.zeros(img.shape[:2], np.float32)
    gx_all, gy_all = [], []
    for c in range(img.shape[2]):
        b = cv2.GaussianBlur(img[..., c].astype(np.float32), (0, 0), sigma)
        gx = cv2.Sobel(b, cv2.CV_32F, 1, 0, ksize=3) / 8.0
        gy = cv2.Sobel(b, cv2.CV_32F, 0, 1, ksize=3) / 8.0
        gm += gx * gx + gy * gy
        gx_all.append(gx); gy_all.append(gy)
    return np.sqrt(gm), np.mean(gx_all, 0), np.mean(gy_all, 0)


def roi_box(sc, name, cposes_view, centre_tracker, half_m=None):
    """Pixel rectangle (u0,v0,u1,v1) round the projected object centre: the user's rough 'look here' window (the cube is centred on the target)."""
    half = P["roi_half_m"] if half_m is None else half_m
    T = np.linalg.inv(cposes_view)
    pc = T[:3, :3] @ centre_tracker + T[:3, 3]
    z = pc[2]
    cu, cv_ = K[0, 0] * pc[0] / z + K[0, 2], K[1, 1] * pc[1] / z + K[1, 2]
    hu = K[0, 0] * half / z
    return (int(max(0, cu - hu)), int(max(0, cv_ - hu)), int(min(W, cu + hu)), int(min(H, cv_ + hu)))


def edge_outline(rgb, mode, box, chroma_test=False, ref_chroma=None):
    """Outline (bool picture) from picture edges inside the window `box`.  mode: 'grey' (luma gradient) | 'colour' (gradient summed over R,G,B) | 'ir' (1-channel).
    Edge pixels = gradient above max(thr_min, thr_sd x robust sd of the window border's gradient). chroma_test: an edge pixel whose two sides are both table-like
    chromaticity (r/(r+g+b), g/(r+g+b) within tol of the window border's median) is a shadow / texture-brightness edge, not an object edge; it is dropped.
    Then: edges dilated 1 px, flood fill from the window border over non-edge pixels = background, everything else inside the window = object."""
    u0, v0, u1, v1 = box
    img = luma_img(rgb) if mode == "grey" else (rgb if mode == "colour" else rgb)
    gm, gx, gy = _grad_mag(img, P["edge_blur_px"])
    sub = gm[v0:v1, u0:u1]
    ring = np.zeros(sub.shape, bool)
    ring[:6], ring[-6:], ring[:, :6], ring[:, -6:] = True, True, True, True
    rv = sub[ring]
    thr = max(P["edge_thr_min"], np.median(rv) + P["edge_thr_sd"] * 1.4826 * np.median(np.abs(rv - np.median(rv))))
    edge = sub > thr
    if chroma_test and rgb.ndim == 3:
        s = rgb.sum(2) + 1e-6
        ch = np.stack([rgb[..., 0] / s, rgb[..., 1] / s], 2)[v0:v1, u0:u1]
        sm = s[v0:v1, u0:u1]
        refc = np.median(ch[ring].reshape(-1, 2), 0) if ref_chroma is None else ref_chroma
        tol = P["chroma_tol"] + P["chroma_tol_dark"] / np.maximum(sm, 0.12)
        tlike = (np.abs(ch - refc).max(2) < tol).astype(np.uint8)
        # both sides of the edge table-like: look 2 px either way along the gradient direction
        gxs, gys = gx[v0:v1, u0:u1], gy[v0:v1, u0:u1]
        nrm = np.sqrt(gxs ** 2 + gys ** 2) + 1e-9
        hh, ww = sub.shape
        yy, xx = np.mgrid[0:hh, 0:ww]
        both = np.ones(sub.shape, bool)
        for sgn in (-1, 1):
            xs = np.clip(np.round(xx + sgn * 2.5 * gxs / nrm), 0, ww - 1).astype(int)
            ys = np.clip(np.round(yy + sgn * 2.5 * gys / nrm), 0, hh - 1).astype(int)
            both &= tlike[ys, xs] > 0
        edge &= ~both
    e = edge.astype(np.uint8)
    if P["edge_close_px"]:
        e = cv2.dilate(e, np.ones((2 * P["edge_close_px"] + 1,) * 2, np.uint8))
    free = (1 - e).astype(np.uint8)
    n, lab = cv2.connectedComponents(free, connectivity=4)
    border_labels = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    bg = np.isin(lab, border_labels[border_labels > 0])
    obj = ~bg
    if P["edge_close_px"]:
        obj = cv2.erode(obj.astype(np.uint8), np.ones((2 * P["edge_close_px"] + 1,) * 2, np.uint8)) > 0
    # a region that touches the window border is not the object (the horizon, a furniture edge): keep only enclosed regions
    nl, lab2 = cv2.connectedComponents(obj.astype(np.uint8), connectivity=8)
    touch = np.unique(np.concatenate([lab2[0], lab2[-1], lab2[:, 0], lab2[:, -1]]))
    obj = (lab2 > 0) & ~np.isin(lab2, touch[touch > 0])
    full = np.zeros((H, W), bool)
    full[v0:v1, u0:u1] = obj
    return full, edge


def outline_scores(out, truth, box):
    """recall / precision / IoU of an outline against the truth mask inside the window."""
    u0, v0, u1, v1 = box
    o, t = out[v0:v1, u0:u1], truth[v0:v1, u0:u1]
    tp = float((o & t).sum())
    return dict(recall=tp / max(1, t.sum()), precision=tp / max(1, o.sum()) if o.sum() else 0.0, iou=tp / max(1, (o | t).sum()), px=int(t.sum()))


# ============================================================================ oracle target (for hulls where target_lock's designation cannot work: low objects, or symmetric ones it misses)
def oracle_target(sc):
    T0 = np.linalg.inv(sc.T0inv)
    nw, dw_ = np.array([0, -1.0, 0]), 0.35
    n = T0[:3, :3].T @ nw
    d = float(nw @ T0[:3, 3] + dw_)
    top = max(-(c[1] - r[1]) if k != "cyl" else -(c[1] - r[1]) for k, c, r in sc.parts)
    rad = max(max(abs(c[0]) + r[0], abs(c[2]) + r[2]) for k, c, r in sc.parts)
    foot = sc.T0inv[:3, :3] @ BASE + sc.T0inv[:3, 3]
    return L.TL.Target(n, d, foot, float(rad), float(top), 1000)


# ============================================================================ appearance label map (Q6)
LABEL_NAMES = ["N", "S", "H", "O"]


def label_map(rgb, box):
    """uint8 code = class*4 + brightness bucket (0..3). Classes N normal, S shadow (darker than the window's lit reference but same chromaticity),
    H specular highlight (near-saturated, whitish, brighter than the reference), O over/under-exposed (a channel at 98.5 % or mean < 0.035).
    The reference (chromaticity median, 80th-percentile brightness) comes from the border ring of `box` (the user's look-here window)."""
    u0, v0, u1, v1 = box
    mean = rgb.mean(2)
    mx, mn = rgb.max(2), rgb.min(2)
    s = rgb.sum(2) + 1e-6
    ch = np.stack([rgb[..., 0] / s, rgb[..., 1] / s], 2)
    ring = np.zeros((v1 - v0, u1 - u0), bool)
    ring[:6], ring[-6:], ring[:, :6], ring[:, -6:] = True, True, True, True
    refc = np.median(ch[v0:v1, u0:u1][ring].reshape(-1, 2), 0)
    refb_global = np.percentile(mean[v0:v1, u0:u1][ring], 80)
    # local reference ("darker than its neighbours"): brightest of a 51x51 neighbourhood of the 5x5-blurred brightness (the table is not evenly lit)
    refb = cv2.dilate(cv2.blur(mean.astype(np.float32), (5, 5)), np.ones((51, 51), np.uint8))
    tol = P["chroma_tol"] + P["chroma_tol_dark"] / np.maximum(s / 3 * 3, 0.12)
    tlike = np.abs(ch - refc).max(2) < tol
    O = (mx > 0.985) | (mean < 0.035)
    Hh = ~O & (mx > 0.90) & (mn / np.maximum(mx, 1e-6) > 0.7) & (mean > 1.15 * refb_global)
    Sh = ~O & ~Hh & tlike & (mean < 0.88 * refb)
    cls = np.zeros(mean.shape, np.uint8)
    cls[Sh], cls[Hh], cls[O] = 1, 2, 3
    return (cls * 4 + np.digitize(mean, [0.25, 0.5, 0.75]).astype(np.uint8)).astype(np.uint8)
