# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Picture-cube scaffold against the cylinder lock and today's cut. MADE-UP DATA ONLY (no Kinect).
Usage: python tools/scaffold_bench.py"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("SR305_SKIP_BOOTSTRAP", "1")
import cv2                          # noqa: E402
import kinect_scene_sim as S        # noqa: E402
import lock_bench as LB             # noqa: E402
import scaffold as SC               # noqa: E402
import target_lock as TL            # noqa: E402

SCALE = 0.001
K = S.intrinsics()


def rough_outline(truth, rng, grow_px):
    """A person's rough paint: the true silhouette made fatter (grow_px > 0) or thinner (< 0), plus wobble."""
    m = truth.astype(np.uint8)
    if grow_px:
        k = np.ones((2 * abs(grow_px) + 1,) * 2, np.uint8)
        m = cv2.dilate(m, k) if grow_px > 0 else cv2.erode(m, k)
    # wobble: shift the outline a few pixels in a random direction
    dx, dy = rng.integers(-2, 3, 2)
    m = np.roll(np.roll(m, int(dx), 1), int(dy), 0)
    return m > 0


def run(n_objects=12, grow_px=6, views=("front", "left", "back", "right", "top"), view_pose_err=(0.4, 4.0),
        allow=1, margin=0.015, drift=(0.3, 3.0), seed=21):
    import scantastic as app
    rng = np.random.default_rng(seed)
    res = {m: dict(recall=[], leak=[], kept=[], true=[], ms=[]) for m in ("old_isolate", "cylinder", "scaffold", "both")}
    vols = []
    made = 0
    for _ in range(n_objects):
        parts = S.random_object(rng)
        radius, height = rng.uniform(0.65, 0.85), rng.uniform(0.25, 0.38)

        def cam(az, top=False):
            if top:
                pos = LB.CENTRE + np.array([0.0, -0.85, -0.12])
            else:
                a = np.deg2rad(az)
                pos = LB.CENTRE + np.array([radius * np.sin(a), -height, -radius * np.cos(a)])
            return S.look_at(pos, LB.CENTRE + np.array([0, -0.07, 0]))

        def shot(az, top=False):
            R, t = cam(az, top)
            d, tr = S.render(0.0, parts, rng=rng, cam=(R, t), center=LB.CENTRE, turntable=False)
            return d, tr, LB.pose_matrix(R, t)

        d0, _, Tw0 = shot(0)
        T0inv = np.linalg.inv(Tw0)
        hold = [app.remove_depth_edges(shot(0)[0], SCALE, width_px=2) for _ in range(6)]
        target = TL.designate_from_frames(hold, SCALE, K)
        if target is None:
            continue
        made += 1
        centre = target.centre + target.n * target.height_m / 2
        sc = SC.Scaffold(centre, size_m=max(0.35, 2 * max(target.radius_m, target.height_m) + 0.14))
        spec = dict(front=(0, False), left=(-90, False), back=(180, False), right=(90, False), top=(0, True))
        for name in views:
            az, top = spec[name]
            d, tr, Tw = shot(az, top)
            pose = T0inv @ Tw @ LB.small_motion(rng, *view_pose_err)          # the cube's own pose error
            sc.carve(rough_outline(tr, rng, grow_px), K, pose)
        vols.append(sc.volume_m3(allow=allow, margin_m=margin))
        lock = TL.TargetLock(target)
        E = np.identity(4)
        for az in np.linspace(-35, 35, 9):
            depth, truth, Tw = shot(az)
            depth = app.remove_depth_edges(depth, SCALE, width_px=2)
            if truth.sum() < 1000:
                continue
            E = E @ LB.small_motion(rng, *drift)
            pose = T0inv @ Tw @ E
            outs = {}
            t = time.perf_counter()
            outs["old_isolate"] = (app.isolate_subject(depth, SCALE), (time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            outs["cylinder"] = (lock.cut(depth, SCALE, K, pose), (time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            keep = sc.mask(depth, SCALE, K, pose, allow=allow, margin_m=margin)
            keep = TL._clean(keep, depth, SCALE)
            outs["scaffold"] = (np.where(keep, depth, 0).astype(depth.dtype), (time.perf_counter() - t) * 1000)
            t = time.perf_counter()
            wide = target.mask(depth, SCALE, K, pose, margin_m=0.08)       # a roomy cylinder, then the scaffold inside it
            both = TL._clean(keep & wide, depth, SCALE)
            outs["both"] = (np.where(both, depth, 0).astype(depth.dtype), (time.perf_counter() - t) * 1000 + outs["scaffold"][1])
            for name, (k, ms) in outs.items():
                rc, lk, kp = LB.score(k, truth, depth)
                r = res[name]
                r["recall"].append(rc); r["leak"].append(lk); r["kept"].append(kp)
                r["true"].append(int(truth.sum())); r["ms"].append(ms)
    out = {}
    for m, r in res.items():
        if r["recall"]:
            out[m] = dict(recall_med=float(np.median(r["recall"])), recall_worst=float(np.min(r["recall"])),
                          leak_med=float(np.median(r["leak"])), leak_worst=float(np.max(r["leak"])),
                          kept_ratio=float(np.median(np.array(r["kept"]) / np.maximum(1, r["true"]))),
                          ms=float(np.median(r["ms"])))
    return out, made, float(np.median(vols)) if vols else 0.0


def show(title, out, made, vol):
    print(f"\n{title}   ({made} objects; scaffold volume median {vol*1000:.2f} litre)")
    print(f"{'method':12s} {'recall med':>10s} {'worst':>7s} {'leak med px':>12s} {'leak worst':>11s} {'kept/object':>12s} {'ms':>6s}")
    for m, o in out.items():
        print(f"{m:12s} {o['recall_med']*100:9.1f}% {o['recall_worst']*100:6.1f}% {o['leak_med']:12.0f} {o['leak_worst']:11.0f} "
              f"{o['kept_ratio']:11.2f}x {o['ms']:6.1f}")


if __name__ == "__main__":
    show("5 pictures, outline 6 px too fat (generous paint)", *run())
    show("5 pictures, outline exact", *run(grow_px=0))
    show("5 pictures, outline exact, no disagreement allowed", *run(grow_px=0, allow=0))
    show("5 pictures, outline 4 px too thin (paint cuts into the object)", *run(grow_px=-4))
    show("5 pictures, outline 4 px too thin, no disagreement allowed", *run(grow_px=-4, allow=0))
    show("3 pictures only (front, left, top)", *run(views=("front", "left", "top")))
    show("2 pictures only (front, left)", *run(views=("front", "left")))
    show("5 pictures, outline 6 px too fat, cube poses badly off (2 deg + 20 mm)", *run(view_pose_err=(2.0, 20.0)))
    show("5 pictures, fat paint, bad scan tracker (0.8 deg + 8 mm a picture)", *run(drift=(0.8, 8.0)))
