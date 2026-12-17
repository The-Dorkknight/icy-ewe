# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Checkpoint check on a full orbit with deliberately spoiled frames. MADE-UP DATA ONLY (no Kinect).
Usage: python tools/checkpoint_bench.py"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("SR305_SKIP_BOOTSTRAP", "1")
import cv2                          # noqa: E402
import kinect_scene_sim as S        # noqa: E402
import lock_bench as LB             # noqa: E402
import checkpoint_check as CC       # noqa: E402

SCALE = 0.001
K = S.intrinsics()
N = 24
CHECK_IDX = [0, 6, 12, 18]                     # front, left, back, right
NAMES = {0: "front", 6: "left", 12: "back", 18: "right"}
VICTIMS = [2, 4, 8, 10, 14, 16, 20, 22]


def world(rng, drift=(0.2, 2.0)):
    parts = S.random_object(rng)
    radius, height = rng.uniform(0.7, 0.85), rng.uniform(0.28, 0.36)
    frames, truths, Tws = [], [], []
    for k in range(N):
        a = np.deg2rad(k * 360.0 / N)
        pos = LB.CENTRE + np.array([radius * np.sin(a), -height, -radius * np.cos(a)])
        R, t = S.look_at(pos, LB.CENTRE + np.array([0, -0.07, 0]))
        d, tr = S.render(0.0, parts, rng=rng, cam=(R, t), center=LB.CENTRE, turntable=False)
        frames.append(d); truths.append(tr); Tws.append(LB.pose_matrix(R, t))
    T0inv = np.linalg.inv(Tws[0])
    E = np.identity(4)
    est = []
    for k in range(N):
        E = E @ LB.small_motion(rng, *drift)
        est.append((T0inv @ Tws[k] @ E, E.copy()))
    return parts, radius, height, frames, truths, Tws, T0inv, est


def cut(depth, truth):
    m = cv2.dilate(truth.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    return np.where(m, depth, 0).astype(depth.dtype), m


def analyse(frames, truths, poses, n=N):
    import scantastic as app
    cutd = []
    masks = []
    for d, tr in zip(frames, truths):
        c, m = cut(app.remove_depth_edges(d, SCALE, width_px=2), tr)
        cutd.append(c); masks.append(m)
    pts = CC.frame_points(cutd, poses, SCALE, K)
    cps = [CC.Checkpoint(NAMES[i], frames[i], SCALE, K, poses[i], index=i) for i in CHECK_IDX]
    res = CC.blame(pts, cps)
    match = [CC.match_percent(pts, cp, masks[cp.index], exclude={(cp.index - 1) % n, (cp.index + 1) % n}) for cp in cps]
    return res, match


def run(n_objects=8, seed=5):
    rng = np.random.default_rng(seed)
    out = {k: dict(hit=[], false=[], reason=[], match=[], start=[]) for k in ("clean", "pose_jump", "step", "garbage", "moved")}
    for _ in range(n_objects):
        parts, radius, height, frames, truths, Tws, T0inv, est = world(rng)
        poses = [e[0] for e in est]
        res, match = analyse(frames, truths, poses)
        out["clean"]["false"].append(len(res["flagged"]))
        out["clean"].setdefault("step", []).append(res["step"] is not None)
        out["clean"]["match"].append(np.mean([m[0] for m in match]))
        for v in rng.choice(VICTIMS, 3, replace=False):
            v = int(v)
            # 1. one frame's pose jumps
            p = list(poses)
            p[v] = p[v] @ LB.small_motion(rng, 3.0, 25.0)
            res, match = analyse(frames, truths, p)
            fl = [i for i, _ in res["flagged"]]
            out["pose_jump"]["hit"].append(v in fl)
            out["pose_jump"]["false"].append(len([i for i in fl if i != v]))
            out["pose_jump"]["reason"].append(dict(res["flagged"]).get(v, "").split(":")[0].split(" ")[0] if v in fl else "missed")
            out["pose_jump"]["match"].append(np.mean([m[0] for m in match]))
            # 2. the pose jumps at v and stays jumped (every later frame carries the error)
            p = list(poses)
            J = LB.small_motion(rng, 3.0, 25.0)
            for k in range(v, N):
                p[k] = p[k] @ J
            res, match = analyse(frames, truths, p)
            st = res["step"]
            out["step"]["hit"].append(st is not None and abs(st[0] - v) <= 2)
            out["step"]["false"].append(0 if (st is not None and abs(st[0] - v) <= 2) else (1 if st is not None else 0))
            out["step"]["start"].append(None if st is None else st[0] - v)
            out["step"]["match"].append(np.mean([m[0] for m in match]))
            # 3. depth garbage: a hand in the way plus scrambled pixels
            fr = list(frames)
            g = fr[v].copy()
            h, w = g.shape
            g[h // 2 - 60:h // 2 + 60, w // 2 - 60:w // 2 + 60] = 350
            sel = rng.random(g.shape) < 0.15
            g[sel] = rng.integers(400, 1500, int(sel.sum()))
            fr[v] = g
            tr = list(truths)
            tr[v] = np.ones_like(truths[v]) & (np.abs(np.arange(w)[None, :] - w // 2) < 140) & (np.abs(np.arange(h)[:, None] - h // 2) < 120)
            res, match = analyse(fr, tr, poses)
            fl = [i for i, _ in res["flagged"]]
            out["garbage"]["hit"].append(v in fl)
            out["garbage"]["false"].append(len([i for i in fl if i != v]))
            out["garbage"]["reason"].append(dict(res["flagged"]).get(v, "").split(":")[0].split(" ")[0] if v in fl else "missed")
            # 4. the object was bumped (turned 15 degrees) while this frame was taken
            a = np.deg2rad(v * 360.0 / N)
            pos = LB.CENTRE + np.array([radius * np.sin(a), -height, -radius * np.cos(a)])
            R, t = S.look_at(pos, LB.CENTRE + np.array([0, -0.07, 0]))
            d, trm = S.render(15.0, parts, rng=rng, cam=(R, t), center=LB.CENTRE, turntable=False)
            fr = list(frames); tr = list(truths)
            fr[v], tr[v] = d, trm
            res, match = analyse(fr, tr, poses)
            fl = [i for i, _ in res["flagged"]]
            out["moved"]["hit"].append(v in fl)
            out["moved"]["false"].append(len([i for i in fl if i != v]))
            out["moved"]["reason"].append(dict(res["flagged"]).get(v, "").split(":")[0].split(" ")[0] if v in fl else "missed")
    return out


def show(out):
    def pct(x):
        return f"{100 * np.mean(x):.0f}%" if len(x) else "-"
    from collections import Counter
    print("Clean run (accumulated drift 0.2 deg + 2 mm a frame): frames wrongly named per run (median/max):",
          int(np.median(out['clean']['false'])), "/", max(out['clean']['false']),
          "  checkpoint match (median):", f"{np.median(out['clean']['match']):.0f}%",
          "  false 'step' alarms:", f"{sum(out['clean']['step'])} of {len(out['clean']['step'])} runs")
    for k, label in (("pose_jump", "one frame's pose jumped 3 deg + 25 mm"), ("step", "pose jumped at a frame and stayed jumped"),
                     ("garbage", "one frame's depth spoiled (hand + scrambled pixels)"), ("moved", "object bumped 15 deg during one frame")):
        o = out[k]
        line = f"{label:55s} named: {pct(o['hit']):>5s}   wrong names per run (mean): {np.mean(o['false']):.2f}"
        if o.get("reason"):
            line += f"   reasons: {dict(Counter(o['reason']))}"
        if k == "step":
            st = [s for s in o["start"] if s is not None]
            line += f"   found a step: {len(st)} of {len(o['start'])}; its frame minus the true one (median): {np.median(st) if st else '-'}"
        if o["match"]:
            line += f"   checkpoint match (median): {np.median(o['match']):.0f}%"
        print(line)


if __name__ == "__main__":
    show(run())
