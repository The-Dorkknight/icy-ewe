# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Multipass pipeline simulation for Scantastic hand-held scans: does cutting help registration, does a photo cube
make a cheap first "roughing" pass, does a voxel wrap pay, does a checkpoint audit pay, and which end-to-end order wins.

ALL DATA IS MADE UP (ray-cast simulator tools/kinect_scene_sim.py). No Kinect was used.
Usage:  python tools/pipeline_sim.py A      # idea 1 (registration on differently cut frames), 2 workers
        python tools/pipeline_sim.py B      # ideas 2-6, 2 workers
        python tools/pipeline_sim.py report # tables -> results/RESULTS_pipeline.md and results/pipeline_results.json
"""
import os
import sys

os.environ["OMP_NUM_THREADS"] = "1"               # one thread per worker; two workers = the 2 cores
os.environ["SR305_SKIP_BOOTSTRAP"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import json                                       # noqa: E402
import pickle                                     # noqa: E402
import time                                       # noqa: E402
import traceback                                  # noqa: E402
import numpy as np                                # noqa: E402
import pipeline_lib as L                          # noqa: E402
import target_lock as TL                          # noqa: E402
import lock_bench as LB                           # noqa: E402
from pipeline_params import PARAMS                # noqa: E402

P = PARAMS
L.ROBUST_K = P["icp_robust_k_m"]
# ---- run configuration from the command line:  pipeline_sim.py PHASE [sensor] [hand|turn] [n_objects] [full|lite|reg]
SENSOR = sys.argv[2] if len(sys.argv) > 2 and sys.argv[1] in ("A", "B", "test") else "kinect_v2"
MODE = sys.argv[3] if len(sys.argv) > 3 and sys.argv[1] in ("A", "B", "test") else "hand"
NOBJ = int(sys.argv[4]) if len(sys.argv) > 4 and sys.argv[1] in ("A", "B", "test") else P["n_objects"]
LEVEL = sys.argv[5] if len(sys.argv) > 5 and sys.argv[1] in ("A", "B", "test") else "full"
L.set_sensor(P, SENSOR)
TAG = "" if (SENSOR == "kinect_v2" and MODE == "hand") else f"_{SENSOR}_{'tt' if MODE == 'turn' else 'hh'}"
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
CACHE = os.path.join(RES, "cache" + TAG)
os.makedirs(CACHE, exist_ok=True)
DRIFTS = {"d03": P["drift_default"], "d08": P["drift_bad"]}
if LEVEL != "full":
    DRIFTS = {"d03": P["drift_default"]}          # lite / reg runs: the default drift only (compute budget)


# ------------------------------------------------------------------ per-object context
class Ctx:
    def __init__(self, k):
        self.k = k
        path = os.path.join(CACHE, f"scene{k}.pkl")
        if os.path.exists(path):
            self.sc = pickle.load(open(path, "rb"))
        else:
            L.hb(f"building scene {k}")
            self.sc = L.build_scene(P["seed"] + k, P, MODE)
            pickle.dump(self.sc, open(path, "wb"), protocol=4)
        self.regs_path = os.path.join(CACHE, f"regs{k}.pkl")
        self.regs = pickle.load(open(self.regs_path, "rb")) if os.path.exists(self.regs_path) else {}
        self.tm = {}
        t = time.perf_counter()
        self.target = TL.designate_from_frames(self.sc.hold, L.SCALE, L.K)
        self.t_designate_ms = (time.perf_counter() - t) * 1000
        self.ok = self.target is not None
        if self.ok:
            self.cen = self.target.centre + self.target.n * self.target.height_m / 2
        self._hulls, self._rough, self._cposes, self._est, self._pts = {}, {}, {}, {}, {}

    def save_regs(self):
        pickle.dump(self.regs, open(self.regs_path, "wb"), protocol=4)

    def est(self, name, deg_mm=None, seed_off=0):
        key = (name, seed_off)
        if key not in self._est:
            dm = deg_mm or DRIFTS[name]
            self._est[key] = L.drift_poses(self.sc, dm[0], dm[1], 7000 + 31 * self.k + seed_off + int(dm[0] * 100))
        return self._est[key]

    def cposes(self, err=None, off=0):
        err = err or P["cube_pose_err"]
        key = (err, off)
        if key not in self._cposes:
            self._cposes[key] = L.cube_poses(self.sc, err[0], err[1], 9000 + 17 * self.k + off)
        return self._cposes[key]

    def hull(self, mode=None, err=None, margin=None, off=0, views=("front", "left", "back", "right", "top")):
        mode = mode or P["outline_mode"]
        key = (mode, err or P["cube_pose_err"], off, views)
        if key not in self._hulls:
            rng = np.random.default_rng(5000 + 13 * self.k + off)
            t = time.perf_counter()
            h = L.build_hull(self.sc, self.target, self.cposes(err, off), mode, P, rng, views)
            h.build_ms = (time.perf_counter() - t) * 1000
            self._hulls[key] = h
        h = self._hulls[key]
        return h

    def rough(self, err=None, off=0):
        key = (err or P["cube_pose_err"], off)
        if key not in self._rough:
            t = time.perf_counter()
            r = L.rough_model(self.sc, self.target, self.cposes(err, off), P)
            self._rough[key] = (r, (time.perf_counter() - t) * 1000)
        return self._rough[key][0]

    # -------- cuts
    def masks(self, kind, poses, hull_mode=None, hull_margin=None, rough_d=None, idx=None, cube_err=None, hull_clean=None):
        idx = range(len(poses)) if idx is None else idx
        hull_clean = P.get("hull_clean", True) if hull_clean is None else hull_clean
        out = {}
        ms = []
        for k in idx:
            t = time.perf_counter()
            d = self.sc.depth[k]
            if kind == "uncut":
                m = L.m_uncut(d, P["uncut_max_m"])
            elif kind == "isolate":
                m = L.m_isolate(d)
            elif kind == "cyl":
                m = L.m_cyl(d, poses[k], self.target)
            elif kind == "sphere":
                m = L.m_sphere(d, poses[k], self.cen, P["sphere_radius_m"])
            elif kind in ("hull", "hullcyl", "hullrough"):
                h = self.hull(hull_mode, cube_err)
                saved = P["hull_margin_m"]
                if hull_margin is not None:
                    P["hull_margin_m"] = hull_margin
                m = L.m_hull(d, poses[k], h, P, clean=hull_clean)
                P["hull_margin_m"] = saved
                if kind == "hullcyl":
                    m = L.TL._clean(m & L.m_cyl(d, poses[k], self.target, margin=0.08), d, L.SCALE)
                if kind == "hullrough":
                    m = m & L.m_rough(d, poses[k], self.rough(cube_err), rough_d or P["rough_d_m"], self.cen)
            elif kind == "rough":
                m = L.m_rough(d, poses[k], self.rough(cube_err), rough_d or P["rough_d_m"], self.cen)
            elif kind == "bg":
                m = self.bg_mask(d)
            elif kind == "truth":
                m = L.cv2.dilate(self.sc.truth[k].astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
            else:
                raise ValueError(kind)
            out[k] = m
            ms.append((time.perf_counter() - t) * 1000)
        return out, float(np.mean(ms))

    def bg_mask(self, d):
        if getattr(self, "_bg", None) is None:
            import background_ref as BR
            self._bg = BR.BackgroundReference.from_frames(self.sc.empty, L.SCALE)
        return self._bg.subject_mask(d, L.SCALE)

    def points(self, masks):
        return {k: L.backproject(self.sc.depth[k], m) for k, m in masks.items()}

    # -------- registration (cached on disk so phase B can reuse phase A)
    def register(self, regkind, dname, est=None, tag="", idx=None, **cutkw):
        key = (regkind, dname, tag)
        est = self.est(dname) if est is None else est
        idx = list(range(len(est))) if idx is None else list(idx)
        if key in self.regs and tag == "":
            return self.regs[key]
        t = time.perf_counter()
        masks, cut_ms = self.masks(regkind, est, idx=idx, **cutkw)
        pts = self.points(masks)
        cut_total = (time.perf_counter() - t) * 1000
        tm = L.Timer()
        poses = L.register([pts[k] for k in idx], [est[k] for k in idx], P, tm)
        full = [None] * len(est)
        for j, k in enumerate(idx):
            full[k] = poses[j]
        rec = dict(poses=full, idx=idx, ms=dict(tm.ms, cut=cut_total), cut_ms_per_frame=cut_ms,
                   pts_per_frame=float(np.mean([len(p) for p in pts.values()])))
        self.regs[key] = rec
        L.hb(f"obj{self.k} reg {key} {sum(rec['ms'].values()) / 1000:.1f}s", force=False)
        return rec

    def evaluate(self, poses, pts, idx):
        fused = L.fuse(pts, poses, idx, P)
        out = L.metrics(self.sc, fused, P)
        out.update(L.m1(self.sc, poses, idx))
        return out, fused


def safe(fn, *a, **k):
    try:
        return fn(*a, **k)
    except Exception:
        traceback.print_exc()
        return None


# ------------------------------------------------------------------ PHASE A: idea 1
REGKINDS = ["uncut", "isolate", "cyl", "hull", "sphere"] if MODE == "hand" else ["uncut", "isolate", "bg", "cyl", "hull"]
FINALS = [("as_cut", None), ("cyl", "cyl"), ("hull", "hull"), ("hull&cyl", "hullcyl")]


def phase_a(k):
    L.TAG[0] = f" [A obj{k}]"
    ctx = Ctx(k)
    res = dict(k=k, ok=ctx.ok)
    if not ctx.ok:
        return res
    sc = ctx.sc
    res["designate_ms"] = ctx.t_designate_ms
    res["target"] = ctx.target.describe()
    res["true_obj_height_m"] = None
    n = P["n_frames"]
    rows = []
    for dname in DRIFTS:
        est = ctx.est(dname)
        res["tracker_" + dname] = L.m1(sc, est, range(n))
        kinds = [k_ for k_ in REGKINDS if not (LEVEL in ("lite", "reg") and k_ == "sphere") and not (LEVEL == "reg" and k_ == "cyl")]
        for rk in kinds:
            t0 = time.time()
            rec = ctx.register(rk, dname)
            L.hb(f"obj{k} {dname} reg on {rk}: {time.time() - t0:.1f}s", force=True)
            masks, _ = ctx.masks(rk, est)                     # the stored frames (cut at capture with the tracker poses)
            pts_in = ctx.points(masks)
            for fname, fkind in FINALS:
                if fkind is None:
                    pts = [pts_in[i] for i in range(n)]
                    cut_ms = 0.0
                else:
                    fm, cut_ms = ctx.masks(fkind, rec["poses"])           # final cut with the REGISTERED poses
                    pts = [L.backproject(sc.depth[i], masks[i] & fm[i]) for i in range(n)]
                t = time.perf_counter()
                out, _ = ctx.evaluate(rec["poses"], pts, range(n))
                out.update(drift=dname, reg=rk, final=fname, cut_ms=cut_ms, ms=rec["ms"],
                           pts_per_frame=rec["pts_per_frame"])
                rows.append(out)
        ctx.save_regs()
    res["rows"] = rows
    return res


# ------------------------------------------------------------------ helpers shared by phase B
def light_kind():
    return json.load(open(os.path.join(RES, f"winner{TAG}.json")))["light"]


def per_frame_scores(ctx, kind, poses, **kw):
    n = P["n_frames"]
    masks, ms = ctx.masks(kind, poses, **kw)
    rec, leak, kept = [], [], []
    for i in range(n):
        if ctx.sc.truth[i].sum() < 1000:
            continue
        r, lk, kp = LB.score(L.cut_depth(ctx.sc.depth[i], masks[i]), ctx.sc.truth[i], ctx.sc.depth[i])
        rec.append(r); leak.append(lk); kept.append(kp)
    return dict(recall_med=float(np.median(rec)), recall_min=float(np.min(rec)), leak_med=float(np.median(leak)),
                leak_max=float(np.max(leak)), kept_med=float(np.median(kept)), ms=ms)


# ------------------------------------------------------------------ PHASE B
def phase_b(k):
    L.TAG[0] = f" [B obj{k}]"
    ctx = Ctx(k)
    out = dict(k=k, ok=ctx.ok)
    if not ctx.ok:
        return out
    lk = light_kind()
    oks = [r["k"] for r in pickle.load(open(os.path.join(RES, f"phaseA{TAG}.pkl"), "rb")) if r.get("ok")]
    rank = oks.index(k) if k in oks else 99
    wanted = dict(full=("idea2", "idea3", "idea4", "idea5", "idea6"), mid=("idea2", "idea3", "idea5"), lite=("idea2", "idea5"))[LEVEL]
    for name, fn in (("idea2", idea2), ("idea3", idea3), ("idea4", idea4), ("idea5", idea5), ("idea6", idea6)):
        if name not in wanted:
            continue
        if name == "idea4" and rank >= P.get("idea4_objects", 3):
            continue
        if name == "idea6" and rank >= P.get("idea6_objects", 2):
            continue
        t0 = time.time()
        out[name] = safe(fn, ctx, lk)
        L.hb(f"obj{k} {name} done in {time.time() - t0:.1f}s", force=True)
        ctx.save_regs()
    return out


# ---- idea 2: photo cube as roughing pass
def idea2(ctx, lk):
    n = P["n_frames"]
    sc = ctx.sc
    est = ctx.est("d03")
    rec = ctx.register(lk, "d03")
    fin = rec["poses"]
    light_masks, _ = ctx.masks(lk, est)
    res = dict(rows=[], hull_info={})
    methods = []
    full = LEVEL == "full"
    for mode in (("fat6", "exact", "thin4", "auto", "auto3") if full else ("fat6", "exact", "auto3")):
        methods.append((f"hull[{mode}]", dict(kind="hull", hull_mode=mode)))
    if full:
        methods.append(("hull[fat6] no _clean", dict(kind="hull", hull_mode="fat6", hull_clean=False)))
    for d_m in ((0.01, 0.02, 0.04) if full else (0.02,)):
        methods.append((f"rough pts d={int(d_m * 100)}cm", dict(kind="rough", rough_d=d_m)))
    if MODE == "turn":
        methods.append(("background_ref (empty scene)", dict(kind="bg")))
    for mode in (("fat6", "auto3") if full else ("fat6",)):
        methods.append((f"hull[{mode}]&rough2cm", dict(kind="hullrough", hull_mode=mode, rough_d=0.02)))
    methods.append(("cylinder lock", dict(kind="cyl")))
    methods.append(("isolate_subject", dict(kind="isolate")))
    for mode in (("fat6", "exact", "thin4", "auto", "auto3") if full else ("fat6", "exact", "auto3")):
        h = ctx.hull(mode)
        res["hull_info"][mode] = dict(failed_views=h.failed_views, volume_l=h.volume_m3(allow=P["hull_allow"], margin_m=P["hull_margin_m"]) * 1000,
                                      build_ms=h.build_ms)
    res["rough_ms"] = ctx.rough()  and ctx._rough[(P["cube_pose_err"], 0)][1]
    for name, kw in methods:
        kw = dict(kw)
        kind = kw.pop("kind")
        pre = per_frame_scores(ctx, kind, est, **kw)                 # decided with the tracker's drifted poses
        post = per_frame_scores(ctx, kind, fin, **kw)                # decided with the registered poses
        fm, cut_ms = ctx.masks(kind, fin, **kw)
        pts = [L.backproject(sc.depth[i], fm[i]) for i in range(n)]
        mt, _ = ctx.evaluate(fin, pts, range(n))
        res["rows"].append(dict(method=name, pre=pre, post=post, cut_ms=cut_ms, **mt))
        L.hb(f"obj{ctx.k} idea2 {name}", force=False)
    return res


# ---- wrap passes (idea 3 and pipelines)
def wrap_run(ctx, src_pts, poses, idx, model_src, target_margin, mode="margin", passes=2, depths=None):
    """Return list of per-pass dicts. src_pts: {frame: points} (the frames' stored, lightly cut points).
    model_src: pass-1 fused cloud. Each pass: build wrap from the previous fused model, re-cut, polish once, fuse."""
    sc = ctx.sc
    n = P["n_frames"]
    out = []
    cur_model = model_src
    cur_poses = list(poses)
    for p in range(passes):
        t0 = time.perf_counter()
        if mode.startswith("margin"):
            m0 = L.first_model(cur_model, ctx.target, P, strip_plane=True, cluster=True) if mode != "margin_raw" else cur_model
            new = L.wrap_margin_points(src_pts, cur_poses, idx, m0, target_margin)
            wrap_ms = (time.perf_counter() - t0) * 1000
        elif mode == "carve_pass1":
            new, frac = L.carve_wrap_points(src_pts, sc.depth, cur_poses, idx, np.asarray(cur_model.points), P)
            wrap_ms = (time.perf_counter() - t0) * 1000
        elif mode == "carve_room":
            cand = np.concatenate([L.to_world(src_pts[i], cur_poses[i]) for i in idx if len(src_pts[i])])
            new, frac = L.carve_wrap_points(src_pts, sc.depth, cur_poses, idx, cand, P)
            wrap_ms = (time.perf_counter() - t0) * 1000
        else:
            raise ValueError(mode)
        tm = L.Timer()
        pcds = [L.pcd_of(new[i], P["reg_voxel_m"], normals=True, max_points=P["reg_max_points"]) if i in new else None for i in range(n)]
        alive = [(pcds[i] is not None and len(pcds[i].points) >= P["min_points"]) for i in range(n)]
        use = [i for i in idx if alive[i]]
        sub = L.polish([pcds[i] for i in use], [cur_poses[i] for i in use], [True] * len(use), P, tm)
        pol = list(cur_poses)
        for j, i in enumerate(use):
            pol[i] = sub[j]
        pts_all = [new.get(i, np.zeros((0, 3))) for i in range(n)]
        mt, fused = ctx.evaluate(pol, pts_all, idx)
        mt.update(pass_no=p + 2, wrap_ms=wrap_ms, polish_ms=tm.ms.get("polish", 0.0))
        out.append(mt)
        cur_model, cur_poses = fused, pol
    return out


def pass1(ctx, lk, dname, final="hull", idx=None, **kw):
    """P2 pass 1: light-cut registration, then the final cut (hull) with registered poses."""
    n = P["n_frames"]
    est = ctx.est(dname)
    rec = ctx.register(lk, dname)
    idx = list(range(n)) if idx is None else list(idx)
    lm, _ = ctx.masks(lk, est)
    fm, cut_ms = ctx.masks(final, rec["poses"], **kw)
    pts = {i: L.backproject(ctx.sc.depth[i], lm[i] & fm[i]) for i in range(n)}
    light = ctx.points(lm)
    mt, fused = ctx.evaluate(rec["poses"], [pts[i] for i in range(n)], idx)
    mt["cut_ms"] = cut_ms
    return rec, pts, light, mt, fused


def idea3(ctx, lk):
    res = dict(rows=[])
    n = P["n_frames"]
    for dname in DRIFTS:
        rec, pts, light, mt1, fused1 = pass1(ctx, lk, dname)
        res["rows"].append(dict(drift=dname, mode="pass1 (hull)", margin=None, **mt1))
        poses = rec["poses"]
        for mode in ("margin", "margin_raw", "carve_pass1", "carve_room"):
            margins = P["wrap_margins_m"] if mode.startswith("margin") else (None,)
            if dname == "d08":
                continue                      # compute budget: wrap passes at the default drift only
            if mode != "margin":
                margins = (0.02,)
            for mg in margins:
                src = light if mode in ("margin", "margin_raw", "carve_room") else pts
                passes = 3 if (dname == "d03" and (mode == "margin" or mode == "carve_pass1")) else 2
                rows = wrap_run(ctx, src, poses, list(range(n)), fused1, mg, mode=mode, passes=passes)
                for r in rows:
                    res["rows"].append(dict(drift=dname, mode=mode, margin=mg, **r))
                L.hb(f"obj{ctx.k} idea3 {dname} {mode} {mg}", force=False)
    return res


# ---- idea 4: checkpoint audit
def cut_for_audit(ctx, kind, poses, depths, truths=None, garbage=None):
    n = P["n_frames"]
    out = []
    for i in range(n):
        d = depths[i]
        if kind == "truth":
            tr = truths[i]
            m = L.cv2.dilate(tr.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        elif kind == "isolate":
            m = L.m_isolate(d)
        elif kind == "cyl":
            m = L.m_cyl(d, poses[i], ctx.target)
        elif kind == "hull":
            m = L.m_hull(d, poses[i], ctx.hull(), P, clean=P.get("hull_clean", True))
        out.append(L.cut_depth(d, m))
    return out


def sabotage(ctx, victim, kind, rng):
    """Return (depths, truths, est_poses) with frame `victim` sabotaged."""
    sc = ctx.sc
    depths = list(sc.depth)
    truths = list(sc.truth)
    est = list(ctx.est("d03"))
    if kind == "pose":
        est[victim] = est[victim] @ LB.small_motion(rng, *P["sabotage_pose"])
    elif kind == "spoil":
        g = L.spoil_depth(sc.raw[victim], rng)
        depths[victim] = L.app.remove_depth_edges(g, L.SCALE, width_px=2)
        h, w = g.shape
        tr = np.zeros_like(truths[victim])
        tr[h // 2 - 120:h // 2 + 120, w // 2 - 140:w // 2 + 140] = True   # yesterday's baseline: the cut keeps the spoiled region
        truths[victim] = tr
    return depths, truths, est


def register_with(ctx, lk, depths, est, idx, tag):
    """light-cut registration of a (possibly sabotaged / reduced) frame set; not cached on disk."""
    sc = ctx.sc
    masks = {}
    for i in idx:
        d = depths[i]
        if lk == "uncut":
            masks[i] = L.m_uncut(d, P["uncut_max_m"])
        elif lk == "isolate":
            masks[i] = L.m_isolate(d)
        elif lk == "cyl":
            masks[i] = L.m_cyl(d, est[i], ctx.target)
        elif lk == "sphere":
            masks[i] = L.m_sphere(d, est[i], ctx.cen, P["sphere_radius_m"])
        else:
            masks[i] = L.m_hull(d, est[i], ctx.hull(), P, clean=True)
    pts = {i: L.backproject(depths[i], masks[i]) for i in idx}
    tm = L.Timer()
    poses = L.register([pts[i] for i in idx], [est[i] for i in idx], P, tm)
    full = list(est)
    for j, i in enumerate(idx):
        full[i] = poses[j]
    return full, pts, masks, tm.ms


def fuse_final(ctx, depths, poses, pts_light_masks, idx, hull_poses=None):
    """final hull cut with the registered poses on the (sabotaged) light-cut frames; returns metrics (m1 over idx)."""
    n = P["n_frames"]
    pts = []
    for i in range(n):
        if i not in idx:
            pts.append(np.zeros((0, 3)))
            continue
        m = L.m_hull(depths[i], poses[i], ctx.hull(), P, clean=True) & pts_light_masks[i]
        pts.append(L.backproject(depths[i], m))
    mt, _ = ctx.evaluate(poses, pts, idx)
    return mt


def idea4(ctx, lk):
    n = P["n_frames"]
    sc = ctx.sc
    rng = np.random.default_rng(31000 + ctx.k)
    cps = L.make_checkpoints(sc, ctx.cposes())
    tm = L.Timer()
    res = dict(detect=[], clean=[], effects=[])
    victims = [int(v) for v in rng.choice(P["victims"], 2, replace=False)]
    # ---- clean runs
    est = ctx.est("d03")
    fin_clean = ctx.register(lk, "d03")["poses"]
    for place, poses in (("pre", est), ("post", fin_clean)):
        for ckind in ("truth", "cyl", "hull", "isolate"):
            cd = cut_for_audit(ctx, ckind, poses, sc.depth, sc.truth)
            fl, _ = L.audit(cd, poses, cps, tm)
            res["clean"].append(dict(place=place, cut=ckind, flagged=len(fl)))
    # ---- sabotaged runs
    for v in victims:
        for skind in ("pose", "spoil"):
            depths, truths, est_s = sabotage(ctx, v, skind, np.random.default_rng(777 + 13 * v + ctx.k))
            t0 = time.time()
            fin_s, pts_s, masks_s, reg_ms = register_with(ctx, lk, depths, est_s, list(range(n)), "sab")
            audits = {}
            for place, poses in (("pre", est_s), ("post", fin_s)):
                for ckind in ("truth", "cyl", "hull", "isolate"):
                    cd = cut_for_audit(ctx, ckind, poses, depths, truths)
                    fl, _ = L.audit(cd, poses, cps, tm)
                    audits[(place, ckind)] = fl
                    res["detect"].append(dict(victim=v, sab=skind, place=place, cut=ckind, hit=(v in fl),
                                              wrong=len([i for i in fl if i != v]), flagged=fl))
            # effects, with the cut the pipeline would use (hull)
            base = fuse_final(ctx, depths, fin_s, masks_s, list(range(n)))
            fl_post = audits[("post", "hull")]
            keep_post = [i for i in range(n) if i not in fl_post]
            aft_post = fuse_final(ctx, depths, fin_s, masks_s, keep_post)
            fl_pre = audits[("pre", "hull")]
            keep_pre = [i for i in range(n) if i not in fl_pre]
            if fl_pre:
                fin_p, pts_p, masks_p, _ = register_with(ctx, lk, depths, est_s, keep_pre, "pre")
                aft_pre = fuse_final(ctx, depths, fin_p, masks_p, keep_pre)
            else:
                aft_pre = base
            clean_fin = fuse_final(ctx, sc.depth, fin_clean, ctx.masks(lk, est)[0], list(range(n)))
            res["effects"].append(dict(victim=v, sab=skind, clean=clean_fin, none=base, post=aft_post, pre=aft_pre,
                                       n_post=len(fl_post), n_pre=len(fl_pre)))
            L.hb(f"obj{ctx.k} idea4 victim {v} {skind} {time.time() - t0:.1f}s", force=True)
    res["audit_ms_per_call"] = tm.ms.get("audit", 0.0)
    return res


# ---- idea 5: end-to-end pipelines
def idea5(ctx, lk):
    n = P["n_frames"]
    sc = ctx.sc
    res = dict(rows=[])
    cps = L.make_checkpoints(sc, ctx.cposes())
    for dname in DRIFTS:
        est = ctx.est(dname)
        tm_a = L.Timer()
        rows = {}

        def rec_row(name, mt, ms, extra=None):
            row = dict(pipe=name, drift=dname, ms=ms, **mt)
            if extra:
                row.update(extra)
            res["rows"].append(row)

        # P0, P1: cut at capture, register, fuse
        for name, rk in (("P0 isolate_subject", "isolate"), ("P1 cylinder", "cyl")):
            rec = ctx.register(rk, dname)
            masks, cut_ms = ctx.masks(rk, est)
            pts = ctx.points(masks)
            mt, _ = ctx.evaluate(rec["poses"], [pts[i] for i in range(n)], range(n))
            rec_row(name, mt, dict(rec["ms"], designate=ctx.t_designate_ms if rk == "cyl" else 0.0))
        # PU: register with the room IN (uncut), cut later with the hull;  Pbg: background_ref cut (turntable) -> register -> fuse
        recu, ptsu, _, mtu, _ = pass1(ctx, "uncut", dname)
        rec_row("PU uncut reg -> hull cut", mtu, dict(recu["ms"], designate=ctx.t_designate_ms, hull_build=ctx.hull().build_ms, final_cut=mtu["cut_ms"]))
        if MODE == "turn":
            recb = ctx.register("bg", dname)
            mb, cb = ctx.masks("bg", est)
            mt, _ = ctx.evaluate(recb["poses"], [ctx.points(mb)[i] for i in range(n)], range(n))
            rec_row("Pbg background_ref cut -> reg -> fuse", mt, dict(recb["ms"]))
        # P2: light registration -> hull cut -> fuse
        rec, pts, light, mt, fused1 = pass1(ctx, lk, dname)
        hull = ctx.hull()
        ms2 = dict(rec["ms"], designate=ctx.t_designate_ms, hull_build=hull.build_ms, final_cut=mt["cut_ms"])
        rec_row("P2 light reg + cube hull", mt, ms2)
        poses = rec["poses"]
        # P3: + checkpoint audit (after registration: drop flagged frames from the fusion)
        cd = []
        for i in range(n):
            cd.append(L.cut_depth(sc.depth[i], L.m_hull(sc.depth[i], poses[i], hull, P, clean=True)))
        tma = L.Timer()
        fl, _ = L.audit(cd, poses, cps, tma)
        keep = [i for i in range(n) if i not in fl]
        mt3, fused3 = ctx.evaluate(poses, [pts[i] for i in range(n)], keep)
        rec_row("P3 = P2 + audit drop (after reg)", mt3, dict(ms2, audit=tma.ms["audit"]), dict(dropped=fl))
        if LEVEL == "full":
            # P3b: audit before registration (drops frames, then register the rest)
            cd0 = [L.cut_depth(sc.depth[i], L.m_hull(sc.depth[i], est[i], hull, P, clean=True)) for i in range(n)]
            tmb = L.Timer()
            fl0, _ = L.audit(cd0, est, cps, tmb)
            keep0 = [i for i in range(n) if i not in fl0]
            if fl0:
                fin_b, ptsb, masksb, regb = register_with(ctx, lk, sc.depth, est, keep0, "pre")
                mt3b = fuse_final(ctx, sc.depth, fin_b, masksb, keep0)
            else:
                regb, mt3b = rec["ms"], mt3
            rec_row("P3b = audit before reg", mt3b, dict(regb, audit=tmb.ms["audit"], designate=ctx.t_designate_ms, hull_build=hull.build_ms), dict(dropped=fl0))
        # P4: P3 + wrap pass (margin sweep, picked at report time; also carve)
        for mg in (P["wrap_margins_m"] if LEVEL == "full" else (0.02,)):
            rows_w = wrap_run(ctx, light, poses, keep, fused3, mg, mode="margin", passes=1)
            w = rows_w[0]
            rec_row(f"P4 = P3 + wrap {int(mg * 100)}cm", w, dict(ms2, audit=tma.ms["audit"], wrap=w["wrap_ms"], polish2=w["polish_ms"]),
                    dict(dropped=fl))
        # P5: Matthew's order exactly: cube -> rough point model -> discard far points (before registration)
        #     -> register -> scaffold voxel wrap (hull) -> wrap around first-pass object
        rd = P["rough_d_m"]
        t0 = time.perf_counter()
        masks5, cut5 = ctx.masks("rough", est, rough_d=rd)
        pts5 = ctx.points(masks5)
        tm5 = L.Timer()
        poses5 = L.register([pts5[i] for i in range(n)], est, P, tm5)
        hm, hcut = ctx.masks("hull", poses5)
        pts5h = [L.backproject(sc.depth[i], masks5[i] & hm[i]) for i in range(n)]
        mt5, f5 = ctx.evaluate(poses5, pts5h, range(n))
        ms5 = dict(tm5.ms, designate=ctx.t_designate_ms, rough_model=ctx._rough[(P["cube_pose_err"], 0)][1], rough_cut=cut5 * n,
                   hull_build=hull.build_ms, final_cut=hcut * n)
        rec_row("P5a Matthew: cube rough -> discard -> reg -> hull", mt5, ms5)
        pts5d = ctx.points(masks5)
        for mg in (P["wrap_margins_m"] if LEVEL == "full" else (0.02,)):
            w = wrap_run(ctx, pts5d, poses5, list(range(n)), f5, mg, mode="margin", passes=1)[0]
            rec_row(f"P5b Matthew: ... -> wrap {int(mg * 100)}cm", w, dict(ms5, wrap=w["wrap_ms"], polish2=w["polish_ms"]))
        if LEVEL == "full":
            # P6: P4 plus intermediate steps found helpful: after registration hull AND rough-model gate, audit, plane strip + cluster wrap
            hrm, hr_ms = ctx.masks("hullrough", poses, rough_d=rd, hull_mode=None)
            pts6 = {i: L.backproject(sc.depth[i], lm_ & hrm[i]) for i, lm_ in ctx.masks(lk, est)[0].items()}
            mt6, f6 = ctx.evaluate(poses, [pts6[i] for i in range(n)], range(n))
            rec_row("P6a = P2 + hull&rough gate", mt6, dict(ms2, rough_model=ctx._rough[(P["cube_pose_err"], 0)][1], final_cut=hr_ms * n))
            cd6 = [L.cut_depth(sc.depth[i], hrm[i]) for i in range(n)]
            tm6 = L.Timer()
            fl6, _ = L.audit(cd6, poses, cps, tm6)
            keep6 = [i for i in range(n) if i not in fl6]
            mt6b, f6b = ctx.evaluate(poses, [pts6[i] for i in range(n)], keep6)
            for mg in P["wrap_margins_m"]:
                w = wrap_run(ctx, light, poses, keep6, f6b, mg, mode="margin", passes=1)[0]
                rec_row(f"P6b = P6a + audit + wrap {int(mg * 100)}cm", w, dict(ms2, rough_model=ctx._rough[(P["cube_pose_err"], 0)][1],
                                                                             audit=tm6.ms["audit"], wrap=w["wrap_ms"], polish2=w["polish_ms"]),
                        dict(dropped=fl6))
        L.hb(f"obj{ctx.k} idea5 {dname} done", force=True)
    return res


# ---- idea 6: sensitivity (final cut only, except drift)
def idea6(ctx, lk):
    n = P["n_frames"]
    sc = ctx.sc
    res = dict(rows=[])
    est = ctx.est("d03")
    fin = ctx.register(lk, "d03")["poses"]
    lm, _ = ctx.masks(lk, est)

    def final_hull(label, value, poses, lmask, **kw):
        fm, cut_ms = ctx.masks("hull", poses, **kw)
        pts = [L.backproject(sc.depth[i], lmask[i] & fm[i]) for i in range(n)]
        mt, _ = ctx.evaluate(poses, pts, range(n))
        res["rows"].append(dict(sweep=label, value=value, **mt))

    for mode in ("exact", "fat3", "fat6", "fat12", "fat20", "thin2", "thin4", "thin8", "auto", "auto3"):
        final_hull("outline", mode, fin, lm, hull_mode=mode)
    for ce in ((0.2, 2.0), (0.5, 5.0), (1.0, 10.0), (2.0, 20.0), (5.0, 50.0)):
        final_hull("cube_pose_err", f"{ce[0]}deg+{ce[1]}mm", fin, lm, cube_err=ce)
    for mg in (0.0, 0.005, 0.015, 0.03, 0.05):
        final_hull("hull_margin_m", mg, fin, lm, hull_margin=mg)
    # wrap margin sweep on top (P4-like)
    rec, pts, light, mt1, fused1 = pass1(ctx, lk, "d03")
    for mg in (0.005, 0.01, 0.02, 0.03, 0.05):
        w = wrap_run(ctx, light, fin, list(range(n)), fused1, mg, mode="margin", passes=1)[0]
        res["rows"].append(dict(sweep="wrap_margin_m", value=mg, **w))
    # drift sweep (needs its own registrations)
    for dm in ((0.1, 1.0), (0.3, 3.0), (0.8, 8.0), (1.5, 15.0), (2.5, 25.0)):
        est2 = ctx.est("sw%.1f" % dm[0], deg_mm=dm, seed_off=3)
        rec2 = ctx.register(lk, "sw%.1f" % dm[0], est=est2, tag="sw")
        lm2, _ = ctx.masks(lk, est2)
        tr = L.m1(sc, est2, range(n))
        fm, _ = ctx.masks("hull", rec2["poses"])
        pts2 = [L.backproject(sc.depth[i], lm2[i] & fm[i]) for i in range(n)]
        mt, f2 = ctx.evaluate(rec2["poses"], pts2, range(n))
        w = wrap_run(ctx, ctx.points(lm2), rec2["poses"], list(range(n)), f2, 0.02, mode="margin", passes=1)[0]
        res["rows"].append(dict(sweep="drift", value=f"{dm[0]}deg+{dm[1]}mm", tracker=tr, **mt))
        res["rows"].append(dict(sweep="drift_wrap2cm", value=f"{dm[0]}deg+{dm[1]}mm", **w))
        L.hb(f"obj{ctx.k} idea6 drift {dm}", force=False)
    return res


# ------------------------------------------------------------------ drivers
def _worker(args):
    phase, k = args
    try:
        return (phase_a if phase == "A" else phase_b)(k)
    except Exception:
        traceback.print_exc()
        return dict(k=k, ok=False, error=traceback.format_exc())


def run_phase(phase):
    import multiprocessing as mp
    n = NOBJ
    t0 = time.time()
    ctx = mp.get_context("fork")
    out = []
    with ctx.Pool(2) as pool:
        for r in pool.imap_unordered(_worker, [(phase, k) for k in range(n)]):
            out.append(r)
            L.hb(f"phase {phase}: object {r.get('k')} finished (ok={r.get('ok')})", force=True)
    out.sort(key=lambda r: r["k"])
    path = os.path.join(RES, f"phase{phase}{TAG}.pkl")
    pickle.dump(out, open(path, "wb"))
    print(f"phase {phase} wall time {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "A"
    if what == "A":
        run_phase("A")
    elif what == "B":
        run_phase("B")
    elif what == "test":
        k = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        if len(sys.argv) > 3:
            REGKINDS = sys.argv[3].split(",")
        r = phase_a(k)
        print(r["tracker_d03"], r["tracker_d08"])
        for w in r["rows"]:
            print(f"{w['drift']} reg={w['reg']:8s} final={w['final']:9s} m1 {w['deg_med']:.2f}/{w['deg_max']:.2f} deg {w['mm_med']:.1f}/{w['mm_max']:.1f} mm  leak {w['leak']:.3f} err {w['obj_mm']:.2f} comp {w['comp']:.3f} pts {w['points']}")
    elif what == "report":
        import pipeline_report
        pipeline_report.main()
