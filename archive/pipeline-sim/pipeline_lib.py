# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Helpers for tools/pipeline_sim.py: a made-up (ray-cast) hand-held orbit with a 5-view "photo cube",
cuts, a chain + pose-graph + polish registration, fusion metrics, wrap passes and the checkpoint audit.
ALL DATA IS MADE UP (tools/kinect_scene_sim.py). No Kinect was used."""
import os
import sys
import time

os.environ.setdefault("SR305_SKIP_BOOTSTRAP", "1")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import cv2                          # noqa: E402
import numpy as np                  # noqa: E402
import open3d as o3d                # noqa: E402
import kinect_scene_sim as S        # noqa: E402
import lock_bench as LB             # noqa: E402
import target_lock as TL            # noqa: E402
import scaffold as SC               # noqa: E402
import checkpoint_check as CC       # noqa: E402
import scantastic as app            # noqa: E402

SCALE = 0.001
K = S.intrinsics()
H, W = S.H, S.W
_u, _v = np.meshgrid(np.arange(W), np.arange(H))
XR = ((_u - K[0, 2]) / K[0, 0]).astype(np.float32)
YR = ((_v - K[1, 2]) / K[1, 1]).astype(np.float32)
reg = o3d.pipelines.registration
ROBUST_K = 0.006          # Tukey kernel width (m) for ICP; set from PARAMS['icp_robust_k_m'] by pipeline_sim

_T0 = time.time()
_last = [time.time()]
TAG = [""]


# ------------------------------------------------------------------ sensor profiles (see PARAMS["SENSORS"])
CUR = dict(name="kinect_v2", noise=dict(kind="native"), range_m=(0.5, 4.5))
DISABLED_BOXES = set()
_orig_box = S._box


def _box_patched(o, dw, lo, hi):
    if tuple(lo) in DISABLED_BOXES:                      # furniture the orbit passes through is removed from the whole scene
        return np.full(dw.shape[0], np.inf)
    return _orig_box(o, dw, lo, hi)


S._box = _box_patched


def set_sensor(P, name):
    """Patch the simulator's resolution / intrinsics (module globals) and the run parameters for sensor `name`.
    kinect_v2 leaves everything as it was (the simulator's native model)."""
    global K, H, W, XR, YR, _u, _v
    sens = P["SENSORS"][name]
    CUR.clear()
    CUR.update(sens, name=name)
    w, h = sens["res"]
    fh, fv = np.deg2rad(sens["fov_deg"][0]), np.deg2rad(sens["fov_deg"][1])
    S.W, S.H = w, h
    S.FX = (w / 2) / np.tan(fh / 2)
    S.FY = (h / 2) / np.tan(fv / 2)
    S.CX, S.CY = (w - 1) / 2, (h - 1) / 2
    if name == "kinect_v2":                              # keep the simulator's own numbers exactly
        S.W, S.H, S.FX, S.FY, S.CX, S.CY = 512, 424, 366.0, 366.0, 255.5, 211.5
    K = S.intrinsics()
    H, W = S.H, S.W
    _u, _v = np.meshgrid(np.arange(W), np.arange(H))
    XR = ((_u - K[0, 2]) / K[0, 0]).astype(np.float32)
    YR = ((_v - K[1, 2]) / K[1, 1]).astype(np.float32)
    for key in ("orbit_radius_m", "orbit_height_m", "top_height_m", "uncut_max_m"):
        P[key] = sens[key]
    P["min_range_mm"] = sens["range_m"][0] * 1000


def sensor_render(parts, cam, rng, center, turntable=False, angle=0.0, noise=True, clean=None):
    """One frame for the current sensor. Returns (uint16 mm, truth mask, clean metres-as-mm float depth).
    kinect_v2: the simulator's own noisy render. Others: clean ray-cast + this sensor's noise model; the
    grazing-angle dropouts, 0.3% random dropouts and 'flying pixels' are the simulator's (Kinect-v2-derived) ones,
    taken from a noisy render of the same view; only sigma, quantisation and the range limits are the sensor's."""
    rmin, rmax = CUR["range_m"]
    nz = CUR["noise"]
    if nz["kind"] == "native" or not noise:
        d, tr = S.render(angle, parts, rng=rng, cam=cam, center=center, turntable=turntable, noise=noise)
        d = np.where((d < rmin * 1000) | (d > rmax * 1000), 0, d).astype(np.uint16)
        return d, tr, None
    dn, tr = S.render(angle, parts, rng=rng, cam=cam, center=center, turntable=turntable, noise=True)
    if clean is None:
        dc, tr = S.render(angle, parts, rng=rng, cam=cam, center=center, turntable=turntable, noise=False)
    else:
        dc = clean
    valid = (dn > 0) & (dc > 0)
    z = dc.astype(np.float64) / 1000.0
    sig = (nz["a_mm_per_m2"] * z ** 2 + nz.get("floor_mm", 0.3)) * 1e-3
    z2 = z + rng.normal(0, 1, z.shape) * sig
    q = nz.get("quant_mm_per_m2", 0.0)
    if q:
        step = np.maximum(q * z ** 2 * 1e-3, 1e-4)
        z2 = np.round(z2 / step) * step
    z2 = np.where(valid, z2, 0.0)
    dm = np.abs(np.diff(z2, axis=1)) > 0.04                        # mixed pixels at depth edges (same recipe as the simulator)
    dm &= (z2[:, 1:] > 0) & (z2[:, :-1] > 0)
    pick = rng.random(dm.shape)
    a, b = z2[:, :-1].copy(), z2[:, 1:].copy()
    mix = rng.random(dm.shape)
    z2[:, 1:] = np.where(dm & (pick < 0.5), a * mix + b * (1 - mix), z2[:, 1:])
    z2[:, 1:] = np.where(dm & (pick > 0.85), 0, z2[:, 1:])
    d = np.clip(np.round(z2 * 1000), 0, 65535).astype(np.uint16)
    d = np.where((d < rmin * 1000) | (d > rmax * 1000), 0, d).astype(np.uint16)
    return d, tr, dc


def hb(msg, force=True):
    now = time.time()
    if force or now - _last[0] > 15:
        print(f"[{now - _T0:7.1f}s]{TAG[0]} {msg}", flush=True)
        _last[0] = now


class Timer:
    def __init__(self):
        self.ms = {}

    def __call__(self, name):
        return _Tick(self, name)

    def add(self, name, ms):
        self.ms[name] = self.ms.get(name, 0.0) + ms


class _Tick:
    def __init__(self, tm, name):
        self.tm, self.name = tm, name

    def __enter__(self):
        self.t = time.perf_counter()

    def __exit__(self, *a):
        self.tm.add(self.name, (time.perf_counter() - self.t) * 1000)
        _last[0] = _last[0]


# ------------------------------------------------------------------ geometry helpers
def backproject(depth, mask=None):
    ok = depth > 0
    if mask is not None:
        ok = ok & mask
    z = depth[ok].astype(np.float32) * SCALE
    return np.stack([XR[ok] * z, YR[ok] * z, z], 1)


def to_world(P, T):
    return P @ T[:3, :3].T + T[:3, 3]


def pcd_of(P, voxel=None, normals=False, max_points=None):
    c = o3d.geometry.PointCloud()
    c.points = o3d.utility.Vector3dVector(np.asarray(P, np.float64))
    if voxel:
        c = c.voxel_down_sample(voxel)
        if max_points and len(c.points) > max_points:       # keep ICP inside the time budget: uniform random thinning
            c = c.select_by_index(np.random.default_rng(0).choice(len(c.points), max_points, replace=False))
    if normals and len(c.points) >= 5:
        c.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=2.5 * (voxel or 0.006), max_nn=30))
        c.orient_normals_towards_camera_location(np.zeros(3))
    return c


def rot_err_deg(R):
    return float(np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))))


def pose_errors(est, true, idx=None):
    idx = range(len(est)) if idx is None else idx
    deg, mm = [], []
    for i in idx:
        D = np.linalg.inv(true[i]) @ est[i]
        deg.append(rot_err_deg(D[:3, :3]))
        mm.append(float(np.linalg.norm(est[i][:3, 3] - true[i][:3, 3])) * 1000)
    return deg, mm


BOXES = [((0.6, -0.3, 1.6), (1.2, 0.35, 2.0)), ((-1.0, 0.0, 1.2), (-0.6, 0.9, 1.5)),
         ((-0.95, 0.12, 0.55), (-0.45, 0.35, 0.72)), ((0.45, 0.2, 0.5), (0.7, 0.35, 0.65))]


def inside_furniture(pos, margin=0.03):
    for lo, hi in BOXES:
        if all(lo[i] - margin < pos[i] < hi[i] + margin for i in range(3)):
            return True
    return False


# ------------------------------------------------------------------ the made-up scene
class Scene:
    pass


def build_scene(seed, P, mode="hand"):
    """n-frame orbit (mode 'hand': camera moves round a fixed object on the table) or turntable (mode 'turn': still camera,
    object rotates, room static) + 5 cube views + hold frames + clean ground-truth surface (3 mm voxels)."""
    rng = np.random.default_rng(seed)
    sc = Scene()
    sc.seed, sc.mode = seed, mode
    sc.parts = S.random_object(rng)
    sc.radius = float(rng.uniform(*P["orbit_radius_m"]))
    sc.height = float(rng.uniform(*P["orbit_height_m"]))
    n = P["n_frames"]
    base = S.TURNTABLE_C if mode == "turn" else LB.CENTRE
    # furniture that the orbit (or the top camera) would pass through is removed from this scene
    DISABLED_BOXES.clear()
    probe = []
    if mode == "hand":
        for az in np.arange(0, 360, 5):
            a_ = np.deg2rad(az)
            probe.append(base + np.array([sc.radius * np.sin(a_), -sc.height, -sc.radius * np.cos(a_)]))
    else:
        probe.append(base + np.array([0, -sc.height, -sc.radius]))
    probe.append(base + np.array([0.0, -P["top_height_m"], -0.12]))
    for lo, hi in BOXES:
        if any(all(lo[i] - 0.03 < p[i] < hi[i] + 0.03 for i in range(3)) for p in probe):
            DISABLED_BOXES.add(tuple(lo))
    sc.disabled_boxes = len(DISABLED_BOXES)

    def cam(az, top=False):
        if top:
            pos = base + np.array([0.0, -P["top_height_m"], -0.12])
        else:
            a_ = np.deg2rad(az if mode == "hand" else 0.0)
            pos = base + np.array([sc.radius * np.sin(a_), -sc.height, -sc.radius * np.cos(a_)])
        return S.look_at(pos, base + np.array([0, -0.07, 0]))

    def shot(az, top=False, noise=True, clean=None, parts=None):
        R, t = cam(az, top)
        ang = az if (mode == "turn" and not top) else 0.0
        prt = sc.parts if parts is None else parts
        d, tr, dc = sensor_render(prt, (R, t), rng, base, turntable=(mode == "turn"), angle=ang, noise=noise, clean=clean)
        if noise is False:
            d = np.where(d < P["min_range_mm"], 0, d).astype(np.uint16)
        return d, tr, LB.pose_matrix(R, t), dc, ang

    def local_pose(T, ang):
        """camera-to-object-frame transform: hand-held: the world; turntable: Ry(angle) applied about the table centre."""
        if mode == "hand":
            return T
        Ry = S._rot_y(np.deg2rad(ang))
        out = np.identity(4)
        out[:3, :3] = Ry @ T[:3, :3]
        out[:3, 3] = Ry @ (T[:3, 3] - base)
        return out

    Tw, raw, truth, cleans = [], [], [], []
    for k in range(n):
        az = 360.0 * k / n
        clean_d, clean_tr, _, _, _ = shot(az, noise=False)
        d, tr, T, dc, ang = shot(az, clean=None if CUR["noise"]["kind"] == "native" else clean_d.astype(np.float64) * 1.0)
        raw.append(d); truth.append(tr); Tw.append(local_pose(T, ang)); cleans.append((clean_d, clean_tr))
    T0inv = np.linalg.inv(Tw[0])
    sc.T_true = [T0inv @ T for T in Tw]                      # truth in the tracker frame (= camera 0)
    sc.raw = raw
    sc.truth = truth
    sc.depth = [app.remove_depth_edges(d, SCALE, width_px=2) for d in raw]
    sc.hold = [sc.depth[0]] + [app.remove_depth_edges(shot(0.0, clean=cleans[0][0].astype(np.float64))[0], SCALE, width_px=2) for _ in range(5)]
    sc.cube = {}
    for name, (az, top) in dict(front=(0, False), left=(90, False), back=(180, False), right=(270, False),
                                top=(0, True)).items():
        cd, ctr, _, _, _ = shot(az, top=top, noise=False)
        d, tr, T, _, ang = shot(az, top=top, clean=cd.astype(np.float64))
        sc.cube[name] = dict(raw=d, depth=app.remove_depth_edges(d, SCALE, width_px=2), truth=tr, T_true=T0inv @ local_pose(T, ang))
    pts = []
    for k in range(n):
        d, tr = cleans[k]
        pts.append(to_world(backproject(d, tr), sc.T_true[k]))
    sc.gt_pts = np.asarray(pcd_of(np.concatenate(pts), 0.003).points)
    sc.empty = []
    if mode == "turn":                                        # empty-scene pictures for background_ref (object absent)
        for _ in range(P["empty_frames"]):
            d, _, _, _, _ = shot(0.0, parts=[])
            sc.empty.append(d)
    return sc


# ------------------------------------------------------------------ tracker drift and cube pose error
def drift_poses(sc, deg, mm, seed):
    rng = np.random.default_rng(seed)
    E = np.identity(4)
    est = []
    for k, T in enumerate(sc.T_true):
        if k > 0:
            E = E @ LB.small_motion(rng, deg, mm)
        est.append(T @ E)
    return est


def cube_poses(sc, deg, mm, seed):
    rng = np.random.default_rng(seed)
    return {name: v["T_true"] @ LB.small_motion(rng, deg, mm) for name, v in sc.cube.items()}


# ------------------------------------------------------------------ designation (copy of TL.designate that also returns the pixels)
def designate_with_mask(depth, seed=None, rng=None):
    """Copy of target_lock.designate that ALSO returns the designated cluster's pixels (the 'automatic outline').
    Logic unchanged; only the extra return value is new."""
    rng = rng or np.random.default_rng(0)
    h, w = depth.shape
    u0, v0 = seed if seed is not None else (w // 2, h // 2)
    u0, v0 = int(round(u0)), int(round(v0))
    win = depth[max(0, v0 - 6):v0 + 7, max(0, u0 - 6):u0 + 7]
    wv = win[win > 0]
    if wv.size < 20:
        return None, None
    zs = float(np.percentile(wv, 30)) * SCALE
    seed_pt = np.array([(u0 - K[0, 2]) / K[0, 0] * zs, (v0 - K[1, 2]) / K[1, 1] * zs, zs])
    sub, svalid = TL._points(depth, SCALE, K, step=2)
    plane = TL.fit_supporting_plane(sub[svalid], rng, seed_pt)
    if plane is None:
        return None, None
    n, d = plane
    pts, valid = TL._points(depth, SCALE, K)
    hgt = pts @ n + d
    above = valid & (hgt > TL.ABOVE_MIN_M) & (hgt < 0.6)
    d32 = depth.astype(np.float32)
    jump = TL.JUMP_M / SCALE
    cut = np.zeros(depth.shape, bool)
    cut[:, 1:] |= np.abs(np.diff(d32, axis=1)) > jump
    cut[1:, :] |= np.abs(np.diff(d32, axis=0)) > jump
    cand = (above & ~cut).astype(np.uint8)
    count, lab = cv2.connectedComponents(cand, connectivity=4)
    if count <= 1:
        return None, None
    lab_seed = lab[max(0, v0 - 6):v0 + 7, max(0, u0 - 6):u0 + 7]
    ids = np.bincount(lab_seed.ravel(), minlength=count)
    ids[0] = 0
    if ids.max() == 0:
        vv, uu = np.nonzero(lab > 0)
        if len(vv) == 0:
            return None, None
        k = int(np.argmin((vv - v0) ** 2 + (uu - u0) ** 2))
        best = int(lab[vv[k], uu[k]])
    else:
        best = int(ids.argmax())
    sel = lab == best
    cnt = int(sel.sum())
    if cnt < TL.MIN_PIECE_PX:
        return None, None
    Pp = pts[sel]
    hh = Pp @ n + d
    height = float(np.percentile(hh, 99))
    if height < TL.OBJECT_MIN_H_M:
        return None, None
    foot = Pp - np.outer(hh, n)
    centre = np.median(foot, axis=0)
    radius = float(np.percentile(np.linalg.norm(foot - centre, axis=1), 98))
    return TL.Target(n, d, centre, radius, height, cnt), sel


# ------------------------------------------------------------------ outlines for the hull
def rough_outline(truth, rng, grow_px):
    """Same as tools/scaffold_bench.rough_outline: fatter (+) / thinner (-) by grow_px, plus up-to-2 px wobble."""
    m = truth.astype(np.uint8)
    if grow_px:
        k = np.ones((2 * abs(grow_px) + 1,) * 2, np.uint8)
        m = cv2.dilate(m, k) if grow_px > 0 else cv2.erode(m, k)
    dx, dy = rng.integers(-2, 3, 2)
    m = np.roll(np.roll(m, int(dx), 1), int(dy), 0)
    return m > 0


def outline_for(sc, name, mode, rng):
    """mode: 'fat6' | 'exact' | 'thin4' | 'fatN'/'thinN' | 'auto' | 'auto3' (auto + 3 px grow). Returns bool mask or None."""
    tr = sc.cube[name]["truth"]
    if mode == "exact":
        return rough_outline(tr, rng, 0)
    if mode.startswith("fat"):
        return rough_outline(tr, rng, int(mode[3:]))
    if mode.startswith("thin"):
        return rough_outline(tr, rng, -int(mode[4:]))
    if mode.startswith("auto"):
        t, sel = designate_with_mask(sc.cube[name]["depth"], rng=np.random.default_rng(1))
        if sel is None:
            return None
        if mode != "auto":
            g = int(mode[4:])
            sel = cv2.dilate(sel.astype(np.uint8), np.ones((2 * g + 1,) * 2, np.uint8)) > 0
        return sel
    raise ValueError(mode)


def build_hull(sc, target, cposes, mode, P, rng, views=("front", "left", "back", "right", "top")):
    centre = target.centre + target.n * target.height_m / 2
    hull = SC.Scaffold(centre, size_m=P["hull_cube_m"], res=P["hull_res"])
    failed = 0
    for name in views:
        o = outline_for(sc, name, mode, rng)
        if o is None:
            failed += 1
            continue
        hull.carve(o, K, cposes[name])
    hull.failed_views = failed
    return hull


# ------------------------------------------------------------------ cuts (all return a bool pixel mask)
def m_uncut(depth, max_m):
    return (depth > 0) & (depth <= max_m / SCALE)


def m_isolate(depth):
    return app.isolate_subject(depth, SCALE) > 0


def m_cyl(depth, pose, target, margin=None):
    return target.mask(depth, SCALE, K, pose, margin_m=margin)


def m_hull(depth, pose, hull, P, clean=False):
    m = hull.mask(depth, SCALE, K, pose, allow=P["hull_allow"], margin_m=P["hull_margin_m"])
    return TL._clean(m, depth, SCALE) if clean else m


def m_sphere(depth, pose, centre, radius):
    Pt = backproject(depth)
    ok = depth > 0
    W_ = to_world(Pt, pose)
    inside = np.linalg.norm(W_ - centre, axis=1) < radius
    m = np.zeros(depth.shape, bool)
    m[ok] = inside
    return m


def rough_model(sc, target, cposes, P):
    """(2b) the five cube views' cylinder-cut points, merged in the tracker frame (3 mm thinning for speed only)."""
    pts = []
    for name, v in sc.cube.items():
        m = target.mask(v["depth"], SCALE, K, cposes[name])
        pts.append(to_world(backproject(v["depth"], m), cposes[name]))
    return pcd_of(np.concatenate(pts), P["rough_voxel_m"])


def m_rough(depth, pose, rough, d_m, centre):
    """Keep pixels whose point lies within d_m of the rough model (cheap bbox pre-gate, then KD-tree distance)."""
    bb = rough.get_axis_aligned_bounding_box()
    lo, hi = bb.min_bound - d_m, bb.max_bound + d_m
    ok = depth > 0
    Pw = to_world(backproject(depth), pose)
    gate = np.all((Pw >= lo) & (Pw <= hi), axis=1)
    keep = np.zeros(len(Pw), bool)
    if gate.any():
        dist = np.asarray(pcd_of(Pw[gate]).compute_point_cloud_distance(rough))
        keep[np.flatnonzero(gate)[dist <= d_m]] = True
    m = np.zeros(depth.shape, bool)
    m[ok] = keep
    return m


def cut_depth(depth, mask):
    return np.where(mask, depth, 0).astype(depth.dtype)


# ------------------------------------------------------------------ registration (chain + skip + loop closure + pose graph + polish)
def _icp(src, tgt, init, dists, iters):
    T = init
    r = None
    for d, it in zip(dists, iters):
        est_ = (reg.TransformationEstimationPointToPlane(reg.TukeyLoss(k=ROBUST_K)) if ROBUST_K
                else reg.TransformationEstimationPointToPlane())
        r = reg.registration_icp(src, tgt, d, T, est_, reg.ICPConvergenceCriteria(max_iteration=it))
        T = r.transformation
    return r


def _gated(r, init, gate):
    """Accept an ICP result only if it moved the pose less than `gate` (deg, m) from where the prior put it
    (the app also checks ICP steps against the tracker's relative pose before trusting them)."""
    D = np.linalg.inv(init) @ r.transformation
    return rot_err_deg(D[:3, :3]) <= gate[0] and float(np.linalg.norm(D[:3, 3])) <= gate[1]


def register(pts_list, init_poses, P, timer, polish_passes=1, tag=""):
    """pts_list: camera-frame points per frame (already cut). init_poses: tracker poses (camera->tracker).
    Order of steps as scantastic.register_and_merge: pairwise chain -> pose graph with loop closures -> polish against the model.
    Differences (stated in the results): point-to-plane ICP only (no colour), loop window 2 + last<->first closures,
    1 polish pass (app: 2). Returns list of refined poses."""
    n = len(pts_list)
    v = P["reg_voxel_m"]
    with timer("reg_prep"):
        pcds = [pcd_of(p, v, normals=True, max_points=P['reg_max_points']) for p in pts_list]
    alive = [len(c.points) >= P["min_points"] for c in pcds]
    chain = [np.array(init_poses[0])]
    edges = []
    d1, d2 = P["icp_dist_m"]
    with timer("reg_chain"):
        for k in range(n - 1):
            init_rel = np.linalg.inv(init_poses[k]) @ init_poses[k + 1]
            if alive[k] and alive[k + 1]:
                r = _icp(pcds[k + 1], pcds[k], init_rel, (d1, d2), (20, 30))
                good = r.fitness >= P["min_fitness"] and _gated(r, init_rel, P["icp_gate_chain"])
                T = r.transformation if good else init_rel
            else:
                good, T = False, init_rel
            chain.append(chain[k] @ T)
            info = (reg.get_information_matrix_from_point_clouds(pcds[k + 1], pcds[k], d2, T) if good
                    else np.identity(6) * 1e-3)
            edges.append((k + 1, k, T, info, False, (r.inlier_rmse if good else 0.003)))
        # skip edges (window 2) and loop closures between the end and the start of the orbit
        rm = float(np.median([e[5] for e in edges])) if edges else 0.003
        extra = [(k + 2, k) for k in range(n - 2)]
        if P["loop_closure"]:
            extra += [(n - 1, 0), (n - 2, 0), (n - 1, 1)]
        for s, t in extra:
            if not (alive[s] and alive[t]):
                continue
            init = np.linalg.inv(chain[t]) @ chain[s]
            ds = (d1 * 1.6, d2) if abs(s - t) > 3 else (d1, d2)
            r = _icp(pcds[s], pcds[t], init, ds, (20, 30))
            if abs(s - t) > 3:
                timer.add("loop_tried", 1)
            if (r.fitness >= P["min_fitness"] + (0.1 if abs(s - t) > 3 else 0)
                    and r.inlier_rmse <= P["suspicious_factor"] * rm + 0.0005
                    and _gated(r, init, P["icp_gate_loop"] if abs(s - t) > 3 else P["icp_gate_chain"])):
                info = reg.get_information_matrix_from_point_clouds(pcds[s], pcds[t], d2, r.transformation)
                edges.append((s, t, r.transformation, info, True, r.inlier_rmse))
                if abs(s - t) > 3:
                    timer.add("loop_accepted", 1)
    with timer("reg_graph"):
        g = reg.PoseGraph()
        for pz in chain:
            g.nodes.append(reg.PoseGraphNode(pz))
        for s, t, T, info, unc, _rm in edges:
            g.edges.append(reg.PoseGraphEdge(s, t, T, info, uncertain=unc))
        reg.global_optimization(g, reg.GlobalOptimizationLevenbergMarquardt(),
                                reg.GlobalOptimizationConvergenceCriteria(),
                                reg.GlobalOptimizationOption(max_correspondence_distance=d2, edge_prune_threshold=0.25,
                                                             reference_node=0))
        poses = [np.array(nd.pose) for nd in g.nodes]
    for _ in range(polish_passes):
        poses = polish(pcds, poses, alive, P, timer)
    return poses


def polish(pcds, poses, alive, P, timer):
    """One 'polish against the merged model' pass (scantastic._refine_against_model idea; point-to-plane, no colour)."""
    with timer("polish"):
        v = P["reg_voxel_m"]
        model = o3d.geometry.PointCloud()
        for c, T, a in zip(pcds, poses, alive):
            if a:
                model += o3d.geometry.PointCloud(c).transform(T)
        model = model.voxel_down_sample(v)
        model.estimate_normals(o3d.geometry.KDTreeSearchParamHybrid(radius=2.5 * v, max_nn=30))
        new = []
        for c, T, a in zip(pcds, poses, alive):
            if not a:
                new.append(T)
                continue
            placed = o3d.geometry.PointCloud(c).transform(T)
            r = _icp(placed, model, np.identity(4), (P["icp_dist_m"][1],), (20,))
            new.append(r.transformation @ T if r.fitness >= P["polish_fitness"] else T)
        fix = poses[0] @ np.linalg.inv(new[0])
        return [fix @ p for p in new]


# ------------------------------------------------------------------ fusion + metrics
def fuse(pts_list, poses, idx, P):
    pts = [to_world(pts_list[i], poses[i]) for i in idx if len(pts_list[i])]
    if not pts:
        return pcd_of(np.zeros((0, 3)))
    return pcd_of(np.concatenate(pts), P["fuse_voxel_m"])


def gt_of(sc):
    if getattr(sc, '_gt', None) is None:
        sc._gt = pcd_of(sc.gt_pts)
    return sc._gt


def metrics(sc, merged, P):
    out = dict(points=len(merged.points))
    if len(merged.points) == 0:
        return dict(points=0, leak=1.0, obj_mm=float("nan"), comp=0.0)
    d = np.asarray(merged.compute_point_cloud_distance(gt_of(sc)))
    near = d <= P["leak_dist_m"]
    out["leak"] = float(1 - near.mean())
    out["obj_mm"] = float(d[near].mean() * 1000) if near.any() else float("nan")
    dg = np.asarray(gt_of(sc).compute_point_cloud_distance(merged))
    out["comp"] = float((dg <= P["comp_dist_m"]).mean())
    return out


def m1(sc, poses, idx):
    deg, mm = pose_errors(poses, sc.T_true, idx)
    return dict(deg_med=float(np.median(deg)), deg_max=float(np.max(deg)), mm_med=float(np.median(mm)),
                mm_max=float(np.max(mm)))


# ------------------------------------------------------------------ wrap passes
def first_model(merged, target, P, strip_plane=True, cluster=True):
    """Object-only first model: drop points near the supporting plane, keep the largest cluster."""
    Pw = np.asarray(merged.points)
    if len(Pw) == 0:
        return merged
    if strip_plane:
        h = Pw @ target.n + target.d
        Pw = Pw[h > P["plane_strip_m"]]
    c = pcd_of(Pw)
    if cluster and len(Pw) > 50:
        lab = np.asarray(c.cluster_dbscan(eps=P["cluster_eps_m"], min_points=8))
        if lab.size and lab.max() >= 0:
            big = np.argmax(np.bincount(lab[lab >= 0]))
            c = c.select_by_index(np.flatnonzero(lab == big))
    return c


def wrap_margin_points(src_pts, poses, idx, model, margin):
    """Re-cut every frame with 'within `margin` of the first-pass object points' (what a voxel wrap of that margin keeps)."""
    out = {}
    for i in idx:
        p = src_pts[i]
        if len(p) == 0:
            out[i] = p
            continue
        d = np.asarray(pcd_of(to_world(p, poses[i])).compute_point_cloud_distance(model))
        out[i] = p[d <= margin]
    return out


def carve_wrap_points(src_pts, depths, poses, idx, cand_world, P):
    """Free-space carving wrap: a candidate voxel is empty if >= carve_votes frames saw straight through it
    (their measured surface is more than carve_tol_m behind it). Frame points inside surviving voxels are kept."""
    vox = P["carve_voxel_m"]
    key = np.floor(cand_world / vox).astype(np.int64)
    uk, first = np.unique(key, axis=0, return_index=True)
    cen = (uk + 0.5) * vox
    votes = np.zeros(len(cen), int)
    for j in idx:
        Pc = (cen - poses[j][:3, 3]) @ poses[j][:3, :3]
        z = Pc[:, 2]
        ok = z > 0.2
        u = np.full(len(z), -1)
        v = np.full(len(z), -1)
        u[ok] = np.round(Pc[ok, 0] / z[ok] * K[0, 0] + K[0, 2]).astype(int)
        v[ok] = np.round(Pc[ok, 1] / z[ok] * K[1, 1] + K[1, 2]).astype(int)
        ok &= (u >= 0) & (u < W) & (v >= 0) & (v < H)
        D = np.zeros(len(z), np.float32)
        D[ok] = depths[j][v[ok], u[ok]] * SCALE
        ok &= D > 0
        votes += (ok & (z < D - P["carve_tol_m"])).astype(int)
    alive = votes < P["carve_votes"]
    keep_keys = {tuple(k) for k in uk[alive]}
    # include 26-neighbourhood slack of one voxel so a thin surface isn't lost to rounding
    out = {}
    for i in idx:
        p = src_pts[i]
        if len(p) == 0:
            out[i] = p
            continue
        kk = np.floor(to_world(p, poses[i]) / vox).astype(np.int64)
        keep = np.fromiter((tuple(r) in keep_keys for r in kk), bool, len(kk))
        out[i] = p[keep]
    return out, float(1 - alive.mean())


# ------------------------------------------------------------------ audit
def make_checkpoints(sc, cposes, names=("front", "left", "back", "right")):
    return [CC.Checkpoint(n, sc.cube[n]["raw"], SCALE, K, cposes[n], index=None) for n in names]


def audit(cut_depths, poses, cps, timer):
    with timer("audit"):
        pts = CC.frame_points(cut_depths, poses, SCALE, K)
        res = CC.blame(pts, cps)
    return [i for i, _ in res["flagged"]], res


def spoil_depth(raw, rng):
    g = raw.copy()
    h, w = g.shape
    g[h // 2 - 60:h // 2 + 60, w // 2 - 60:w // 2 + 60] = 350
    sel = rng.random(g.shape) < 0.15
    g[sel] = rng.integers(400, 1500, int(sel.sum()))
    return g
