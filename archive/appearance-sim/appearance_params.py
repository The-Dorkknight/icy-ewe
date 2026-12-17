# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Every assumed number of tools/appearance_sim.py (appearance = colour / grey / IR pictures). Value first, plausible range in the comment.
ALL DATA IS MADE UP (ray-cast simulator, no real camera, no real ink, no real room)."""
import numpy as np

PARAMS = dict(
    # ---- world / orbit (re-used from tools/pipeline_params.py, Kinect v2 profile)
    seed=1000, n_frames=24, orbit_radius_m=(0.65, 0.84), orbit_height_m=(0.37, 0.45), min_range_mm=500, range_max_m=4.5,
    drift_default=(0.3, 3.0), drift_bad=(0.8, 8.0), cube_pose_err=(0.5, 5.0),
    sym_orbit_radius_m=0.70, sym_orbit_height_m=0.40,        # orbit for the symmetric objects (they are small)
    # ---- light and colour camera
    light_pos_rel_base=(-0.40, -0.90, -0.25),   # room light position relative to the object base (y up is negative); height 0.9 m above the table. range: 0.5-1.5 m up
    light_pos_strong=(-0.55, -0.40, -0.25),     # "strong cast shadow" case: low light, long shadow
    ambient=0.40,                               # range 0.2-0.6
    diffuse=0.70,                               # range 0.4-1.0
    ambient_strong=0.20, diffuse_strong=1.0,
    shadow_strength=1.0,                        # share of the diffuse term removed inside the cast shadow (0 = no shadows, 1 = full). range 0-1
    light_colour=(1.0, 0.97, 0.90),             # slightly warm room light
    exposure_range=0.30,                        # per-frame auto-exposure gain U(1-x, 1+x): 0.7-1.3. range 0-0.5
    wb_step=0.012, wb_clip=0.06,                # white-balance drift: random walk of R and B gains, step sd and limit. range 0.005-0.03 / 0.03-0.1
    rgb_noise=0.012,                            # sensor noise sd (0-1 scale) at mid brightness, times sqrt(I)+0.3. range 0.005-0.03
    # ---- IR (Kinect v2 style: light at the camera)
    ir_ref=2.5,                                 # amplitude that maps to 1.0 after sqrt compression (albedo 1 at 1 m, face on)
    ir_noise=0.010,                             # sd on the compressed IR picture. range 0.005-0.03
    ir_invisible_share=0.30,                    # chance a pattern is absent in IR (some inks do not show). asked: 30 %. range 0-1
    ir_pattern_gain=(0.5, 1.0),                 # if visible in IR, its contrast is this share of the visible contrast
    ir_material_offset_sd=0.06,                 # per-surface IR albedo offset (IR reflectance != visible). range 0.02-0.15
    # ---- projector IR (D415 / Kinect v1 / SR305 style: fixed dot pattern, emitter offset from camera)
    proj_baseline_m=0.055,                      # D415 55 mm (datasheet); Kinect v1 75 mm; SR305 ~ 70 mm (ASSUMED)
    proj_dot_density=0.035, proj_dot_sigma_px=0.8, proj_bg=0.35,      # dots per pixel; dot blob size; IR level between dots (ASSUMED; range 0.15-0.6)
    ir_ambient=0.35,                            # emitter-off IR picture: ambient IR level relative to visible lighting. Indoor LED light has almost none; range 0.05-1.0
    ir_off_noise=0.020,                         # emitter-off pictures are noisier. range 0.01-0.05
    # ---- textures (contrast 1.0 = pattern colour differs from the base colour by the amounts in PALETTE)
    contrast=1.0,                               # range 0.02-1.0 (Q5 sweeps it)
    stripes_period_m=0.012, checker_m=0.018, text_blob_m=0.012, wood_period_m=0.030,
    # ---- registration (same as yesterday, plus the colour part)
    reg_voxel_m=0.006, reg_max_points=10000, icp_dist_m=(0.03, 0.012), icp_gate_chain=(3.0, 0.03), icp_gate_loop=(15.0, 0.15),
    suspicious_factor=1.6, min_fitness=0.25, polish_fitness=0.5, min_points=60, loop_closure=True, icp_robust_k_m=0.006,
    colour_lambda=0.968,                        # Open3D default weight of the geometric term in coloured ICP (the app uses the default)
    uncut_max_m=1.5,
    # ---- metrics (same as yesterday)
    fuse_voxel_m=0.003, leak_dist_m=0.01, comp_dist_m=0.005,
    hull_cube_m=0.45, hull_res=96, hull_allow=1, hull_margin_m=0.015, hull_clean=True, outline_mode="fat6",
    # ---- edges / outlines (Q2)
    edge_blur_px=1.0,                           # gaussian sigma before the gradient
    edge_thr_sd=4.0,                            # edge = gradient above this many robust sd of the ROI border's gradient (range 3-8)
    edge_thr_min=0.012,                         # floor on the threshold (picture scale 0-1)
    chroma_tol=0.018, chroma_tol_dark=0.010,    # table-like if |chromaticity - table chromaticity| below tol + dark/brightness (range 0.01-0.04)
    roi_half_m=0.26,                            # outline search window: this half-size around the object centre (hull cube half = 0.225)
    edge_close_px=1,                            # dilate edges by this before flood fill
    # ---- Q3..Q5 object counts etc. are in appearance_sim.py (CASES)
    colour_remap_test=dict(src=(1920, 1080), dst=(512, 424)),
)

PALETTE = dict(                                 # (R, G, B) 0-1 albedos. ALL ASSUMED
    table=(0.60, 0.48, 0.36), table_busy=(0.50, 0.36, 0.22), floor=(0.35, 0.33, 0.30), wall=(0.82, 0.80, 0.74),
    boxes=[(0.55, 0.55, 0.60), (0.30, 0.25, 0.20), (0.20, 0.20, 0.22), (0.65, 0.60, 0.50)],
    obj_a=[(0.25, 0.45, 0.70), (0.70, 0.30, 0.25), (0.35, 0.60, 0.30), (0.60, 0.45, 0.65)],        # base colours of an object's parts
    obj_b=[(0.85, 0.80, 0.30), (0.95, 0.95, 0.90), (0.90, 0.55, 0.20), (0.40, 0.80, 0.85)],        # pattern (alt) colours
)


def luma(c):
    c = np.asarray(c, float)
    return c[..., 0] * 0.299 + c[..., 1] * 0.587 + c[..., 2] * 0.114
