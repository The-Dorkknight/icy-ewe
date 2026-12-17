# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Builds results/RESULTS_pipeline.md from results/_tables.json (written by pipeline_report.py report) + the hand-written text below.
ALL NUMBERS COME FROM MADE-UP DATA."""
import glob
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(os.path.dirname(HERE), "results")
T = json.load(open(os.path.join(RES, "_tables.json")))
X = T["_cross"]
V2 = T[""]


def extra_md():
    rows = ["| sensor | variant | n | m1 deg med | leak share med (worst) | completeness med (worst) |", "|---|---|---|---|---|---|"]
    for f in sorted(glob.glob(os.path.join(RES, "extra_nopolish*.json"))):
        name = os.path.basename(f)[len("extra_nopolish"):-5].strip("_") or "kinect_v2_hh"
        for v, d in json.load(open(f)).items():
            rows.append(f"| {name} | {v} | {d['n']} | {d['deg_med']:.3f} | {d['leak_med']:.3f} ({d['leak_worst']:.3f}) | {d['comp_med']:.3f} ({d['comp_worst']:.3f}) |")
    return "\n".join(rows)


def sensor_block(tag, title, ideas=("idea1", "idea2", "idea5")):
    t = T[tag]
    out = [f"### {title}", f"Objects: idea 1 n={t['n_A']}, ideas 2-5 n={t['n_B']}. Picture statistics (median over frames): object = {100 * t['room']['object_share_of_valid']:.1f}% of valid pixels, "
           f"{100 * t['room']['beyond_1m_share']:.0f}% of valid pixels are farther than 1 m, {100 * t['room']['valid_share']:.0f}% of pixels have depth.", ""]
    names = dict(idea1="Idea 1: registration on differently cut frames (default drift 0.3 deg + 3 mm per frame)", idea2="Idea 2: photo cube as a discriminator",
                 idea3="Idea 3: wrap pass", idea5="Idea 5: end-to-end pipelines (default drift)")
    for i in ideas:
        if t.get(i):
            out += [f"**{names[i]}**", "", t[i], ""]
    return "\n".join(out)


HEAD = open(os.path.join(HERE, "pipeline_text_head.md")).read()
TAIL = open(os.path.join(HERE, "pipeline_text_tail.md")).read()
body = HEAD
body = body.replace("{{CROSS_REG}}", X["reg"]).replace("{{CROSS_CUBE}}", X["cube"]).replace("{{CROSS_PIPES}}", X["pipes"])
body = body.replace("{{V2_IDEA1}}", V2["idea1"]).replace("{{V2_IDEA2}}", V2["idea2"]).replace("{{V2_IDEA3}}", V2["idea3"]).replace("{{V2_EXTRA}}", extra_md())
body = body.replace("{{V2_IDEA4}}", V2["idea4"]).replace("{{V2_IDEA5}}", V2["idea5"]).replace("{{V2_STAGES}}", V2["idea5_stages"]).replace("{{V2_IDEA6}}", V2["idea6"])
sens = "\n\n".join(sensor_block(tag, title, ideas) for tag, title, ideas in (
    ("_kinect_v1_hh", "Kinect v1, hand-held", ("idea1", "idea2", "idea5")),
    ("_realsense_sr305_hh", "RealSense SR305, hand-held", ("idea1", "idea2", "idea3", "idea5")),
    ("_realsense_d415_hh", "RealSense D415, hand-held", ("idea1", "idea2", "idea5")),
    ("_kinect_v2_tt", "Kinect v2, TURNTABLE (still camera, room static)", ("idea1", "idea2", "idea5")),
    ("_realsense_sr305_tt", "RealSense SR305, TURNTABLE", ("idea1", "idea2", "idea5"))))
sens += "\n\n### Noise sensitivity runs (idea 1 only, 2-3 objects each, hand-held)\n\n"
for tag, title in (("_realsense_sr305_a2_hh", "SR305 with sigma 2 mm Z^2"), ("_realsense_sr305_a8_hh", "SR305 with sigma 8 mm Z^2"), ("_realsense_d415_a10_hh", "D415 with sigma 10 mm Z^2")):
    sens += f"**{title}**\n\n{T[tag]['idea1']}\n\n"
body = body.replace("{{SENSOR_BLOCKS}}", sens)
open(os.path.join(RES, "RESULTS_pipeline.md"), "w").write(body + "\n" + TAIL)
print("written", len(body) + len(TAIL))
