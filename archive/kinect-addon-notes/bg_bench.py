# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Compare ways of cutting the subject out of wide-view depth pictures. MADE-UP DATA ONLY
(tools/kinect_scene_sim.py): no Kinect was used. Usage: python tools/bg_bench.py [out.json]"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
os.environ.setdefault("SR305_SKIP_BOOTSTRAP", "1")
sys.argv = sys.argv[:1] + [a for a in sys.argv[1:] if not a.startswith("--")] if False else sys.argv
import kinect_scene_sim as S                     # noqa: E402
import background_ref as B                       # noqa: E402

SCALE = 0.001


def old_isolate(depth):
    import scantastic as app
    return app.isolate_subject(depth, SCALE)


def old_fixed(depth, ref_img):
    """The older turntable cut: within 8 mm of the empty scene (full resolution) is room, then isolate_subject."""
    import scantastic as app
    return app.remove_static(depth, SCALE, S.intrinsics(), background=ref_img)


def old_plane(depth):
    import scantastic as app
    plane = app._plane_from_depth(depth, SCALE, S.intrinsics())
    return app.remove_static(depth, SCALE, S.intrinsics(), plane=plane)


def score(kept_depth, truth, available):
    """recall over the subject's interior pixels that survive the app's own edge trimming (remove_depth_edges:
    silhouette pixels are mixed foreground/background readings), leak = kept pixels that are not subject at all."""
    import cv2
    kept = kept_depth > 0
    inner = (cv2.erode(truth.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0) & (available > 0)
    near_truth = cv2.dilate(truth.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
    recall = int((kept & inner).sum()) / max(1, int(inner.sum()))
    leak = int((kept & ~near_truth).sum())
    return recall, leak, int(kept.sum())


def run(n_objects=12, frames_per=3, yaw=0.0, noise_scale=1.0, seed=100, methods=None):
    rng = np.random.default_rng(seed)
    empty = S.empty_scene(20, seed=seed + 1, scale=noise_scale)
    ref_img = np.median(np.stack(empty).astype(np.float32), axis=0).astype(np.uint16)   # what the old code stores
    refs = {"low8_interp": B.BackgroundReference.from_frames(empty, SCALE, 8, "interp"),
            "low8_near": B.BackgroundReference.from_frames(empty, SCALE, 8, "near"),
            "low4_interp": B.BackgroundReference.from_frames(empty, SCALE, 4, "interp"),
            "low16_interp": B.BackgroundReference.from_frames(empty, SCALE, 16, "interp"),
            "full": B.BackgroundReference.from_frames(empty, SCALE, 1)}
    names = ["old_isolate", "old_plane", "old_fixed8mm"] + list(refs)
    out = {n: dict(recall=[], leak=[], kept=[], ms=[]) for n in names}
    stale = []
    flagged = []
    for _ in range(n_objects):
        parts = S.random_object(rng)
        for k in range(frames_per):
            angle = float(rng.uniform(0, 360))
            depth, truth = S.render(angle, parts, yaw_deg=yaw, rng=rng, scale=noise_scale)
            import scantastic as _app
            depth = _app.remove_depth_edges(depth, SCALE, width_px=2)      # as the app does before cutting out
            fns = {"old_isolate": lambda: old_isolate(depth), "old_plane": lambda: old_plane(depth),
                   "old_fixed8mm": lambda: old_fixed(depth, ref_img)}
            for n, r in refs.items():
                fns[n] = (lambda r=r: r.remove(depth, SCALE, near_m=0.4, far_m=4.5))
            for n in names:
                t = time.perf_counter()
                res = fns[n]()
                ms = (time.perf_counter() - t) * 1000
                rc, lk, kept = score(res, truth, depth)
                out[n]["recall"].append(rc)
                out[n]["leak"].append(lk)
                out[n]["kept"].append(kept)
                out[n]["ms"].append(ms)
            m = refs["low4_interp"].subject_mask(depth, SCALE, 0.4, 4.5)
            moved, share = refs["low4_interp"].room_moved(depth, SCALE, m)
            stale.append(share)
            flagged.append(bool(moved))
    summary = {}
    for n in names:
        o = out[n]
        summary[n] = dict(recall_median=float(np.median(o["recall"])), recall_worst=float(np.min(o["recall"])),
                          leak_median=float(np.median(o["leak"])), leak_worst=float(np.max(o["leak"])),
                          kept_median=float(np.median(o["kept"])), ms_median=float(np.median(o["ms"])))
    summary["_room_disagree_share_median"] = float(np.median(stale))
    summary["_room_moved_flag_rate"] = float(np.mean(flagged))
    return summary


def show(title, s):
    print(f"\n{title}")
    print(f"{'method':<14}{'recall med':>11}{'recall worst':>13}{'leak med px':>12}{'leak worst':>11}{'kept med px':>12}{'ms':>7}")
    for n, v in s.items():
        if n.startswith("_"):
            continue
        print(f"{n:<14}{v['recall_median']*100:>10.1f}%{v['recall_worst']*100:>12.1f}%{v['leak_median']:>12.0f}"
              f"{v['leak_worst']:>11.0f}{v['kept_median']:>12.0f}{v['ms_median']:>7.1f}")
    print("room pixels disagreeing with the reference (median share):", round(s["_room_disagree_share_median"], 4),
          "  'camera moved' warning raised on", f"{s['_room_moved_flag_rate']*100:.0f}% of pictures")


if __name__ == "__main__":
    results = {}
    results["normal"] = run()
    show("Still camera, noise as modelled (36 pictures of 12 made-up objects)", results["normal"])
    results["noisy_x2"] = run(noise_scale=2.0, seed=200)
    show("Still camera, noise twice the model", results["noisy_x2"])
    results["nudged_0.12deg"] = run(yaw=0.12, seed=300)
    show("Camera nudged 0.12 degrees (about 0.8 px) after the empty scene", results["nudged_0.12deg"])
    results["nudged_0.4deg"] = run(yaw=0.4, seed=400)
    show("Camera nudged 0.4 degrees (about 2.6 px) after the empty scene", results["nudged_0.4deg"])
    results["nudged_1deg"] = run(yaw=1.0, seed=500)
    show("Camera nudged 1.0 degree (about 6.4 px) after the empty scene", results["nudged_1deg"])
    results["nudged_2.5deg"] = run(yaw=2.5, seed=600)
    show("Camera nudged 2.5 degrees (about 16 px) after the empty scene", results["nudged_2.5deg"])
    if len(sys.argv) > 1:
        with open(sys.argv[1], "w") as f:
            json.dump(results, f, indent=1)
