# Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
# Licensed under the PolyForm Noncommercial License 1.0.0. No warranty. See LICENSE.md.
"""Every assumed number of tools/pipeline_sim.py. Value first, plausible range in the comment. ALL MADE UP."""
PARAMS = dict(
    # --- the made-up world ---
    seed=1000,                       # object k uses seed 1000+k
    n_objects=8,                     # 8-12 asked; cut to 8 to stay inside the compute budget
    n_frames=24,                     # scan frames, full 360 deg orbit (15 deg apart)
    orbit_radius_m=(0.65, 0.84),     # asked 0.65-0.9; capped at 0.84 because from 0.85 m the camera enters the made-up shelf box
    orbit_height_m=(0.37, 0.45),     # camera height above the table; below ~0.35 m the camera enters the made-up chair box at 240 deg
    top_height_m=0.85,               # top cube view: camera above the object
    min_range_mm=500,                # depth nearer than this is set to 0 (Kinect v2 minimum range; the simulator does not do this itself)
    # --- tracker errors ---
    drift_default=(0.3, 3.0),        # deg + mm per frame, accumulating (range 0.1-1.0 deg, 1-10 mm)
    drift_bad=(0.8, 8.0),            # the "bad tracker" level
    cube_pose_err=(0.5, 5.0),        # deg + mm, independent per cube view (range 0.2-5 deg, 2-50 mm)
    # --- cuts ---
    uncut_max_m=1.5,                 # (a) 'uncut' keeps everything closer than this
    sphere_radius_m=0.5,             # (e) table+object kept, far room removed (range 0.3-0.8)
    hull_cube_m=0.45,                # scaffold cube edge
    hull_res=96,                     # voxels per side (4.7 mm)
    hull_allow=1,                    # a voxel may be outside this many outlines
    hull_margin_m=0.015,             # hull grown by this before cutting (range 0.005-0.03)
    hull_clean=True,                 # TL._clean (drop specks, cut at depth steps) after the hull, as tools/scaffold_bench.py does
    outline_mode="fat6",             # default outlines: 6 px too fat + 2 px wobble (exact / thin4 / auto tested in idea 2)
    rough_voxel_m=0.003,             # thinning of the rough point model (speed only)
    rough_d_m=0.02,                  # discard scan points farther than this from the rough model (1, 2, 4 cm tested)
    # --- registration (real-ish) ---
    reg_voxel_m=0.006,               # ICP working voxel (app: 1.5-5 mm; coarser here for the i3 time budget)
    reg_max_points=20000,            # per frame, uniform thinning after voxelling (keeps one registration under ~20 s)
    icp_dist_m=(0.03, 0.012),        # coarse then fine correspondence distance (app: 15x / 3x voxel)
    icp_robust_k_m=0.006,            # Tukey kernel width for point-to-plane ICP (stand-in for the app's step checks; the app itself uses colour ICP)
    icp_gate_chain=(3.0, 0.03),      # an ICP step may move a frame at most this (deg, m) from the tracker's relative pose, else the tracker pose is used
    icp_gate_loop=(15.0, 0.15),      # same for loop-closure edges (their start is the accumulated chain; the app allows more the longer the chain)
    suspicious_factor=1.6,           # a loop closure whose ICP rmse is above this x the median chain rmse is refused (app: SUSPICIOUS_ERROR_FACTOR)
    min_fitness=0.25,                # ICP fitness below this: the edge falls back to the tracker's relative pose
    polish_fitness=0.5,              # polish pass accepted above this (app CONFIDENT_ICP_FITNESS = 0.6)
    min_points=60,                   # a frame with fewer points than this (after voxelling) is not registered
    loop_closure=True,
    # --- metrics ---
    fuse_voxel_m=0.003,
    leak_dist_m=0.01,                # a merged point farther than this from GT_surface = room
    comp_dist_m=0.005,               # a GT point with a merged point within this = complete
    # --- wrap ---
    wrap_margins_m=(0.01, 0.02, 0.03),
    plane_strip_m=0.008,             # first-pass model: drop points within this of the table plane
    cluster_eps_m=0.012,
    carve_tol_m=0.02,                # ray passed >2 cm in front of the surface
    carve_votes=2,                   # frames needed to call a voxel empty
    carve_voxel_m=0.005,
    # --- audit ---
    sabotage_pose=(3.0, 25.0),       # deg + mm
    idea4_objects=3,                 # objects used for the audit idea
    idea6_objects=2,                 # objects used for the sensitivity sweeps
    victims=(2, 4, 8, 10, 14, 16, 20, 22),
)

PARAMS["empty_frames"] = 10     # empty-scene pictures for background_ref (turntable mode)
PARAMS["SENSORS"] = {
    # ASSUMPTIONS are labelled. Kinect v2: the simulator's own model (sigma (0.6+0.7 z) mm times a corner factor up to 4, grazing dropouts);
    #   the corner factor and the z-linear sigma are time-of-flight-specific.
    # Kinect v1: Khoshelham & Elberink, Sensors 2012 (random error sigma ~ 1.4 mm * Z^2 [Z in m]; depth step 2 mm * Z^2 used);
    #   640x480, ~57x43 deg, 0.5-4 m (default mode 0.8 m min; near mode 0.5 m assumed here).
    # RealSense SR305: Intel SR30x datasheet: 640x480 depth, 69x54 deg, 0.2-1.5 m. Noise NOT published: ASSUMED 4 mm * Z^2 (2-8 tested).
    # RealSense D415: Intel D400 datasheet: native 1280x720, depth FOV 64x41 deg, RMS error <= 2% of Z up to 2 m (upper bound); stereo formula
    #   Z^2*subpixel/(f*baseline), baseline 55 mm, subpixel 0.08 -> ~1.4 mm*Z^2 at 1280 wide; ASSUMED 1.4 (range 1.4-10) mm*Z^2.
    #   Simulated at 640x360 (intrinsics scaled), min-Z 0.3 m at that size (ASSUMPTION; datasheet 0.45 m at 720p), range to 3 m.
    # Grazing dropouts, 0.3% random dropouts and edge 'flying pixels' are the simulator's (Kinect-v2-derived) for ALL sensors.
    "kinect_v2": dict(res=(512, 424), fov_deg=(70.0, 60.0), range_m=(0.5, 4.5), noise=dict(kind="native"),
                      orbit_radius_m=(0.65, 0.84), orbit_height_m=(0.37, 0.45), top_height_m=0.85, uncut_max_m=1.5),
    "kinect_v1": dict(res=(640, 480), fov_deg=(57.0, 43.0), range_m=(0.5, 4.0),
                      noise=dict(kind="quadratic", a_mm_per_m2=1.4, floor_mm=0.3, quant_mm_per_m2=2.0),
                      orbit_radius_m=(0.8, 1.1), orbit_height_m=(0.45, 0.6), top_height_m=1.1, uncut_max_m=2.0),
    "realsense_sr305": dict(res=(640, 480), fov_deg=(69.0, 54.0), range_m=(0.2, 1.5),
                            noise=dict(kind="quadratic", a_mm_per_m2=4.0, floor_mm=0.3),
                            orbit_radius_m=(0.35, 0.6), orbit_height_m=(0.2, 0.3), top_height_m=0.55, uncut_max_m=1.5),
    "realsense_d415": dict(res=(640, 360), fov_deg=(64.0, 41.0), range_m=(0.3, 3.0),
                           noise=dict(kind="quadratic", a_mm_per_m2=1.4, floor_mm=0.3),
                           orbit_radius_m=(0.5, 0.8), orbit_height_m=(0.3, 0.4), top_height_m=0.75, uncut_max_m=1.5),
}
import copy as _copy                                           # noqa: E402
for _name, _a in (("realsense_sr305_a2", ("realsense_sr305", 2.0)), ("realsense_sr305_a8", ("realsense_sr305", 8.0)),
                  ("realsense_d415_a10", ("realsense_d415", 10.0))):
    PARAMS["SENSORS"][_name] = _copy.deepcopy(PARAMS["SENSORS"][_a[0]])
    PARAMS["SENSORS"][_name]["noise"]["a_mm_per_m2"] = _a[1]       # sensitivity runs on the unpublished noise numbers
