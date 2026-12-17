# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Appearance experiments (Q1-Q6) for Scantastic. ALL DATA IS MADE UP (ray-cast simulator; no camera, no real inks).
Usage: python tools/appearance_sim.py build            # scene geometry + depth, cached
       python tools/appearance_sim.py run Q1|Q2|Q3|Q4|Q5|Q6|T   # experiments (2 workers), results/raw_<Q>.json
       python tools/appearance_sim.py selftest"""
import os
import sys
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["SR305_SKIP_BOOTSTRAP"] = "1"
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import json, pickle, time, traceback          # noqa: E402
import multiprocessing as mp                  # noqa: E402
import numpy as np                            # noqa: E402
import cv2                                    # noqa: E402
import open3d as o3d                          # noqa: E402
import appearance_lib as A                    # noqa: E402
import pipeline_lib as L                      # noqa: E402
import scaffold as SC                         # noqa: E402
from appearance_params import PARAMS as P, PALETTE, luma   # noqa: E402

L.ROBUST_K = P["icp_robust_k_m"]
ROOT = os.path.dirname(HERE)
RES = os.path.join(ROOT, "results")
CACHE = os.path.join(RES, "cache")
os.makedirs(CACHE, exist_ok=True)
SCALE = L.SCALE
K = A.K
DRIFT = dict(d03=P["drift_default"], d08=P["drift_bad"])
_T0 = time.time()


def hb(msg):
    print(f"[{time.time() - _T0:7.1f}s] {msg}", flush=True)


# ------------------------------------------------------------------ scenes and contexts
SCENE_KEYS = ["pile0", "pile1", "pile2", "pile3", "cylinder", "sphere", "slab", "card", "coin"]
_SC = {}


def get_scene(key):
    if key in _SC:
        return _SC[key]
    path = os.path.join(CACHE, f"scene_{key}.pkl")
    if os.path.exists(path):
        sc = pickle.load(open(path, "rb"))
    else:
        sc = A.pile_scene(int(key[4:])) if key.startswith("pile") else A.sym_scene(key)
        pickle.dump(sc, open(path, "wb"), protocol=4)
    _SC[key] = sc
    return sc


class Ctx:
    def __init__(self, sc):
        self.sc = sc
        self.target = L.TL.designate_from_frames(sc.hold, SCALE, K)
        self.designated = self.target is not None
        if self.target is None:
            self.target = A.oracle_target(sc)
        self.centre = A.BASE + np.array([0, -0.04, 0.0])
        self.centre_tr = sc.T0inv[:3, :3] @ self.centre + sc.T0inv[:3, 3]
        self.cp = L.cube_poses(sc, *P["cube_pose_err"], 9000 + sc.seed % 1000)
        self._hull = {}

    def hull(self, mode="fat6"):
        if mode not in self._hull:
            rng = np.random.default_rng(5000 + self.sc.seed % 1000)
            c = self.centre_tr
            h = SC.Scaffold(c, size_m=P["hull_cube_m"], res=P["hull_res"])
            for name in ("front", "left", "back", "right", "top"):
                h.carve(L.rough_outline(self.sc.cube[name]["truth"], rng, 6), K, self.cp[name])
            self._hull[mode] = h
        return self._hull[mode]

    def hull_from_outlines(self, outs):
        h = SC.Scaffold(self.centre_tr, size_m=P["hull_cube_m"], res=P["hull_res"])
        failed = 0
        for name, o in outs.items():
            if o is None or o.sum() < 20:
                failed += 1
                continue
            h.carve(o, K, self.cp[name])
        h.failed_views = failed
        return h

    def est(self, dname, off=0):
        dm = DRIFT[dname]
        return L.drift_poses(self.sc, dm[0], dm[1], 7000 + self.sc.seed % 1000 * 31 + int(dm[0] * 100) + off)

    def masks_in(self, frameset, est, hull=None):
        hull = hull or (self.hull() if frameset == "obj" else None)
        out = []
        for k, d in enumerate(self.sc.depth):
            out.append(L.m_uncut(d, P["uncut_max_m"]) if frameset == "room" else L.m_hull(d, est[k], hull, P, clean=True))
        return out

    def final_mask(self, d, pose, hull):
        m = L.m_hull(d, pose, hull, P, clean=True)
        return L.TL._clean(m & L.m_cyl(d, pose, self.target, margin=0.08), d, SCALE)


def evaluate(ctx, poses, masks_in, hull=None, frames=None, rng_frames=None):
    sc = ctx.sc
    hull = hull or ctx.hull()
    n = len(sc.depth)
    idx = range(n) if frames is None else frames
    pts = {}
    for i in idx:
        fm = ctx.final_mask(sc.depth[i], poses[i], hull)
        pts[i] = L.backproject(sc.depth[i], masks_in[i] & fm)
    fused = L.fuse(pts, poses, idx, P)
    out = L.metrics(sc, fused, P)
    out.update(L.m1(sc, poses, idx))
    return out, pts


# ------------------------------------------------------------------ registration inputs
def picture(ims_f, name):
    if name == "b":
        return ims_f["rgb"]
    if name == "c":
        return A.luma_img(ims_f["rgb"])
    return ims_f[dict(d="ir", d2="ir_c", e="pir", f="poff")[name]]


INPUT_NAMES = dict(a="depth only (yesterday)", b="RGB", c="grey (luma)", d="IR amplitude raw", d2="IR amplitude range-corrected",
                   e="projector IR (emitter on)", f="projector IR, emitter-off pictures")


def run_regs(ctx, V, vseed, drift, frameset, inputs, match=False, excl=None, keep_poses=None, extra=None, rep=0):
    """Register one scene with each input in `inputs`. excl: None | 'labels' (drop S/H/O pixels from the coloured clouds). Returns list of rows."""
    sc = ctx.sc
    est = ctx.est(drift, off=rep * 101)
    vseed = vseed + rep * 17
    masks = ctx.masks_in(frameset, est)
    modes = {"a": (), "b": ("rgb",), "c": ("rgb",), "d": ("ir",), "d2": ("ir",), "e": ("pir",), "f": ("poff",)}
    need = tuple(sorted({m for i in inputs for m in modes[i]})) + (("rgb",) if excl else ())
    t = time.perf_counter()
    srf = A.make_appearance(sc, V, vseed)
    ims = A.render_set(sc, srf, V, vseed + 1, frames=True, cube=False, roi=None if frameset == "room" else 0.5, modes=need or ("ir",))
    t_render = (time.perf_counter() - t) * 1000
    rows = []
    for inp in inputs:
        pts_in = [L.backproject(d, m) for d, m in zip(sc.depth, masks)]
        t = time.perf_counter()
        tm = L.Timer()
        fail = 0
        if inp == "a":
            poses = L.register(pts_in, est, P, tm)
        else:
            mm = masks
            if excl:
                mm = []
                for k, m in enumerate(masks):
                    lab = A.label_map(ims["frames"][k]["rgb"], A.roi_box(sc, "x", sc.cams[k] if False else sc.T_true[k], ctx.centre_tr))
                    mm.append(m & ((lab >> 2) == 0))
            p6 = [A.cloud6(d, m, picture(f, inp)) for d, m, f in zip(sc.depth, mm, ims["frames"])]
            with A.ColourICP(match=match) as c:
                c.grey_mode = inp in ("c", "d", "d2", "e", "f")
                poses = L.register(p6, est, P, tm)
            fail = c.fail
        t_reg = (time.perf_counter() - t) * 1000
        ev, _ = evaluate(ctx, poses, masks)
        row = dict(scene=sc.name, V={k: v for k, v in V.items() if v is not None and k not in ("obj_c1", "obj_c2")}, drift=drift, frameset=frameset,
                   input=inp, match=match, excl=excl, rep=rep, reg_ms=t_reg, stage_ms={k: round(v) for k, v in tm.ms.items()}, icp_fail=fail,
                   pts_per_frame=float(np.mean([len(p) for p in pts_in])), pattern=getattr(sc, "pattern_kind", None), **ev)
        if extra:
            row.update(extra)
        rows.append(row)
        if keep_poses is not None:
            keep_poses[(sc.name, drift, frameset, inp, json.dumps(row["V"], sort_keys=True), match)] = poses
        hb(f"{sc.name} {frameset} {drift} {inp} m={match} deg={ev['deg_med']:.3f}/{ev['deg_max']:.2f} mm={ev['mm_med']:.1f} leak={ev['leak']:.3f} comp={ev['comp']:.3f} t={t_reg / 1000:.1f}s")
    for r in rows:
        r["render_ms"] = t_render
    return rows


ALL_IN = ["a", "b", "c", "d", "d2", "e", "f"]


# ------------------------------------------------------------------ jobs
def job_q1(spec):
    skey, V, drift, fs, inputs = spec
    ctx = Ctx(get_scene(skey))
    poses = {}
    rows = run_regs(ctx, V, 31 + sum(map(ord, skey)), drift, fs, inputs, keep_poses=poses, extra=dict(q="Q1", room=V["room"]))
    pickle.dump(poses, open(os.path.join(CACHE, f"poses_{skey}_{drift}_{fs}_{V['room']}_{V['albedo']}.pkl"), "wb"))
    return rows


def job_q1r(spec):
    skey, V, drift, fs, inputs, rep = spec
    ctx = Ctx(get_scene(skey))
    return run_regs(ctx, V, 31 + sum(map(ord, skey)), drift, fs, inputs, extra=dict(q="Q1", room=V["room"]), rep=rep)


def q1_jobs():
    jobs = []
    pat, plain = A.V_(albedo="patterned"), A.V_(albedo="plain")
    busy = A.V_(albedo="patterned", room="busy")
    for k in range(4):
        jobs.append((f"pile{k}", pat, "d03", "room", ALL_IN))
        jobs.append((f"pile{k}", pat, "d03", "obj", ALL_IN))
    for sk in ("cylinder", "sphere", "slab"):
        jobs.append((sk, pat, "d03", "obj", ALL_IN))
        jobs.append((sk, plain, "d03", "obj", ALL_IN))
        jobs.append((sk, pat, "d03", "room", ALL_IN))
    for k in range(3):
        jobs.append((f"pile{k}", busy, "d03", "room", ["b", "c", "d", "d2", "e", "f"]))
        jobs.append((f"pile{k}", pat, "d08", "room", ["a", "b", "c", "d2"]))
        jobs.append((f"pile{k}", pat, "d08", "obj", ["a", "b", "c", "d2"]))
    for k in range(2):
        jobs.append((f"pile{k}", plain, "d03", "room", ["a", "b", "c", "d2"]))
        jobs.append((f"pile{k}", plain, "d03", "obj", ["a", "b", "c", "d2"]))
    for sk in ("cylinder", "sphere", "slab"):
        jobs.append((sk, pat, "d08", "obj", ["a", "b", "c", "d2"]))
    return jobs


def job_q3(spec):
    skey, fs = spec
    ctx = Ctx(get_scene(skey))
    rows = []
    for exp_on in (False, True):
        V = A.V_(albedo="patterned", exposure=None if exp_on else 0.0, wb_step=None if exp_on else 0.0)
        for match in (False, True):
            ins = ["b", "c", "d2"] if True else []
            rows += run_regs(ctx, V, 31 + sum(map(ord, skey)), "d03", fs, ins if (exp_on or not match) else ins, match=match,
                             extra=dict(q="Q3", exposure_on=exp_on))
    return rows


def job_q5(spec):
    skey, sweep, val = spec[:3]
    rep = spec[3] if len(spec) > 3 else 0
    ctx = Ctx(get_scene(skey))
    kw, ins, match = {}, ["b", "c", "d2"], False
    if sweep == "contrast":
        kw = dict(contrast=val)
    elif sweep == "exposure":
        kw = dict(exposure=val, wb_step=0.012 * val / 0.3)
        ins = ["b", "c"]
    elif sweep == "irinvis":
        kw = dict(ir_invisible_share=val)
        ins = ["d", "d2"]
    elif sweep == "shadow":
        kw = dict(shadow=val)
        ins = ["b", "c"]
    V = A.V_(albedo="patterned", **kw)
    rows = run_regs(ctx, V, 31 + sum(map(ord, skey)), "d03", "obj", ins, extra=dict(q="Q5", sweep=sweep, val=val), rep=rep)
    if sweep == "exposure":
        rows += run_regs(ctx, V, 31 + sum(map(ord, skey)), "d03", "obj", ["b", "c"], match=True, extra=dict(q="Q5", sweep="exposure_matched", val=val), rep=rep)
    return rows


# ------------------------------------------------------------------ Q2
Q2_CASES = ["dark", "light", "hue_only", "dark_samehue", "strong_shadow", "low_card", "low_coin"]


def match_luma(c, target_l):
    c = np.asarray(c, float)
    return np.clip(c * target_l / luma(c), 0, 1)


def q2_V(case):
    tb = np.asarray(PALETTE["table"])
    if case == "dark":
        return A.V_(albedo="plain", obj_c1=(0.10, 0.20, 0.35), obj_c2=(0.10, 0.20, 0.35))
    if case == "light":
        return A.V_(albedo="plain", obj_c1=(0.92, 0.92, 0.80), obj_c2=(0.92, 0.92, 0.80))
    if case == "hue_only":
        c = match_luma((0.20, 0.66, 0.52), luma(tb))
        return A.V_(albedo="plain", obj_c1=c, obj_c2=c)
    if case == "dark_samehue":
        c = tb * 0.45
        return A.V_(albedo="plain", obj_c1=c, obj_c2=c)
    if case == "strong_shadow":
        return A.V_(albedo="plain", light="strong", obj_c1=(0.35, 0.55, 0.30), obj_c2=(0.35, 0.55, 0.30))
    if case == "low_card":
        return A.V_(albedo="plain", obj_c1=(0.75, 0.20, 0.20), obj_c2=(0.75, 0.20, 0.20))
    return A.V_(albedo="plain", obj_c1=(0.80, 0.70, 0.20), obj_c2=(0.80, 0.70, 0.20))


Q2_METHODS = ["depth", "grey", "colour", "colour+chroma", "ir"]


def outlines_for(ctx, name, method, pic, boxes):
    box = boxes[name]
    if method == "depth":
        t, sel = L.designate_with_mask(ctx.sc.cube[name]["depth"], rng=np.random.default_rng(1))
        return sel
    if method == "grey":
        return A.edge_outline(pic["rgb"], "grey", box)[0]
    if method == "colour":
        return A.edge_outline(pic["rgb"], "colour", box)[0]
    if method == "colour+chroma":
        return A.edge_outline(pic["rgb"], "colour", box, chroma_test=True)[0]
    if method == "ir":
        return A.edge_outline(pic["ir"], "ir", box)[0]


def job_q2(spec):
    skey, case = spec
    sc = get_scene(skey)
    ctx = Ctx(sc)
    V = q2_V(case)
    ims = A.render_set(sc, A.make_appearance(sc, V, 77), V, 78, frames=False, cube=True, roi=None, modes=("rgb", "ir"))
    cube_ims = ims["cube"]
    boxes = {n: A.roi_box(sc, n, ctx.cp[n], ctx.centre_tr) for n in sc.cube}
    rows = []
    n_f = 24
    for meth in Q2_METHODS:
        outs, sc_list = {}, []
        t = time.perf_counter()
        for name in sc.cube:
            o = outlines_for(ctx, name, meth, cube_ims[name], boxes)
            outs[name] = o
            if o is not None:
                sc_list.append(A.outline_scores(o, sc.cube[name]["truth"], boxes[name]))
            else:
                sc_list.append(dict(recall=0.0, precision=0.0, iou=0.0, px=int(sc.cube[name]["truth"].sum())))
        t_out = (time.perf_counter() - t) * 1000
        h = ctx.hull_from_outlines(outs)
        pose_true = sc.T_true
        mi = [L.m_uncut(d, P["uncut_max_m"]) for d in sc.depth]
        pts = {}
        for i in range(0, n_f, 2):
            m = L.m_hull(sc.depth[i], pose_true[i], h, P, clean=True)
            pts[i] = L.backproject(sc.depth[i], m)
        fused = L.fuse(pts, pose_true, list(pts), P)
        met = L.metrics(sc, fused, P)
        rows.append(dict(q="Q2", scene=skey, case=case, method=meth, recall=float(np.mean([s["recall"] for s in sc_list])),
                         precision=float(np.mean([s["precision"] for s in sc_list])), iou=float(np.mean([s["iou"] for s in sc_list])),
                         recall_min=float(np.min([s["recall"] for s in sc_list])), failed_views=h.failed_views, leak=met["leak"], comp=met["comp"],
                         outline_ms=t_out, designated=ctx.designated, truth_px=int(np.mean([s["px"] for s in sc_list]))))
    hb(f"Q2 {skey} {case} " + " ".join(f"{r['method']}:R{r['recall']:.2f}/P{r['precision']:.2f}" for r in rows))
    if skey == "pile0":                                                # keep pictures for the figure
        pickle.dump(dict(rgb=cube_ims["front"]["rgb"], ir=cube_ims["front"]["ir"], truth=sc.cube["front"]["truth"], box=boxes["front"],
                         outs={m: outlines_for(ctx, "front", m, cube_ims["front"], boxes) for m in Q2_METHODS}),
                    open(os.path.join(CACHE, f"q2fig_{case}.pkl"), "wb"))
    return rows


# ------------------------------------------------------------------ Q4 (re-uses the Q1 room-in poses)
def tex_model(ctx, poses, masks_in, ims_frames, hull, excl_labels=None, gain_norm=True):
    """Fused coloured model: every frame's cut points coloured by the frame's RGB, averaged per 3 mm voxel (Open3D voxel_down_sample). Returns (cloud, ms)."""
    sc = ctx.sc
    t = time.perf_counter()
    allp = []
    for i, d in enumerate(sc.depth):
        fm = ctx.final_mask(d, poses[i], hull)
        m = masks_in[i] & fm
        if excl_labels is not None:
            m = m & ((excl_labels[i] >> 2) == 0)
        p6 = A.cloud6(d, m, ims_frames[i]["rgb"])
        p6[:, :3] = L.to_world(p6[:, :3], poses[i])
        allp.append(p6)
    c = A._pcd_col(np.concatenate(allp), P["fuse_voxel_m"])
    return c, (time.perf_counter() - t) * 1000


def gt_colour_cloud(sc, ims_frames):
    allp = []
    for i in range(len(sc.depth)):
        m = sc.truth[i] & (sc.clean[i] > 0)
        p6 = A.cloud6(sc.clean[i], m, ims_frames[i]["clean_rgb"])
        p6[:, :3] = L.to_world(p6[:, :3], sc.T_true[i])
        allp.append(p6)
    return A._pcd_col(np.concatenate(allp), 0.003)


def tex_error(model, gt):
    """Mean abs RGB error of model points that lie within 5 mm of a GT point, vs the GT's clean (noise-free, gain-1) colour; model colours first rescaled by
    one global gain (median ratio) so a plain exposure offset is not counted as a texture error."""
    if len(model.points) == 0:
        return dict(mae=float("nan"), mae_raw=float("nan"), n=0)
    tree = o3d.geometry.KDTreeFlann(gt)
    mp, mc, gc = np.asarray(model.points), np.asarray(model.colors), np.asarray(gt.colors)
    idx = np.full(len(mp), -1)
    for i in range(len(mp)):
        k, ii, dd = tree.search_knn_vector_3d(mp[i], 1)
        if k and dd[0] < 0.005 ** 2:
            idx[i] = ii[0]
    ok = idx >= 0
    if ok.sum() < 20:
        return dict(mae=float("nan"), mae_raw=float("nan"), n=int(ok.sum()))
    a, b = mc[ok], gc[idx[ok]]
    g = float(np.median(b.mean(1) / np.maximum(a.mean(1), 1e-3)))
    return dict(mae=float(np.abs(np.clip(a * g, 0, 1) - b).mean()), mae_raw=float(np.abs(a - b).mean()), n=int(ok.sum()))


def job_q4(spec):
    k, Vkind = spec
    skey = f"pile{k}"
    sc = get_scene(skey)
    ctx = Ctx(sc)
    V = A.V_(albedo="patterned")
    vseed = 31 + sum(map(ord, skey))
    srf = A.make_appearance(sc, V, vseed)
    ims = A.render_set(sc, srf, V, vseed + 1, frames=True, cube=True, roi=None, modes=("rgb", "ir"))
    poses_all = pickle.load(open(os.path.join(CACHE, f"poses_{skey}_d03_room_plain_patterned.pkl"), "rb"))
    est = ctx.est("d03")
    masks = ctx.masks_in("room", est)
    gt = gt_colour_cloud(sc, ims["frames"])
    rows = []
    boxes = {n: A.roi_box(sc, n, ctx.cp[n], ctx.centre_tr) for n in sc.cube}
    pipes = dict(P_depth=("a", "depth"), P_grey=("c", "grey"), P_ir=("d2", "ir"), P_rgb=("b", "colour+chroma"))
    key0 = (skey, "d03", "room")
    for pname, (inp, omethod) in pipes.items():
        pk = [v for kk, v in poses_all.items() if kk[3] == inp and kk[5] is False][0]
        t = time.perf_counter()
        outs = {n: outlines_for(ctx, n, omethod, ims["cube"][n], boxes) for n in sc.cube}
        t_out = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        hull = ctx.hull_from_outlines(outs)
        t_hull = (time.perf_counter() - t) * 1000
        t = time.perf_counter()
        ev, pts = evaluate(ctx, pk, masks, hull=hull)
        t_cut = (time.perf_counter() - t) * 1000
        model, t_tex = tex_model(ctx, pk, masks, ims["frames"], hull)
        te = tex_error(model, gt)
        row = dict(q="Q4", scene=skey, pipeline=pname, input=inp, outline=omethod, outline_ms=t_out, hull_ms=t_hull, cut_fuse_ms=t_cut, tex_ms=t_tex,
                   tex=te, **ev)
        # one texture pose-refinement step (coloured-ICP polish of every frame's cut points against the coloured model)
        if pname != "P_depth":
            t = time.perf_counter()
            fmask = [masks[i] & ctx.final_mask(sc.depth[i], pk[i], hull) for i in range(24)]
            p6 = [A.cloud6(d, m, ims["frames"][i]["rgb"]) for i, (d, m) in enumerate(zip(sc.depth, fmask))]
            with A.ColourICP(match=True) as c:
                pcds = [A._pcd_col(p, P["reg_voxel_m"], True, P["reg_max_points"]) for p in p6]
                alive = [len(x.points) >= P["min_points"] for x in pcds]
                refined = L.polish(pcds, [np.array(x) for x in pk], alive, P, L.Timer())
            t_ref = (time.perf_counter() - t) * 1000
            ev2, _ = evaluate(ctx, refined, masks, hull=hull)
            model2, _ = tex_model(ctx, refined, masks, ims["frames"], hull)
            row["refined"] = dict(tex=tex_error(model2, gt), deg_med=ev2["deg_med"], deg_max=ev2["deg_max"], mm_med=ev2["mm_med"], comp=ev2["comp"],
                                  leak=ev2["leak"], ms=t_ref)
        rows.append(row)
        hb(f"Q4 {skey} {pname} deg={ev['deg_med']:.3f} leak={ev['leak']:.3f} comp={ev['comp']:.3f} tex={te['mae']:.4f}")
    # reference: true poses
    return rows


# ------------------------------------------------------------------ Q6 labels
def jpeg_roundtrip(rgb, q=90):
    bgr = (np.clip(rgb, 0, 1) * 255 + 0.5).astype(np.uint8)[..., ::-1]
    ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, q, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_420])
    dec = cv2.imdecode(buf, cv2.IMREAD_COLOR)[..., ::-1].astype(np.float32) / 255
    return dec, len(buf)


def label_scores(lab, truth_s, truth_h, truth_o, hitmask, box):
    u0, v0, u1, v1 = box
    sl = (slice(v0, v1), slice(u0, u1))
    cls = (lab >> 2)[sl]
    hm = hitmask[sl]
    res = {}
    for name, code, tr in (("S", 1, truth_s[sl]), ("H", 2, truth_h[sl]), ("O", 3, truth_o[sl])):
        pr = (cls == code) & hm
        tr = tr & hm
        tp = float((pr & tr).sum())
        res[name] = dict(recall=tp / max(1, tr.sum()), precision=tp / max(1, pr.sum()) if pr.sum() else float("nan"), n_true=int(tr.sum()), n_pred=int(pr.sum()))
    return res


def job_q6(spec):
    k, case = spec
    skey = k
    sc = get_scene(skey)
    ctx = Ctx(sc)
    out = dict(q="Q6", scene=skey, case=case)
    V = A.V_(albedo="patterned", spec=0.8, light="strong" if case == "strong" else "normal")
    vseed = 91 + sum(map(ord, skey))
    srf = A.make_appearance(sc, V, vseed)
    ims = A.render_set(sc, srf, V, vseed + 1, frames=True, cube=True, roi=None, modes=("rgb", "ir"))
    boxes = [A.roi_box(sc, "x", sc.T_true[i], ctx.centre_tr) for i in range(24)]
    # (a) cost
    f0 = ims["frames"][0]["rgb"]
    ts = []
    for _ in range(20):
        t = time.perf_counter()
        lab = A.label_map(f0, boxes[0])
        ts.append((time.perf_counter() - t) * 1000)
    out["label_ms"] = float(np.median(ts))
    ok_, png = cv2.imencode(".png", lab)
    out["label_png_bytes"] = len(png)
    # (b)+(d) accuracy raw vs jpeg
    acc_raw, acc_jpg = [], []
    for i in range(24):
        f = ims["frames"][i]
        rgb = f["rgb"]
        hit = sc.geo[i]["id"] >= 0
        t_o = (rgb.max(2) > 0.985) | (rgb.mean(2) < 0.035)
        acc_raw.append(label_scores(A.label_map(rgb, boxes[i]), f["truth_shadow"], f["truth_spec"], t_o, hit, boxes[i]))
        jp, nb = jpeg_roundtrip(rgb)
        acc_jpg.append(label_scores(A.label_map(jp, boxes[i]), f["truth_shadow"], f["truth_spec"], t_o, hit, boxes[i]))

    def agg(acc):
        o = {}
        for c in "SHO":
            o[c] = dict(recall=float(np.nanmedian([a[c]["recall"] for a in acc if a[c]["n_true"] > 20] or [np.nan])),
                        precision=float(np.nanmedian([a[c]["precision"] for a in acc if a[c]["n_pred"] > 20] or [np.nan])),
                        n_true=float(np.mean([a[c]["n_true"] for a in acc])))
        return o
    out["acc_raw"], out["acc_jpeg"] = agg(acc_raw), agg(acc_jpg)
    # (e) bytes
    f = ims["frames"][0]
    bgr = (np.clip(f["rgb"], 0, 1) * 255 + 0.5).astype(np.uint8)[..., ::-1]
    by = {}
    by["jpeg_q90_420_depth_res"] = len(cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, 90, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_420])[1])
    up = cv2.resize(f["rgb"], (1920, 1080), interpolation=cv2.INTER_CUBIC)
    up = np.clip(up + np.random.default_rng(3).normal(0, P["rgb_noise"] * 0.9, up.shape), 0, 1)           # sensor noise at 1080p (synthetic)
    bgr2 = (up * 255 + 0.5).astype(np.uint8)[..., ::-1]
    by["jpeg_q90_420_1080p_SYNTHETIC_upscaled_plus_noise"] = len(cv2.imencode(".jpg", bgr2, [cv2.IMWRITE_JPEG_QUALITY, 90, cv2.IMWRITE_JPEG_SAMPLING_FACTOR, cv2.IMWRITE_JPEG_SAMPLING_FACTOR_420])[1])
    by["depth_png_uint16"] = len(cv2.imencode(".png", sc.depth[0])[1])
    by["label_png"] = len(png)
    by["grey_png_8bit"] = len(cv2.imencode(".png", (A.luma_img(f["rgb"]) * 255 + 0.5).astype(np.uint8))[1])
    out["bytes"] = by
    # (c) exclusion tests
    est = ctx.est("d03")
    masks = ctx.masks_in("obj", est)
    ims_o = ims
    rows = []
    for excl in (None, "labels"):
        pts6 = []
        for i, (d, m) in enumerate(zip(sc.depth, masks)):
            mm = m
            if excl:
                mm = m & ((A.label_map(ims["frames"][i]["rgb"], boxes[i]) >> 2) == 0)
            pts6.append(A.cloud6(d, mm, ims["frames"][i]["rgb"]))
        tm = L.Timer()
        with A.ColourICP(match=True) as c:
            c.grey_mode = False
            poses = L.register(pts6, est, P, tm)
        ev, _ = evaluate(ctx, poses, masks)
        rows.append(dict(excl=excl, deg_med=ev["deg_med"], deg_max=ev["deg_max"], mm_med=ev["mm_med"], leak=ev["leak"], comp=ev["comp"]))
        hb(f"Q6 {skey} {case} reg excl={excl} deg={ev['deg_med']:.3f}/{ev['deg_max']:.2f}")
    out["reg"] = rows
    # outline step: colour edges without chroma test, with label suppression (S/H pixels dilated 1 px removed from the edge map) and the chroma-test version
    o_rows = []
    for name in sc.cube:
        pass
    vcube = ims["cube"]
    cboxes = {n: A.roi_box(sc, n, ctx.cp[n], ctx.centre_tr) for n in sc.cube}
    for meth in ("colour", "colour+labels", "colour+chroma"):
        sc_l = []
        for name in sc.cube:
            rgb = vcube[name]["rgb"]
            if meth == "colour+labels":
                lab = A.label_map(rgb, cboxes[name])
                bad = (((lab >> 2) == 1) | ((lab >> 2) == 2)).astype(np.uint8)
                rgb2 = rgb.copy()
                # replace S/H pixels by the lit-reference colour of the window before edge finding (suppresses their edges)
                u0, v0, u1, v1 = cboxes[name]
                ring = np.zeros((v1 - v0, u1 - u0), bool)
                ring[:6], ring[-6:], ring[:, :6], ring[:, -6:] = True, True, True, True
                ref = np.median(rgb[v0:v1, u0:u1][ring], 0)
                badd = cv2.dilate(bad, np.ones((3, 3), np.uint8)) > 0
                # only pixels that are table-coloured in the shadow case: S pixels; H pixels (on the object) are left alone but their edge is ignored by the threshold
                s_only = ((lab >> 2) == 1)
                rgb2[s_only] = ref
                o = A.edge_outline(rgb2, "colour", cboxes[name])[0]
            elif meth == "colour":
                o = A.edge_outline(rgb, "colour", cboxes[name])[0]
            else:
                o = A.edge_outline(rgb, "colour", cboxes[name], chroma_test=True)[0]
            sc_l.append(A.outline_scores(o, sc.cube[name]["truth"], cboxes[name]))
        o_rows.append(dict(method=meth, recall=float(np.mean([s["recall"] for s in sc_l])), precision=float(np.mean([s["precision"] for s in sc_l]))))
    out["outline"] = o_rows
    # texture averaging with / without S/H/O pixels
    poses_t = sc.T_true
    hull = ctx.hull()
    masks_room = ctx.masks_in("room", est)
    labs = [A.label_map(ims["frames"][i]["rgb"], boxes[i]) for i in range(24)]
    gt = gt_colour_cloud(sc, ims["frames"])
    t_rows = []
    for nm, ex in (("all pixels", None), ("S/H/O excluded", labs)):
        model, _ = tex_model(ctx, poses_t, masks_room, ims["frames"], hull, excl_labels=ex)
        te = tex_error(model, gt)
        t_rows.append(dict(texture=nm, mae=te["mae"], n=te["n"]))
    out["texture"] = t_rows
    return [out]


# ------------------------------------------------------------------ remap / timing
def job_timing():
    rng = np.random.default_rng(0)
    src = (rng.random((1080, 1920, 3)) * 255).astype(np.uint8)
    d = np.clip(rng.normal(900, 100, (424, 512)), 500, 1500).astype(np.float32)
    u, v = np.meshgrid(np.arange(512), np.arange(424))
    mx = (u * 3.75).astype(np.float32)
    my = (v * 2.55).astype(np.float32)
    ts = []
    for _ in range(30):
        t = time.perf_counter()
        cv2.remap(src, mx, my, cv2.INTER_LINEAR)
        ts.append((time.perf_counter() - t) * 1000)
    out = dict(remap_1080p_to_512x424_ms=float(np.median(ts)))
    R = np.eye(3, dtype=np.float32)
    ts = []
    for _ in range(30):
        t = time.perf_counter()
        z = d * 0.001
        X, Y = (u - 255.5) / 366.0 * z, (v - 211.5) / 366.0 * z
        P_ = np.stack([X, Y, z], -1) @ R.T + np.array([-0.052, 0, 0], np.float32)
        mu = (1081.0 * P_[..., 0] / P_[..., 2] + 959.5).astype(np.float32)
        mv = (1081.0 * P_[..., 1] / P_[..., 2] + 539.5).astype(np.float32)
        cv2.remap(src, mu, mv, cv2.INTER_LINEAR)
        ts.append((time.perf_counter() - t) * 1000)
    out["map_from_depth_plus_remap_ms"] = float(np.median(ts))
    ts = []
    img = (rng.random((424, 512, 3)) * 255).astype(np.uint8)
    for _ in range(30):
        t = time.perf_counter()
        cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
        ts.append((time.perf_counter() - t) * 1000)
    out["luma_ms_512x424"] = float(np.median(ts))
    ts = []
    for _ in range(30):
        t = time.perf_counter()
        cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
        ts.append((time.perf_counter() - t) * 1000)
    out["jpeg_encode_512x424_ms"] = float(np.median(ts))
    return out


# ------------------------------------------------------------------ driver
def pool_run(fn, jobs, name):
    res = []
    t0 = time.time()
    with mp.Pool(2) as pool:
        for i, r in enumerate(pool.imap_unordered(_safe(fn), jobs)):
            if r is not None:
                res += r
            hb(f"{name}: {i + 1}/{len(jobs)} jobs done ({time.time() - t0:.0f}s)")
    json.dump(res, open(os.path.join(RES, f"raw_{name}.json"), "w"), default=_js)
    return res


def _js(o):
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return str(o)


def _safe(fn):
    return _Safe(fn)


class _Safe:
    def __init__(self, fn):
        self.fn = fn

    def __call__(self, a):
        try:
            return self.fn(a)
        except Exception:
            traceback.print_exc()
            return None


def main():
    cmd = sys.argv[1]
    if cmd == "build":
        with mp.Pool(2) as pool:
            for i, _ in enumerate(pool.imap_unordered(_build_one, SCENE_KEYS)):
                hb(f"built {i + 1}/{len(SCENE_KEYS)}")
    elif cmd == "run":
        q = sys.argv[2]
        if q == "Q1":
            pool_run(job_q1, q1_jobs(), "Q1")
        elif q == "Q1b":              # the jobs of Q1 that failed on a picture-lookup bug the first time (drift 0.8, plain-albedo piles)
            pool_run(job_q1, [j for j in q1_jobs() if j[2] == "d08" or j[1]["albedo"] == "plain" and j[0].startswith("pile")], "Q1b")
        elif q == "Q2":
            jobs = [(f"pile{k}", c) for c in Q2_CASES[:5] for k in range(4)] + [("cylinder", c) for c in Q2_CASES[:5]]
            jobs += [("card", "low_card"), ("card", "low_coin"), ("coin", "low_coin"), ("coin", "low_card")]
            pool_run(job_q2, jobs, "Q2")
        elif q == "Q2b":              # cases that hit an array-truth-value bug the first time
            jobs = [(f"pile{k}", c) for c in ("hue_only", "dark_samehue") for k in range(4)] + [("cylinder", c) for c in ("hue_only", "dark_samehue")]
            pool_run(job_q2, jobs, "Q2b")
        elif q == "Q3":
            jobs = [(f"pile{k}", fs) for k in range(3) for fs in ("obj", "room")]
            pool_run(job_q3, jobs, "Q3")
        elif q == "Q4":
            pool_run(job_q4, [(k, 0) for k in range(4)], "Q4")
        elif q == "Q5":
            jobs = []
            for sk in ("cylinder", "sphere", "pile0"):
                jobs += [(sk, "contrast", v) for v in (1.0, 0.4, 0.15, 0.05)]
                jobs += [(sk, "exposure", v) for v in (0.0, 0.15, 0.3, 0.5)]
                jobs += [(sk, "irinvis", v) for v in (0.0, 0.3, 0.7, 1.0)]
                jobs += [(sk, "shadow", v) for v in (0.0, 0.5, 1.0)]
            pool_run(job_q5, jobs, "Q5")
        elif q == "Q5r":              # repeats 1 and 2 of the sweeps (different drift draw + texture seed)
            jobs = []
            for rep in (1, 2):
                for sk in ("cylinder", "sphere", "pile0"):
                    jobs += [(sk, "contrast", v, rep) for v in (1.0, 0.4, 0.15, 0.05)]
                    jobs += [(sk, "exposure", v, rep) for v in (0.0, 0.15, 0.3, 0.5)]
                    jobs += [(sk, "irinvis", v, rep) for v in (0.0, 0.3, 0.7, 1.0)]
                    jobs += [(sk, "shadow", v, rep) for v in (0.0, 0.5, 1.0)]
            pool_run(job_q5, jobs, "Q5r")
        elif q == "Q1r":              # repeats of the object-only symmetric-object runs (the single-draw results were erratic)
            jobs = [(sk, A.V_(albedo=alb), "d03", "obj", ALL_IN, rep) for rep in (1, 2) for sk in ("cylinder", "sphere", "slab") for alb in ("patterned", "plain")]
            pool_run(job_q1r, jobs, "Q1r")
        elif q == "Q6":
            jobs = [("pile0", "normal"), ("pile1", "normal"), ("pile2", "normal"), ("pile3", "strong"), ("cylinder", "strong")]
            pool_run(job_q6, jobs, "Q6")
        elif q == "T":
            r = job_timing()
            json.dump(r, open(os.path.join(RES, "raw_T.json"), "w"))
            print(r)
    elif cmd == "selftest":
        sc = get_scene("pile0")
        print(sc.name, len(sc.geo))


def _build_one(k):
    get_scene(k)
    return k


if __name__ == "__main__":
    main()
