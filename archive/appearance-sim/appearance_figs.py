# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Figures for RESULTS_appearance.md, drawn with OpenCV (no matplotlib). ALL DATA IS MADE UP."""
import os, sys, json, pickle
os.environ["SR305_SKIP_BOOTSTRAP"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np, cv2
import appearance_lib as A
import appearance_sim as M

RES = M.RES
FONT = cv2.FONT_HERSHEY_SIMPLEX


def put(img, text, x, y, s=0.5, col=(255, 255, 255)):
    if col != (0, 0, 0):
        cv2.putText(img, text, (x, y), FONT, s, (0, 0, 0), 3, cv2.LINE_AA)
    cv2.putText(img, text, (x, y), FONT, s, col, 1, cv2.LINE_AA)


def to_bgr(x):
    if x.ndim == 2:
        x = np.repeat(x[..., None], 3, 2)
    return (np.clip(x, 0, 1) * 255).astype(np.uint8)[..., ::-1] if x.dtype != np.uint8 else x


def fig_triplet():
    sc = M.get_scene("pile0")
    rows = []
    for room in ("plain", "busy"):
        V = A.V_(albedo="patterned", room=room)
        srf = A.make_appearance(sc, V, 31 + sum(map(ord, "pile0")))
        f = A.render_set(sc, srf, V, 5, frames=True, cube=False, roi=None)["frames"]
        f0, f1 = f[0], f[8]
        pics = [("RGB", to_bgr(f0["rgb"])), ("grey (luma)", to_bgr(A.luma_img(f0["rgb"]))), ("IR amplitude (Kinect v2 style)", to_bgr(f0["ir"])),
                ("projector IR, emitter on", to_bgr(f0["pir"])), ("emitter off (x3 gain)", to_bgr(np.clip(f0["poff"] * 3, 0, 1)))]
        tiles = []
        for t, im in pics:
            im = im.copy()
            put(im, f"{room} room: {t}", 6, 18, 0.42)
            tiles.append(im)
        rows.append(np.concatenate(tiles, 1))
    # second row pair: another frame 120 deg later (texture sticks to the object, dots do not)
    f8 = f[8]
    tiles = []
    for t, im in (("RGB frame 8", to_bgr(f8["rgb"])), ("grey frame 8", to_bgr(A.luma_img(f8["rgb"]))), ("IR frame 8", to_bgr(f8["ir"])), ("projector IR frame 8", to_bgr(f8["pir"])),
                  ("emitter off frame 8", to_bgr(np.clip(f8["poff"] * 3, 0, 1)))):
        im = im.copy(); put(im, t, 6, 18, 0.42); tiles.append(im)
    rows.append(np.concatenate(tiles, 1))
    img = np.concatenate(rows, 0)
    cv2.imwrite(os.path.join(RES, "fig1_example_frames.png"), cv2.resize(img, None, fx=0.6, fy=0.6, interpolation=cv2.INTER_AREA))


def fig_outlines():
    rows = []
    for case in ("dark", "hue_only", "strong_shadow", "low_card"):
        p = os.path.join(M.CACHE, f"q2fig_{case}.pkl")
        if not os.path.exists(p):
            continue
        d = pickle.load(open(p, "rb"))
        u0, v0, u1, v1 = d["box"]
        tiles = []
        base = to_bgr(d["rgb"])[v0:v1, u0:u1]
        t = base.copy(); put(t, f"{case}: picture", 4, 14, 0.4); tiles.append(t)
        tr = d["truth"][v0:v1, u0:u1]
        for m in M.Q2_METHODS:
            o = d["outs"][m]
            im = base.copy()
            if o is not None:
                oo = o[v0:v1, u0:u1]
                im[oo & tr] = (0.5 * im[oo & tr] + 0.5 * np.array([0, 255, 0])).astype(np.uint8)      # hit = green
                im[oo & ~tr] = (0.4 * im[oo & ~tr] + 0.6 * np.array([0, 0, 255])).astype(np.uint8)     # false = red
                im[~oo & tr] = (0.4 * im[~oo & tr] + 0.6 * np.array([255, 0, 0])).astype(np.uint8)     # missed = blue
            put(im, m, 4, 14, 0.4)
            tiles.append(im)
        h = min(t.shape[0] for t in tiles)
        rows.append(np.concatenate([cv2.resize(t, (int(t.shape[1] * h / t.shape[0]), h)) for t in tiles], 1))
    w = max(r.shape[1] for r in rows)
    rows = [np.pad(r, ((0, 0), (0, w - r.shape[1]), (0, 0))) for r in rows]
    img = np.concatenate(rows, 0)
    put(img, "green = outline hits object, red = outline too big (shadow/table), blue = missed object", 4, img.shape[0] - 6, 0.4)
    cv2.imwrite(os.path.join(RES, "fig2_outlines.png"), img)


def bars(path, groups, series, title, ylabel, vals, log=False):
    """vals[g][s] = (value, worst). Simple grouped bar chart."""
    Wd, Hd = 1100, 520
    img = np.full((Hd, Wd, 3), 255, np.uint8)
    cols = [(120, 120, 120), (200, 90, 40), (60, 140, 60), (150, 60, 160), (40, 120, 220), (30, 30, 200), (0, 170, 200)]
    allv = [v[0] for g in vals for v in vals[g].values() if v is not None and np.isfinite(v[0])]
    top = max(allv) * 1.15 if allv else 1
    x0, y0, y1 = 60, 50, Hd - 110
    put(img, title, 10, 22, 0.55, (0, 0, 0)); put(img, ylabel, 10, 40, 0.4, (60, 60, 60))
    gw = (Wd - x0 - 20) / max(1, len(groups))
    bw = gw / (len(series) + 1)
    for gi, g in enumerate(groups):
        for si, s in enumerate(series):
            v = vals[g].get(s)
            if v is None:
                continue
            h = (y1 - y0) * min(1.0, v[0] / top)
            x = int(x0 + gi * gw + si * bw + bw * 0.3)
            cv2.rectangle(img, (x, int(y1 - h)), (x + int(bw * 0.8), y1), cols[si % len(cols)], -1)
            put(img, f"{v[0]:.2f}", x, int(y1 - h) - 4, 0.33, (0, 0, 0))
        put(img, g, int(x0 + gi * gw), y1 + 16 + 14 * (gi % 2), 0.38, (0, 0, 0))
    for si, s in enumerate(series):
        cv2.rectangle(img, (x0 + si * 150, Hd - 40), (x0 + si * 150 + 12, Hd - 28), cols[si % len(cols)], -1)
        put(img, {"a":"a depth","b":"b RGB","c":"c grey","d":"d IR raw","e":"e proj IR on","f":"f proj IR emitter-off"}.get(s, s), x0 + si * 150 + 16, Hd - 28, 0.38, (0, 0, 0))
    cv2.line(img, (x0, y1), (Wd - 10, y1), (0, 0, 0), 1)
    cv2.imwrite(path, img)


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "triplet":
        fig_triplet()
    elif what == "outlines":
        fig_outlines()
