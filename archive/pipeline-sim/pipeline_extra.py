# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Extra check (after idea 3): the wrap re-cut WITHOUT the polish pass (keep the room-in registered poses).
Usage: python tools/pipeline_extra.py SENSOR MODE   (reuses the cached scenes/registrations of that run). MADE-UP DATA ONLY."""
import json, os, sys, pickle
sensor, mode = sys.argv[1], sys.argv[2]
sys.argv = ["x", "test", sensor, mode, "8", "full"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np                       # noqa: E402
import pipeline_sim as PS                # noqa: E402
import pipeline_lib as L                 # noqa: E402
import pipeline_report as R              # noqa: E402

P, n = PS.P, PS.P["n_frames"]
lk = PS.light_kind()
oks = [r["k"] for r in pickle.load(open(os.path.join(PS.RES, f"phaseA{PS.TAG}.pkl"), "rb")) if r.get("ok")]
rows = []
for k in oks:
    ctx = PS.Ctx(k)
    rec, pts, light, mt1, fused1 = PS.pass1(ctx, lk, "d03")
    poses = rec["poses"]
    rows.append(dict(k=k, variant="pass1 hull", **mt1))
    model = L.first_model(fused1, ctx.target, P)
    for mg in (0.01, 0.02, 0.03):
        new = L.wrap_margin_points(light, poses, list(range(n)), model, mg)
        mt, _ = ctx.evaluate(poses, [new[i] for i in range(n)], range(n))
        rows.append(dict(k=k, variant=f"wrap {int(mg * 100)} cm, poses kept (no polish)", **mt))
    PS.L.hb(f"extra obj{k} done")
agg = {}
for r in rows:
    agg.setdefault(r["variant"], []).append(r)
out = {v: dict(n=len(w), deg_med=R.med([x["deg_med"] for x in w]), leak_med=R.med([x["leak"] for x in w]), leak_worst=R.worst([x["leak"] for x in w]),
               obj_mm=R.med([x["obj_mm"] for x in w]), comp_med=R.med([x["comp"] for x in w]), comp_worst=R.worst([x["comp"] for x in w], False)) for v, w in agg.items()}
json.dump(out, open(os.path.join(PS.RES, f"extra_nopolish{PS.TAG}.json"), "w"), indent=1)
print(json.dumps(out, indent=1))
