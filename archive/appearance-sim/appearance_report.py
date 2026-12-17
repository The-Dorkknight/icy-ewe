# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Tables for RESULTS_appearance.md from results/raw_*.json. ALL DATA IS MADE UP."""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(os.path.dirname(HERE), "results")
NAMES = dict(a="(a) depth only", b="(b) RGB", c="(c) grey", d="(d) IR amp raw", d2="(d2) IR amp range-corrected", e="(e) proj. IR on", f="(f) proj. IR emitter-off")


def load(q):
    p = os.path.join(RES, f"raw_{q}.json")
    return json.load(open(p)) if os.path.exists(p) else []


def med(x):
    x = [v for v in x if v is not None and np.isfinite(v)]
    return float(np.median(x)) if x else float("nan")


def worst(x, hi=True):
    x = [v for v in x if v is not None and np.isfinite(v)]
    return (max(x) if hi else min(x)) if x else float("nan")


def md(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def sel(rows, **kw):
    return [r for r in rows if all((r.get(k) == v if not isinstance(v, dict) else all(r.get(k, {}).get(a) == b for a, b in v.items())) for k, v in kw.items())]


def reg_table(rows, inputs, label_fn=None):
    body = []
    for i in inputs:
        r = [x for x in rows if x["input"] == i]
        if not r:
            continue
        body.append([NAMES[i], len(r), f"{med([x['deg_med'] for x in r]):.3f} ({worst([x['deg_max'] for x in r]):.2f})",
                     f"{med([x['mm_med'] for x in r]):.1f} ({worst([x['mm_max'] for x in r]):.0f})",
                     f"{med([x['leak'] for x in r]):.3f} ({worst([x['leak'] for x in r]):.3f})",
                     f"{med([x['comp'] for x in r]):.3f} ({worst([x['comp'] for x in r], False):.3f})",
                     f"{med([x['reg_ms'] for x in r]) / 1000:.1f}", f"{sum(x.get('icp_fail', 0) for x in r)}"])
    return md(["registration input", "n", "m1 deg median (worst frame of worst object)", "m1 mm median (worst)", "m2 leak median (worst)", "m3 completeness median (worst)", "reg time s", "ICP errors"], body)


# ============================================================================ sections
def cell(r, key="deg_med", maxkey="deg_max", fmt="{:.2f}"):
    if not r:
        return "-"
    return (fmt + " (" + fmt + ")").format(med([x[key] for x in r]), worst([x[maxkey] for x in r]))


def q1_all():
    return load("Q1") + load("Q1b") + load("Q1r")


def sec_q1():
    R = q1_all()
    ins = ["a", "b", "c", "d", "d2", "e", "f"]
    piles = lambda fs, drift="d03", room="plain", alb="patterned": [r for r in R if r["scene"].startswith("pile") and r["frameset"] == fs and r["drift"] == drift and r["room"] == room and r["V"]["albedo"] == alb and r.get("rep", 0) == 0]
    out = {}
    out["piles_room"] = reg_table(piles("room"), ins)
    out["piles_obj"] = reg_table(piles("obj"), ins)
    busy = piles("room", room="busy")
    busy_a = [r for r in piles("room") if r["input"] == "a" and r["scene"] in {x["scene"] for x in busy}]
    out["busy_room"] = reg_table(busy_a + busy, ins)
    out["bad_room"] = reg_table(piles("room", "d08"), ["a", "b", "c", "d2"])
    out["bad_obj"] = reg_table(piles("obj", "d08"), ["a", "b", "c", "d2"])
    out["plain_room"] = reg_table(piles("room", alb="plain"), ["a", "b", "c", "d2"])
    out["plain_obj"] = reg_table(piles("obj", alb="plain"), ["a", "b", "c", "d2"])
    rows = []
    for sk in ("cylinder", "sphere", "slab"):
        for alb in ("patterned", "plain"):
            rr = [r for r in R if r["scene"] == sk and r["frameset"] == "obj" and r["drift"] == "d03" and r["V"]["albedo"] == alb]
            reps = len({r.get("rep", 0) for r in rr})
            rows.append([sk, alb, reps] + [cell([r for r in rr if r["input"] == i]) for i in ins])
    out["sym_obj"] = md(["object", "albedo", "draws"] + [NAMES[i] for i in ins], rows)
    rows = []
    for sk in ("cylinder", "sphere", "slab"):
        for alb in ("patterned", "plain"):
            rr = [r for r in R if r["scene"] == sk and r["frameset"] == "obj" and r["drift"] == "d03" and r["V"]["albedo"] == alb]
            for i in ins[1:]:
                pass
            bt = []
            for i in ins[1:]:
                n_b = n_t = 0
                for rep in {r.get("rep", 0) for r in rr}:
                    a = [r for r in rr if r["input"] == "a" and r.get("rep", 0) == rep]
                    x = [r for r in rr if r["input"] == i and r.get("rep", 0) == rep]
                    if a and x:
                        n_t += 1
                        n_b += x[0]["deg_med"] < a[0]["deg_med"]
                bt.append(f"{n_b}/{n_t}")
            rows.append([sk, alb] + bt)
    out["sym_beats"] = md(["object", "albedo"] + [NAMES[i] for i in ins[1:]], rows)
    rows = []
    for sk in ("cylinder", "sphere", "slab"):
        rr = [r for r in R if r["scene"] == sk and r["frameset"] == "room" and r["drift"] == "d03"]
        rows.append([sk] + [cell([r for r in rr if r["input"] == i]) for i in ins])
    out["sym_room"] = md(["object (patterned)"] + [NAMES[i] for i in ins], rows)
    rows = []
    for sk in ("cylinder", "sphere", "slab"):
        rr = [r for r in R if r["scene"] == sk and r["frameset"] == "obj" and r["drift"] == "d08"]
        rows.append([sk] + [cell([r for r in rr if r["input"] == i]) for i in ["a", "b", "c", "d2"]])
    out["sym_bad"] = md(["object (patterned)"] + [NAMES[i] for i in ["a", "b", "c", "d2"]], rows)
    return out


def sec_q2():
    R = load("Q2")
    rows = []
    cases = [("dark (blue-black on tan table)", "dark"), ("light", "light"), ("same brightness, different hue", "hue_only"), ("darker, same hue (chroma-test trap)", "dark_samehue"), ("strong cast shadow (low light)", "strong_shadow")]
    for lab, c in cases:
        for m in ["depth", "grey", "colour", "colour+chroma", "ir"]:
            r = [x for x in R if x["case"] == c and x["method"] == m and not x["scene"] in ("card", "coin")]
            if r:
                rows.append([lab if m == "depth" else "", m, len(r), f"{med([x['recall'] for x in r]):.2f}", f"{med([x['precision'] for x in r]):.2f}",
                             f"{med([x['leak'] for x in r]):.3f} ({worst([x['leak'] for x in r]):.3f})", f"{med([x['comp'] for x in r]):.3f} ({worst([x['comp'] for x in r], False):.3f})",
                             sum(x["failed_views"] for x in r)])
    t1 = md(["case", "outline from", "n", "recall (median)", "precision (median)", "hull leak med (worst)", "hull completeness med (worst)", "empty views (of 5 per object)"], rows)
    rows = []
    for sc in ("card", "coin"):
        for m in ["depth", "grey", "colour", "colour+chroma", "ir"]:
            r = [x for x in R if x["scene"] == sc and x["method"] == m and ((sc == "card" and x["case"] == "low_card") or (sc == "coin" and x["case"] == "low_coin"))]
            if r:
                x = r[0]
                rows.append([f"{sc} (3 mm / 4 mm tall)" if m == "depth" else "", m, f"{x['recall']:.2f}", f"{x['precision']:.2f}", f"{x['leak']:.3f}", f"{x['comp']:.3f}", x["failed_views"]])
    t2 = md(["object", "outline from", "recall", "precision", "hull leak", "hull completeness", "empty views"], rows)
    return t1, t2


def sec_q3():
    R = load("Q3")
    out = {}
    for fs in ("obj", "room"):
        rows = []
        for exp in (False, True):
            for m in (False, True):
                row = [("on (0.7-1.3 gain, WB drift)" if exp else "off"), "yes" if m else "no"]
                for i in ("b", "c", "d2"):
                    r = [x for x in R if x["frameset"] == fs and x["exposure_on"] == exp and x["match"] == m and x["input"] == i]
                    row.append(f"{med([x['deg_med'] for x in r]):.3f} ({worst([x['deg_max'] for x in r]):.2f}) / {med([x['mm_med'] for x in r]):.1f} mm")
                rows.append(row)
        out[fs] = md(["exposure/WB drift", "gain match", "RGB deg (worst) / mm", "grey deg (worst) / mm", "IR range-corrected deg (worst) / mm"], rows)
    return out


def sec_q4():
    R = load("Q4")
    rows = []
    for p, lab in (("P_depth", "P_depth: depth only"), ("P_grey", "P_grey: grey for registration + grey edges"), ("P_ir", "P_ir: IR (range-corrected) registration + IR edges"), ("P_rgb", "P_rgb: RGB registration + colour edges + chroma test")):
        r = [x for x in R if x["pipeline"] == p]
        rr = [x["refined"] for x in r if "refined" in x]
        rows.append([lab, len(r), f"{med([x['deg_med'] for x in r]):.3f} ({worst([x['deg_max'] for x in r]):.2f})", f"{med([x['leak'] for x in r]):.3f} ({worst([x['leak'] for x in r]):.3f})",
                     f"{med([x['comp'] for x in r]):.3f} ({worst([x['comp'] for x in r], False):.3f})", f"{med([x['tex']['mae'] for x in r]):.4f}",
                     (f"{med([x['tex']['mae'] for x in rr]):.4f}" if rr else "-"), (f"{med([x['deg_med'] for x in rr]):.3f}" if rr else "-")])
    t1 = md(["pipeline", "n", "m1 deg median (worst)", "m2 leak median (worst)", "m3 completeness median (worst)", "texture MAE", "texture MAE after 1 colour refine step", "m1 deg after refine"], rows)
    rows = []
    for p in ("P_depth", "P_grey", "P_ir", "P_rgb"):
        r = [x for x in R if x["pipeline"] == p]
        rr = [x["refined"]["ms"] for x in r if "refined" in x]
        reg_ms = med([x2["reg_ms"] for x2 in q1_all() if x2["frameset"] == "room" and x2["drift"] == "d03" and x2["room"] == "plain" and x2["V"]["albedo"] == "patterned" and x2["scene"].startswith("pile") and x2["input"] == r[0]["input"] and x2.get("rep", 0) == 0]) if r else float("nan")
        rows.append([p, f"{reg_ms:.0f}", f"{med([x['outline_ms'] for x in r]):.0f}", f"{med([x['hull_ms'] for x in r]):.0f}", f"{med([x['cut_fuse_ms'] for x in r]):.0f}", f"{med([x['tex_ms'] for x in r]):.0f}",
                     (f"{med(rr):.0f}" if rr else "-")])
    t2 = md(["pipeline", "registration (24 frames, room in) ms", "5 outlines ms", "hull build ms", "final cut + fuse + metrics (24 frames) ms", "colour model (24 frames) ms", "1 refine step ms"], rows)
    return t1, t2


def sec_q5():
    R = load("Q5") + load("Q5r")
    Q1 = q1_all()
    base = {}
    out = {}
    for sw, title in (("contrast", "pattern contrast"), ("exposure", "exposure range +-x (no match)"), ("exposure_matched", "exposure range +-x (gain match on)"), ("irinvis", "share of patterns invisible in IR"), ("shadow", "shadow strength")):
        vals = sorted({r["val"] for r in R if r["sweep"] == sw})
        ins = sorted({r["input"] for r in R if r["sweep"] == sw})
        rows = []
        for v in vals:
            row = [v]
            for i in ins:
                r = [x for x in R if x["sweep"] == sw and x["val"] == v and x["input"] == i]
                n_b = 0
                row.append(f"{med([x['deg_med'] for x in r]):.2f} ({worst([x['deg_max'] for x in r]):.1f})")
            rows.append(row)
        out[sw] = md([title] + [NAMES[i] for i in ins], rows)
    objs = {}
    for sk in ("cylinder", "sphere", "pile0"):
        r = [x for x in Q1 if x["scene"] == sk and x["frameset"] == "obj" and x["input"] == "a" and x["drift"] == "d03" and x["V"]["albedo"] == "patterned"]
        objs[sk] = med([x["deg_med"] for x in r])
    out["baseline"] = ", ".join(f"{k} {v:.2f}" for k, v in objs.items())
    out["n"] = len({(r["scene"], r.get("rep", 0)) for r in R})
    return out


def sec_q6():
    R = load("Q6")
    rows = []
    for r in R:
        a, j = r["acc_raw"], r["acc_jpeg"]
        rows.append([f"{r['scene']} ({r['case']})", f"{r['label_ms']:.1f}"] + [f"{a[c]['recall']:.2f} / {a[c]['precision']:.2f}" for c in "SHO"] + [f"{j[c]['recall']:.2f} / {j[c]['precision']:.2f}" for c in "SHO"])
    t_acc = md(["scene", "label ms/frame", "S raw rec/prec", "H raw", "O raw", "S after JPEG q90 4:2:0", "H after JPEG", "O after JPEG"], rows)
    rows = []
    for r in R:
        n0, n1 = r["reg"]
        rows.append([f"{r['scene']} ({r['case']})", f"{n0['deg_med']:.2f} ({n0['deg_max']:.2f})", f"{n1['deg_med']:.2f} ({n1['deg_max']:.2f})",
                     " / ".join(f"{o['precision']:.2f}" for o in r["outline"]), " / ".join(f"{o['recall']:.2f}" for o in r["outline"]),
                     f"{r['texture'][0]['mae']:.4f}", f"{r['texture'][1]['mae']:.4f}"])
    t_ex = md(["scene", "RGB coloured ICP object-only deg med (worst), no exclusion", "same, S/H/O excluded", "outline precision: colour / colour+labels / colour+chroma", "outline recall (same order)", "texture MAE all pixels", "texture MAE S/H/O excluded"], rows)
    by = R[0]["bytes"]
    t_by = md(["file", "bytes"], [[k, v] for k, v in by.items()])
    return t_acc, t_ex, t_by, R


def build_json():
    out = dict(note="ALL DATA IS MADE UP (ray-cast simulator). Tables are markdown strings; raw rows are in results/raw_*.json.", PARAMS=None)
    from appearance_params import PARAMS, PALETTE
    out["PARAMS"] = PARAMS
    out["PALETTE"] = PALETTE
    out["Q1"] = sec_q1()
    t1, t2 = sec_q2()
    out["Q2"] = dict(cases=t1, low=t2)
    out["Q3"] = sec_q3()
    t1, t2 = sec_q4()
    out["Q4"] = dict(quality=t1, time=t2)
    out["Q5"] = sec_q5()
    a, b, c, _ = sec_q6()
    out["Q6"] = dict(accuracy=a, exclusion=b, bytes=c)
    out["timing"] = json.load(open(os.path.join(RES, "raw_T.json")))
    out["raw"] = {q: load(q) for q in ("Q1", "Q1b", "Q1r", "Q2", "Q3", "Q4", "Q5", "Q5r", "Q6")}
    json.dump(out, open(os.path.join(RES, "appearance_results.json"), "w"), default=str)
    return out


def fig3():
    sys.path.insert(0, HERE)
    import appearance_figs as F
    R = q1_all()
    groups = ["piles room-in", "piles object-only", "busy room-in", "cylinder obj-only", "sphere obj-only", "slab obj-only"]
    ser = ["a", "b", "c", "d", "e", "f"]
    def v(rr, i):
        r = [x for x in rr if x["input"] == i]
        return (med([x["deg_med"] for x in r]), 0) if r else None
    vals = {}
    pl = lambda fs, room: [r for r in R if r["scene"].startswith("pile") and r["frameset"] == fs and r["drift"] == "d03" and r["room"] == room and r["V"]["albedo"] == "patterned" and r.get("rep", 0) == 0]
    vals["piles room-in"] = {i: v(pl("room", "plain"), i) for i in ser}
    vals["piles object-only"] = {i: v(pl("obj", "plain"), i) for i in ser}
    bu = pl("room", "busy")
    vals["busy room-in"] = {i: v(bu if i != "a" else [r for r in pl("room", "plain") if r["scene"] in {x["scene"] for x in bu}], i) for i in ser}
    for sk in ("cylinder", "sphere", "slab"):
        rr = [r for r in R if r["scene"] == sk and r["frameset"] == "obj" and r["drift"] == "d03" and r["V"]["albedo"] == "patterned"]
        vals[f"{sk} obj-only"] = {i: v(rr, i) for i in ser}
    F.bars(os.path.join(RES, "fig3_registration_by_input.png"), groups, [NAMES[i] for i in ser] if False else ser, "m1 pose error, median deg per input (a depth, b RGB, c grey, d IR raw, e projector IR on, f emitter-off). MADE-UP DATA", "degrees (lower is better); symmetric objects = median of 3 draws", vals)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "json":
        build_json()
    elif len(sys.argv) > 1 and sys.argv[1] == "fig3":
        fig3()
