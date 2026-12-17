# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Hand-held cut: today's per-picture 'nearest in the middle' against a designated, locked object.
MADE-UP DATA ONLY (tools/kinect_scene_sim.py, camera orbiting an object on a table). No Kinect was used.
Usage: python tools/lock_bench.py"""
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("SR305_SKIP_BOOTSTRAP", "1")
import kinect_scene_sim as S        # noqa: E402
import target_lock as TL            # noqa: E402

SCALE = 0.001
TABLE_TOP_Y = 0.35
CENTRE = np.array([0.0, TABLE_TOP_Y, 1.0])


def pose_matrix(R, t):
    T = np.identity(4)
    T[:3, :3], T[:3, 3] = R, t
    return T


def small_motion(rng, deg, mm):
    ax = rng.normal(size=3)
    ax /= np.linalg.norm(ax)
    a = np.deg2rad(deg) * rng.uniform(0.3, 1.0)
    Kx = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]])
    R = np.identity(3) + np.sin(a) * Kx + (1 - np.cos(a)) * (Kx @ Kx)
    return pose_matrix(R, rng.normal(size=3) * mm * 1e-3 / np.sqrt(3))


def score(kept_depth, truth, available):
    import cv2
    kept = kept_depth > 0
    inner = (cv2.erode(truth.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (available > 0)
    near_truth = cv2.dilate(truth.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    return (int((kept & inner).sum()) / max(1, int(inner.sum())), int((kept & ~near_truth).sum()), int(kept.sum()))


def run(n_objects=16, n_poses=9, drift=(0.0, 0.0), lost_share=0.0, seed=7, arc=70.0):
    import scantastic as app
    rng = np.random.default_rng(seed)
    K = S.intrinsics()
    res = {m: dict(recall=[], leak=[], kept=[], ms=[]) for m in ("old_isolate", "locked")}
    designated = refused = 0
    status = dict(tracked=0, refound=0, unsure=0)
    for _ in range(n_objects):
        parts = S.random_object(rng)
        radius = rng.uniform(0.65, 0.9)       # the Kinect v2 sees nothing closer than about 0.5 m
        height = rng.uniform(0.25, 0.40)

        def cam_at(az_deg):
            a = np.deg2rad(az_deg)
            pos = CENTRE + np.array([radius * np.sin(a), -height, -radius * np.cos(a)])
            return S.look_at(pos, CENTRE + np.array([0, -0.07, 0]))

        def shot(az):
            R, t = cam_at(az)
            d, tr = S.render(0.0, parts, rng=rng, cam=(R, t), center=CENTRE, turntable=False)
            return d, tr, pose_matrix(R, t)

        # aim and hold: six pictures from the first position
        hold = [shot(-arc / 2)[0] for _ in range(6)]
        hold = [app.remove_depth_edges(h, SCALE, width_px=2) for h in hold]
        target = TL.designate_from_frames(hold, SCALE, K)
        if target is None:
            refused += 1
            continue
        designated += 1
        lock = TL.TargetLock(target)
        T0inv = np.linalg.inv(shot(-arc / 2)[2])
        E = np.identity(4)
        for az in np.linspace(-arc / 2, arc / 2, n_poses):
            depth, truth, Tw = shot(az)
            depth = app.remove_depth_edges(depth, SCALE, width_px=2)
            if truth.sum() < 1000:                  # object out of view / hidden by furniture: not a test of the cut
                continue
            if drift[0] > 0:
                E = E @ small_motion(rng, *drift)
            pose = T0inv @ Tw @ E
            if rng.random() < lost_share:
                pose = None
            t = time.perf_counter()
            kept = app.isolate_subject(depth, SCALE)
            ms0 = (time.perf_counter() - t) * 1000
            t = time.perf_counter()
            kept2 = lock.cut(depth, SCALE, K, pose)
            ms1 = (time.perf_counter() - t) * 1000
            status[lock.status] += 1
            for name, k, ms in (("old_isolate", kept, ms0), ("locked", kept2, ms1)):
                rc, lk, kp = score(k, truth, depth)
                r = res[name]
                r["recall"].append(rc)
                r["leak"].append(lk)
                r["kept"].append(kp)
                r["ms"].append(ms)
    out = {m: dict(recall_med=float(np.median(r["recall"])), recall_worst=float(np.min(r["recall"])),
                   leak_med=float(np.median(r["leak"])), leak_worst=float(np.max(r["leak"])),
                   kept_med=float(np.median(r["kept"])), ms=float(np.median(r["ms"]))) for m, r in res.items() if r["recall"]}
    return out, designated, refused, status


def show(title, out, designated, refused, status):
    print(f"\n{title}   (designated {designated}, refused {refused}; frames {status})")
    print(f"{'method':14s} {'recall med':>10s} {'worst':>7s} {'leak med px':>12s} {'leak worst':>11s} {'kept med':>9s} {'ms':>6s}")
    for m, o in out.items():
        print(f"{m:14s} {o['recall_med']*100:9.1f}% {o['recall_worst']*100:6.1f}% {o['leak_med']:12.0f} {o['leak_worst']:11.0f} "
              f"{o['kept_med']:9.0f} {o['ms']:6.1f}")


if __name__ == "__main__":
    show("Exact camera poses", *run())
    show("Tracker drifting (0.3 deg + 3 mm per picture, made-up)", *run(drift=(0.3, 3.0)))
    show("Tracker drifting, 10% of pictures lost", *run(drift=(0.3, 3.0), lost_share=0.10))
    show("Bad tracker (0.8 deg + 8 mm per picture)", *run(drift=(0.8, 8.0)))
