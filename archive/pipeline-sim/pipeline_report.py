# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Aggregates results/phaseA.pkl / phaseB.pkl into tables (see pipeline_sim.py). ALL DATA MADE UP."""
import json
import os
import pickle
import sys
from collections import defaultdict

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(os.path.dirname(HERE), "results")


def med(x):
    x = [v for v in x if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return float(np.median(x)) if x else float("nan")


def worst(x, hi=True):
    x = [v for v in x if v is not None and not (isinstance(v, float) and np.isnan(v))]
    return (float(np.max(x)) if hi else float(np.min(x))) if x else float("nan")


def load(name):
    return [r for r in pickle.load(open(os.path.join(RES, name), "rb")) if r.get("ok")]


def phase_a_table(A):
    rows = defaultdict(list)
    for r in A:
        for w in r["rows"]:
            rows[(w["drift"], w["reg"], w["final"])].append(w)
    return rows


def pick_winner(A):
    score = defaultdict(list)
    for r in A:
        for w in r["rows"]:
            if w["final"] == "as_cut":
                score[w["reg"]].append(w["deg_med"] + w["mm_med"] / 13.0)
    ranked = sorted(score, key=lambda k: med(score[k]))
    return ranked, {k: med(v) for k, v in score.items()}



# ---------------------------------------------------------------- generic aggregation
def stage_total_ms(ms):
    return float(sum(v for k, v in ms.items() if not k.startswith("loop_")))


def fm(vals, nd=2, pct=False):
    """median (worst) text. worst = max for error-like, set by caller via tuples."""
    return f"{med(vals):.{nd}f}"


def cell(vals, nd=2, hi=True, pct=False):
    m, w = med(vals), worst(vals, hi)
    if pct:
        return f"{100 * m:.0f}% ({100 * w:.0f}%)"
    return f"{m:.{nd}f} ({w:.{nd}f})"


def idea1_md(tag, A, level_note=""):
    out = []
    rows = phase_a_table(A)
    drifts = sorted({k[0] for k in rows})
    names = dict(uncut="(a) uncut, room in (<= range limit)", isolate="(b) isolate_subject (today)", cyl="(c) cylinder lock",
                 hull="(d) scaffold hull (fat6 outlines)", sphere="(e) table+object, far room removed (r 0.5 m)", bg="(f) background_ref (empty scene)")
    for d in drifts:
        trk = [r["tracker_" + d] for r in A]
        out.append(f"\n**Tracker drift {'0.3 deg + 3 mm' if d == 'd03' else '0.8 deg + 8 mm'} per frame, {len(A)} objects.** Tracker poses with no registration: "
                   f"m1 median {med([t['deg_med'] for t in trk]):.2f} deg / {med([t['mm_med'] for t in trk]):.1f} mm, worst frame {worst([t['deg_max'] for t in trk]):.2f} deg / {worst([t['mm_max'] for t in trk]):.1f} mm.\n")
        out.append("| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |")
        out.append("|---|---|---|---|---|---|---|---|---|")
        for rk in ("uncut", "isolate", "bg", "cyl", "hull", "sphere"):
            if (d, rk, "as_cut") not in rows:
                continue
            base = rows[(d, rk, "as_cut")]
            best, bs = None, 9
            for fin in ("cyl", "hull", "hull&cyl"):
                w = rows[(d, rk, fin)]
                sc = med([x["leak"] for x in w]) + 1 - med([x["comp"] for x in w])
                if sc < bs:
                    best, bs = fin, sc
            w = rows[(d, rk, best)]
            out.append(f"| {names[rk]} | {cell([x['deg_med'] for x in base])[0:]} -> max {worst([x['deg_max'] for x in base]):.2f} | "
                       f"{med([x['mm_med'] for x in base]):.1f} (max {worst([x['mm_max'] for x in base]):.0f}) | {best} | {cell([x['leak'] for x in w], 3)} | "
                       f"{med([x['obj_mm'] for x in w]):.2f} | {cell([x['comp'] for x in w], 3, hi=False)} | "
                       f"{med([x['leak'] for x in base]):.2f} / {med([x['comp'] for x in base]):.2f} | {med([stage_total_ms(x['ms']) for x in base]) / 1000:.1f} |")
    return "\n".join(out)


def idea2_md(B):
    agg = defaultdict(list)
    info = defaultdict(list)
    for r in B:
        i2 = r.get("idea2")
        if not i2:
            continue
        for w in i2["rows"]:
            agg[w["method"]].append(w)
        for m, h in i2["hull_info"].items():
            info[m].append(h)
    out = ["| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |",
           "|---|---|---|---|---|---|---|---|---|"]
    for m, ws in agg.items():
        out.append(f"| {m} | {100 * med([w['pre']['recall_med'] for w in ws]):.1f}% / {100 * worst([w['pre']['recall_min'] for w in ws], False):.1f}% | "
                   f"{med([w['pre']['leak_med'] for w in ws]):.0f} / {worst([w['pre']['leak_max'] for w in ws]):.0f} | "
                   f"{100 * med([w['post']['recall_med'] for w in ws]):.1f}% / {100 * worst([w['post']['recall_min'] for w in ws], False):.1f}% | "
                   f"{med([w['post']['leak_med'] for w in ws]):.0f} / {worst([w['post']['leak_max'] for w in ws]):.0f} | "
                   f"{cell([w['leak'] for w in ws], 3)} | {med([w['obj_mm'] for w in ws]):.2f} | {cell([w['comp'] for w in ws], 3, hi=False)} | {med([w['cut_ms'] for w in ws]):.0f} |")
    out.append("")
    out.append("Hull build: " + "; ".join(f"{m}: median volume {med([h['volume_l'] for h in hs]):.2f} L, views with no outline {sum(h['failed_views'] for h in hs)} of {5 * len(hs)}, build {med([h['build_ms'] for h in hs]):.0f} ms"
                                          for m, hs in info.items()))
    return "\n".join(out), len(info and next(iter(agg.values())))


def idea3_md(B):
    agg = defaultdict(list)
    for r in B:
        i3 = r.get("idea3")
        if not i3:
            continue
        for w in i3["rows"]:
            agg[(w["drift"], w["mode"], w["margin"], w.get("pass_no", 1))].append(w)
    out = ["| drift | wrap | margin | pass | n | m1 deg med | leak share med (worst) | obj. err mm | completeness med (worst) | wrap ms | polish ms |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    for (d, mode, mg, p), ws in sorted(agg.items(), key=lambda kv: (kv[0][0], str(kv[0][1]), kv[0][2] or 0, kv[0][3])):
        out.append(f"| {d} | {mode} | {'' if mg is None else f'{mg * 100:.0f} cm'} | {p} | {len(ws)} | {med([w['deg_med'] for w in ws]):.2f} | {cell([w['leak'] for w in ws], 3)} | "
                   f"{med([w['obj_mm'] for w in ws]):.2f} | {cell([w['comp'] for w in ws], 3, hi=False)} | {med([w.get('wrap_ms', w.get('cut_ms', 0)) for w in ws]):.0f} | {med([w.get('polish_ms', 0) for w in ws]):.0f} |")
    return "\n".join(out)


def idea4_md(B):
    det, clean, eff = [], [], []
    for r in B:
        i4 = r.get("idea4")
        if i4:
            det += i4["detect"]; clean += i4["clean"]; eff += i4["effects"]
    if not det:
        return "(not run)"
    out = ["| sabotage | audit placed | cut used for the audit | cases | detected | wrong names per sabotaged run | wrong names per CLEAN run (mean / max) |", "|---|---|---|---|---|---|---|"]
    for sab in ("pose", "spoil"):
        for place in ("pre", "post"):
            for cut in ("truth", "cyl", "hull", "isolate"):
                ws = [d for d in det if d["sab"] == sab and d["place"] == place and d["cut"] == cut]
                cs = [c["flagged"] for c in clean if c["place"] == place and c["cut"] == cut]
                if ws:
                    out.append(f"| {sab} | {place} | {cut} | {len(ws)} | {100 * np.mean([w['hit'] for w in ws]):.0f}% | {np.mean([w['wrong'] for w in ws]):.2f} | {np.mean(cs):.2f} / {max(cs)} |")
    out.append("")
    out.append("Effect of dropping what the audit (hull cut) flagged. m1 over the frames kept; m2/m3 of the final hull-cut model. 'clean' = no sabotage:")
    out.append("")
    out.append("| sabotage | variant | cases | m1 deg med (worst) | m1 mm med | leak share med | completeness med (worst) | frames dropped (mean) |")
    out.append("|---|---|---|---|---|---|---|---|")
    for sab in ("pose", "spoil"):
        es = [e for e in eff if e["sab"] == sab]
        for var, lab in (("clean", "no sabotage (reference)"), ("none", "sabotaged, no audit"), ("post", "audit after registration, drop"), ("pre", "audit before registration, drop, re-register")):
            if es:
                nd = "" if var in ("clean", "none") else f"{np.mean([e['n_' + var] for e in es]):.1f}"
                out.append(f"| {sab} | {lab} | {len(es)} | {cell([e[var]['deg_med'] for e in es])} | {med([e[var]['mm_med'] for e in es]):.1f} | "
                           f"{med([e[var]['leak'] for e in es]):.3f} | {cell([e[var]['comp'] for e in es], 3, hi=False)} | {nd} |")
    return "\n".join(out)


def idea5_md(B, tag):
    agg = defaultdict(list)
    for r in B:
        i5 = r.get("idea5")
        if not i5:
            continue
        for w in i5["rows"]:
            agg[(w["drift"], w["pipe"])].append(w)
    out = ["| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for (d, p), ws in sorted(agg.items(), key=lambda kv: (kv[0][0], kv[0][1])):
        dr = np.mean([len(w.get("dropped", [])) for w in ws]) if any("dropped" in w for w in ws) else None
        out.append(f"| {d} | {p} | {len(ws)} | {cell([w['deg_med'] for w in ws])} | {med([w['mm_med'] for w in ws]):.1f} | {cell([w['leak'] for w in ws], 3)} | "
                   f"{med([w['obj_mm'] for w in ws]):.2f} | {cell([w['comp'] for w in ws], 3, hi=False)} | {med([stage_total_ms(w['ms']) for w in ws]) / 1000:.1f} | {'' if dr is None else f'{dr:.1f}'} |")
    return "\n".join(out)


def idea5_stage_md(B):
    """per-stage ms (median over objects) for the default-drift rows of the main pipelines"""
    agg = defaultdict(lambda: defaultdict(list))
    for r in B:
        i5 = r.get("idea5")
        if not i5:
            continue
        for w in i5["rows"]:
            if w["drift"] == "d03":
                for k, v in w["ms"].items():
                    if not k.startswith("loop_"):
                        agg[w["pipe"]][k].append(v)
    out = []
    for p, st in agg.items():
        out.append(f"- {p}: " + ", ".join(f"{k} {med(v):.0f}" for k, v in st.items()) + " ms")
    return "\n".join(out)


def idea6_md(B):
    agg = defaultdict(list)
    for r in B:
        i6 = r.get("idea6")
        if i6:
            for w in i6["rows"]:
                agg[(w["sweep"], str(w["value"]))].append(w)
    if not agg:
        return "(not run)"
    out = ["| sweep | value | n | leak share med (worst) | obj. err mm | completeness med (worst) | m1 deg med |", "|---|---|---|---|---|---|---|"]
    for (sw, v), ws in agg.items():
        out.append(f"| {sw} | {v} | {len(ws)} | {cell([w['leak'] for w in ws], 3)} | {med([w['obj_mm'] for w in ws]):.2f} | {cell([w['comp'] for w in ws], 3, hi=False)} | {med([w['deg_med'] for w in ws]):.2f} |")
    return "\n".join(out)


def room_stats(tag):
    """how much of the picture is object / room, per sensor (from the cached made-up scenes)."""
    import glob
    sys.path.insert(0, HERE)
    import pipeline_lib  # noqa: F401  (needed to unpickle Scene)
    d = os.path.join(RES, "cache" + tag)
    obj, valid, far, nobj = [], [], [], 0
    for f in sorted(glob.glob(os.path.join(d, "scene*.pkl"))):
        sc = pickle.load(open(f, "rb"))
        nobj += 1
        for k in range(0, len(sc.depth), 3):
            v = sc.depth[k] > 0
            valid.append(v.sum())
            obj.append((v & sc.truth[k]).sum())
            far.append(((sc.depth[k] > 1000)).sum())
    return dict(n_scenes=nobj, object_share_of_valid=float(np.median(np.array(obj) / np.maximum(1, valid))),
                valid_share=float(np.median(np.array(valid) / sc.depth[0].size)),
                beyond_1m_share=float(np.median(np.array(far) / np.maximum(1, valid))))


def bar_chart(path, title, groups, series, ylabel, vmax=None):
    import cv2
    Wd, Ht = 980, 460
    img = np.full((Ht, Wd, 3), 255, np.uint8)
    cols = [(180, 119, 31), (14, 127, 255), (44, 160, 44), (40, 39, 214), (189, 103, 148), (75, 86, 140)]
    vals = [v for g in groups.values() for v in g if v == v]
    vmax = vmax or (max(vals) * 1.15 if vals else 1)
    x0, y0, y1 = 70, 50, Ht - 110
    cv2.putText(img, title, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.putText(img, ylabel, (10, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (60, 60, 60), 1, cv2.LINE_AA)
    cv2.line(img, (x0, y0), (x0, y1), (0, 0, 0), 1)
    cv2.line(img, (x0, y1), (Wd - 10, y1), (0, 0, 0), 1)
    for t in range(5):
        yy = int(y1 - (y1 - y0) * t / 4)
        cv2.putText(img, f"{vmax * t / 4:.2f}", (8, yy + 4), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (60, 60, 60), 1, cv2.LINE_AA)
        cv2.line(img, (x0 - 3, yy), (x0, yy), (0, 0, 0), 1)
    gw = (Wd - x0 - 20) / max(1, len(groups))
    bw = gw * 0.8 / max(1, len(series))
    for gi, (g, vs) in enumerate(groups.items()):
        for si, v in enumerate(vs):
            if v != v:
                continue
            xa = int(x0 + gi * gw + gw * 0.1 + si * bw)
            ya = int(y1 - (y1 - y0) * min(v, vmax) / vmax)
            cv2.rectangle(img, (xa, ya), (int(xa + bw - 2), y1), cols[si % len(cols)], -1)
        cv2.putText(img, g[:16], (int(x0 + gi * gw), y1 + 18 + 14 * (gi % 2)), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1, cv2.LINE_AA)
    for si, s in enumerate(series):
        cv2.rectangle(img, (x0 + si * 200, Ht - 40), (x0 + si * 200 + 14, Ht - 26), cols[si % len(cols)], -1)
        cv2.putText(img, s, (x0 + si * 200 + 20, Ht - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (0, 0, 0), 1, cv2.LINE_AA)
    cv2.imwrite(path, img)

HAND = [("", "Kinect v2"), ("_kinect_v1_hh", "Kinect v1"), ("_realsense_sr305_hh", "RealSense SR305"), ("_realsense_d415_hh", "RealSense D415")]
TURN = [("_kinect_v2_tt", "Kinect v2 (turntable)"), ("_realsense_sr305_tt", "RealSense SR305 (turntable)")]


def cross_reg_md(groups):
    """idea 1 across sensors: m1 (default drift) per registration cut, plus time"""
    out = ["| sensor | n | tracker only | uncut (room in) | isolate_subject | cylinder | scaffold hull | background_ref | uncut reg time s | hull reg time s |", "|---|---|---|---|---|---|---|---|---|---|"]
    for tag, name in groups:
        p = os.path.join(RES, f"phaseA{tag}.pkl")
        if not os.path.exists(p):
            continue
        A = load(f"phaseA{tag}.pkl")
        rows = phase_a_table(A)
        cells = []
        for rk in ("uncut", "isolate", "cyl", "hull", "bg"):
            w = rows.get(("d03", rk, "as_cut"))
            cells.append("-" if not w else f"{med([x['deg_med'] for x in w]):.2f} / {worst([x['deg_max'] for x in w]):.1f}")
        t = lambda rk: (lambda w: f"{med([stage_total_ms(x['ms']) for x in w]) / 1000:.1f}" if w else "-")(rows.get(("d03", rk, "as_cut")))
        out.append(f"| {name} | {len(A)} | {med([r['tracker_d03']['deg_med'] for r in A]):.2f} / {worst([r['tracker_d03']['deg_max'] for r in A]):.1f} | " + " | ".join(cells) + f" | {t('uncut')} | {t('hull')} |")
    return "\n".join(out)


def value_of_cube_md(groups):
    """final cut after registering with the room in (hand-held) / on the background_ref cut (turntable): what does the cube add?"""
    out = ["| sensor | registered on | final cut | leak share med (worst) | completeness med (worst) | obj. err mm |", "|---|---|---|---|---|---|"]
    for tag, name in groups:
        p = os.path.join(RES, f"phaseA{tag}.pkl")
        if not os.path.exists(p):
            continue
        A = load(f"phaseA{tag}.pkl")
        rows = phase_a_table(A)
        rk = "bg" if tag.endswith("_tt") else "uncut"
        for fin, lab in (("cyl", "cylinder only (no cube)"), ("hull", "hull only (cube)"), ("hull&cyl", "hull AND cylinder (cube + designation)")):
            w = rows.get(("d03", rk, fin))
            if w:
                out.append(f"| {name} | {rk} | {lab} | {cell([x['leak'] for x in w], 3)} | {cell([x['comp'] for x in w], 3, hi=False)} | {med([x['obj_mm'] for x in w]):.2f} |")
    return "\n".join(out)


def cross_pipe_md(groups):
    names = ["P0 isolate_subject", "P1 cylinder", "P2 light reg + cube hull", "P4 = P3 + wrap 2cm", "P5a Matthew: cube rough -> discard -> reg -> hull",
             "P5b Matthew: ... -> wrap 2cm"]
    out = ["| sensor | pipeline | m1 deg med (worst) | leak share med (worst) | completeness med (worst) | total compute s |", "|---|---|---|---|---|---|"]
    for tag, name in groups:
        p = os.path.join(RES, f"phaseB{tag}.pkl")
        if not os.path.exists(p):
            continue
        B = load(f"phaseB{tag}.pkl")
        agg = defaultdict(list)
        for r in B:
            for w in (r.get("idea5") or {}).get("rows", []):
                if w["drift"] == "d03":
                    agg[w["pipe"]].append(w)
        for pn in names:
            ws = agg.get(pn)
            if ws:
                out.append(f"| {name} | {pn} | {cell([w['deg_med'] for w in ws])} | {cell([w['leak'] for w in ws], 3)} | {cell([w['comp'] for w in ws], 3, hi=False)} | {med([stage_total_ms(w['ms']) for w in ws]) / 1000:.1f} |")
    return "\n".join(out)


def make_figures():
    figs = []
    series = ["tracker only", "uncut (room in)", "isolate_subject", "cylinder", "scaffold hull"]
    groups = {}
    for tag, name in HAND + TURN:
        p = os.path.join(RES, f"phaseA{tag}.pkl")
        if not os.path.exists(p):
            continue
        A = load(f"phaseA{tag}.pkl")
        rows = phase_a_table(A)
        vals = [med([r["tracker_d03"]["deg_med"] for r in A])]
        for rk in ("uncut", "isolate", "cyl", "hull"):
            w = rows.get(("d03", rk, "as_cut"))
            vals.append(med([x["deg_med"] for x in w]) if w else float("nan"))
        groups[name] = vals
    f1 = os.path.join(RES, "fig1_registration_by_cut.png")
    bar_chart(f1, "Fig 1: pose error after registration (median deg, default drift) - made-up data", groups, series, "m1 median degrees (lower is better)", vmax=1.5)
    figs.append(f1)
    groups2 = {}
    for tag, name in HAND + TURN:
        p = os.path.join(RES, f"phaseB{tag}.pkl")
        if not os.path.exists(p):
            continue
        B = load(f"phaseB{tag}.pkl")
        agg = defaultdict(list)
        for r in B:
            for w in (r.get("idea5") or {}).get("rows", []):
                if w["drift"] == "d03":
                    agg[w["pipe"]].append(w)
        v = []
        for pn in ("P1 cylinder", "P2 light reg + cube hull", "P4 = P3 + wrap 2cm", "P5a Matthew: cube rough -> discard -> reg -> hull"):
            ws = agg.get(pn)
            v.append((med([w["leak"] for w in ws]) + 1 - med([w["comp"] for w in ws])) if ws else float("nan"))
        groups2[name] = v
    f2 = os.path.join(RES, "fig2_pipeline_error.png")
    bar_chart(f2, "Fig 2: model error = leak share + (1 - completeness), medians, default drift - made-up data", groups2,
              ["P1 cylinder", "P2 room-in reg + hull", "P4 + audit + wrap 2cm", "P5a Matthew's order"], "leak + missing (lower is better)", vmax=1.0)
    figs.append(f2)
    return figs


TAGS = [("", "kinect_v2", "hand-held"), ("_kinect_v1_hh", "kinect_v1", "hand-held"), ("_realsense_sr305_hh", "realsense_sr305", "hand-held"),
        ("_realsense_d415_hh", "realsense_d415", "hand-held"), ("_kinect_v2_tt", "kinect_v2", "turntable"),
        ("_realsense_sr305_tt", "realsense_sr305", "turntable"), ("_realsense_sr305_a2_hh", "realsense_sr305 sigma 2 mm Z^2", "hand-held"),
        ("_realsense_sr305_a8_hh", "realsense_sr305 sigma 8 mm Z^2", "hand-held"), ("_realsense_d415_a10_hh", "realsense_d415 sigma 10 mm Z^2", "hand-held")]


def _clean(o):
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, np.integer)):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    return o


def build_tables():
    out, raw = {}, {}
    for tag, sensor, mode in TAGS:
        pa, pb = os.path.join(RES, f"phaseA{tag}.pkl"), os.path.join(RES, f"phaseB{tag}.pkl")
        if not os.path.exists(pa):
            continue
        A = load(f"phaseA{tag}.pkl")
        B = load(f"phaseB{tag}.pkl") if os.path.exists(pb) else []
        t = dict(sensor=sensor, mode=mode, n_A=len(A), n_B=len(B), idea1=idea1_md(tag, A) if A else "")
        if B:
            t["idea2"], _ = idea2_md(B)
            t["idea3"] = idea3_md(B)
            t["idea4"] = idea4_md(B)
            t["idea5"] = idea5_md(B, tag)
            t["idea5_stages"] = idea5_stage_md(B)
            t["idea6"] = idea6_md(B)
        try:
            t["room"] = room_stats(tag)
        except Exception as e:                         # pragma: no cover
            t["room"] = str(e)
        out[tag] = t
        raw[tag] = dict(A=[dict(k=r["k"], rows=r["rows"], tracker_d03=r.get("tracker_d03"), tracker_d08=r.get("tracker_d08"), target=r.get("target"),
                                designate_ms=r.get("designate_ms")) for r in A],
                        B=[{k_: v for k_, v in r.items()} for r in B])
        wp = os.path.join(RES, f"winner{tag}.json")
        if os.path.exists(wp):
            t["winner"] = json.load(open(wp))
    return out, raw


def main():
    tabs, raw = build_tables()
    tabs["_cross"] = dict(reg=cross_reg_md(HAND + TURN), cube=value_of_cube_md(HAND + TURN), pipes=cross_pipe_md(HAND + TURN))
    make_figures()
    json.dump(_clean(dict(tables=tabs, raw=raw)), open(os.path.join(RES, "pipeline_results.json"), "w"))
    json.dump(_clean(tabs), open(os.path.join(RES, "_tables.json"), "w"), indent=1)
    print("tables for", list(tabs))


def write_winner(tag):
    A = load(f"phaseA{tag}.pkl")
    ranked, sc = pick_winner(A)
    light = [k for k in ranked if k in ("uncut", "isolate", "sphere", "bg")][0]
    json.dump(dict(light=light, ranked=ranked, score=sc, best_any=ranked[0]), open(os.path.join(RES, f"winner{tag}.json"), "w"))
    print("winner", tag, light, ranked, sc)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "report":
        main()
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[1] == "winner":
        write_winner(sys.argv[2] if sys.argv[2] != "-" else "")
        sys.exit(0)
    A = load("phaseA.pkl")
    write_winner("")
    ranked, sc = pick_winner(A)
    rows = phase_a_table(A)
    for d in ("d03", "d08"):
        print("drift", d, "tracker (no registration): deg med", med([r["tracker_" + d]["deg_med"] for r in A]),
              "mm med", med([r["tracker_" + d]["mm_med"] for r in A]))
        for rk in ("uncut", "isolate", "cyl", "hull", "sphere"):
            for fin in ("as_cut", "cyl", "hull", "hull&cyl"):
                w = rows[(d, rk, fin)]
                print(f"  {rk:8s} {fin:9s} n={len(w)} m1 deg {med([x['deg_med'] for x in w]):.2f} (worst max {worst([x['deg_max'] for x in w]):.2f}) "
                      f"mm {med([x['mm_med'] for x in w]):.1f} (worst {worst([x['mm_max'] for x in w]):.1f}) "
                      f"leak {med([x['leak'] for x in w]):.3f} (worst {worst([x['leak'] for x in w]):.3f}) "
                      f"err {med([x['obj_mm'] for x in w]):.2f} comp {med([x['comp'] for x in w]):.3f} (worst {worst([x['comp'] for x in w], False):.3f})")
