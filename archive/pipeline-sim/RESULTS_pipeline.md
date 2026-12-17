# Multipass pipeline research for Scantastic (any depth scanner): made-up-data results

*Scantastic add-on research. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0.*

**EVERY NUMBER IN THIS FILE COMES FROM MADE-UP DATA.** A ray-cast simulator (`tools/kinect_scene_sim.py`, wrapped in `tools/pipeline_lib.py` for other sensors) renders
a room, a table and a random pile of ellipsoids and boxes. **No real scanner was used. No real tracker, no colour pictures, no real hand painting.** The sensor profiles
below are literature numbers or labelled assumptions, not measurements of Matthew's devices.

## 1. Short answer to "is Matthew right about multipass?"

Matthew's idea: cheap roughing first (photo cube, discard superfluous), voxel wrap last, any intermediate steps. In the simulation:

1. **Partly right, and the order matters.** The cube pays as a *final* cutter and as a *cheap* roughing pass. It does **not** pay as the thing registration should run on, when the room is rigid with the object (hand-held).
2. **Hand-held, all four sensors: register with the room IN, cut later.** Median pose error after registration was the lowest for uncut frames on every sensor (0.03 deg Kinect v2, 0.15 v1, 0.07 SR305, 0.07 D415, against 0.40 deg for the tracker alone; today's `isolate_subject` cut 0.17-0.86 deg; the cylinder lock was fine in the median but had worst frames of 3.9-24 deg on all four). Opus's hypothesis holds *in this simulator*. The price is time: about 10-14 s against about 1.2 s for object-only registration (this 2-core machine, one thread per run). Two caveats: the simulated room is textureless planes (the real app also has colour and picture features), and with large noise (sigma 8-10 mm x Z^2 on SR305/D415) the order flips and the hull-cut registration wins (section 7).
3. **After registration, the best cut was the scaffold hull AND the designated cylinder together** (leak share 0.000, completeness 0.96-0.97 on all four sensors). Cylinder alone: completeness 0.89-0.94 (it throws away object parts that were hidden when it was designated from the front). Hull alone: completeness 0.99+ but 15-22% of the model is room (table near the base, inside the hull plus its margin).
4. **Matthew's exact order (cube -> rough point model -> discard -> register -> hull/wrap) was the cheapest good pipeline**: about 2 s total against 11-15 s, leak 0.04-0.06, completeness 0.95-0.99. It is more sensitive to tracker drift (at 0.8 deg + 8 mm per frame, Kinect v2: completeness 0.90, worst object 0.61, against 0.99 for room-in registration, because the rough model is compared with frames placed by drifted poses).
5. **The voxel wrap paid, but only in one form**: a margin around an object-only first model (plane stripped, largest cluster kept) cut the room share from 0.21 to 0.00-0.05 (1-2 cm margin) with no loss of completeness. A third pass added nothing. Free-space carving did nothing for the room (0.95 leak, 0.21 -> 0.21) because the room is real surface that every frame saw. The polish pass that I put after the wrap **made poses worse** (0.03 -> 0.3 deg); keeping the room-in poses and just re-cutting is better.
6. **The checkpoint audit did not pay** with a real cut: before registration it named 0-5 clean frames wrongly per run, depending on the cut; after registration it found 0% of pose jumps (registration had already removed them) and 0% of spoiled frames (the cut had already removed the spoil). Yesterday's 79%/100% were flattered by the truth-mask cut (section 5).
7. **Turntable (still camera, room static): the room-in finding reverses and `background_ref` is the right first stage** for the model. Uncut registration collapses (5.0 deg Kinect v2, 3.3 deg SR305, worse than the tracker's 0.39 deg), because the static room pulls the poses to "no motion". The `background_ref` cut gives a leak-free model (leak 0.000, completeness 0.96-0.998). One caveat: ICP on its object-only frames had worst frames of 9-18 deg on both sensors, while the cylinder and hull cuts registered cleanly (0.12-0.25 deg median, worst frame under 1 deg). So `background_ref` for the cut, the tracker's object frame for the cylinder or the hull for registration.
8. **FOV and working distance** change the *registration* story and the *amount of far room*, not the *final-model* story. See section 8.

Overall best simple pipeline found here (new, not in Opus's list): **register with the room in -> final cut = hull AND cylinder with the registered poses -> optional 1-2 cm wrap around the object-only first model, keeping the poses.**

## 2. What was run

| item | value |
|---|---|
| objects | seeds 1000+k. Kinect v2: idea 1 n=5 (3 of the first 8 objects could not be built in the first run, the camera orbit passed through the simulator's furniture; ideas 2, 3, 5 later run on all 8 with the furniture removed); idea 4 on 3 objects (6 sabotage cases per cell); idea 6 on 2 objects (so it is indicative only). Other sensors 4-5 objects (3 for the noise-sensitivity runs, 2 for D415 sigma 10) |
| frames | 24 scan frames, 360 deg orbit, plus the 5-view cube (front, left, back, right at orbit height, top 0.75-1.1 m above, offset 12 cm) |
| tracker | truth x accumulating `small_motion` drift, 0.3 deg + 3 mm per frame (default) and 0.8 deg + 8 mm (Kinect v2 only for the full set); cube views get independent 0.5 deg + 5 mm |
| compute | Final runs: about 48 min wall-clock on 2 worker processes (2 cores, 1 thread each), plus about 12 min of tests and debugging before. Per-stage times below are single-thread, this machine, **not measured on a 7th-gen i3** |
| ground truth | GT_surface = clean render of each scan view, truth mask, true pose, 3 mm voxels |
| metrics | m1 pose error vs truth (deg, camera-centre mm; frame 0 is the anchor); m2 leak share = merged 3 mm points farther than 1 cm from GT_surface, and "obj. err" = mean distance of the remaining (object) points; m3 completeness = share of GT points with a merged point within 5 mm; m4 time per stage |
| fusion | point merge at 3 mm (not the app's TSDF; TSDF was not simulated) |

Tables show medians over objects, with the worst case in brackets (max for errors and leaks, min for completeness). Completeness "worst 0.80" on Kinect v2 appears for *every* method including no cut at all: one object has surface the noisy sensor never sees (grazing dropouts), so 0.80 is a ceiling, not a method failure.

### Sensor profiles (PARAMS["SENSORS"])

| sensor | resolution | FOV (h x v) | range | noise model | camera distance | source / status |
|---|---|---|---|---|---|---|
| kinect_v2 (time of flight) | 512x424 | 70x60 deg | 0.5-4.5 m | simulator's own: sigma = (0.6+0.7 z) mm times a corner factor up to 4, grazing dropouts | 0.65-0.84 m (0.9 asked, but from 0.85 m the camera enters the simulator's shelf) | simulator constants; the corner factor is an ASSUMPTION of that simulator |
| kinect_v1 (structured light) | 640x480 | 57x43 deg | 0.5-4 m (near mode) | sigma = 1.4 mm x Z^2, step 2 mm x Z^2 | 0.8-1.1 m | Khoshelham and Elberink, Sensors 2012 (sigma and step); range from the Kinect spec, the 0.8 m default-mode minimum is NOT modelled |
| realsense_sr305 (coded light) | 640x480 | 69x54 deg | 0.2-1.5 m | sigma = 4 mm x Z^2 (2 and 8 tested) | 0.35-0.6 m | Intel SR30x datasheet for resolution, FOV and range. **Noise not published: ASSUMPTION** |
| realsense_d415 (active stereo) | 640x360 (scaled down from 1280x720) | 64x41 deg | 0.3-3 m | sigma = 1.4 mm x Z^2 (10 tested) | 0.5-0.8 m | Intel D400 datasheet (FOV, RMS <= 2% of Z up to 2 m as an upper bound); 1.4 mm x Z^2 from Z^2 x 0.08 px / (f x 55 mm). **Min-Z 0.3 m at 640x360 and the 1.4-10 range are ASSUMPTIONS** |

Grazing-angle dropouts, 0.3% random dropouts and edge "flying pixels" are the simulator's (Kinect-v2-derived) for all sensors. **Kinect-v2-specific parts of the noise model:** the z-linear sigma, the corner factor, and the tolerance floor inside `background_ref.model_sigma_m`. Other sensors replace only sigma and quantisation and the range limits; their real dropout patterns (for example stereo holes on untextured surfaces, coded-light multipath) are not modelled.

### Other assumptions (full list in `tools/pipeline_params.py`, value first, range in the comment)

| number | value | plausible range |
|---|---|---|
| drift per frame (default / bad) | 0.3 deg + 3 mm / 0.8 deg + 8 mm | 0.1-1.0 deg, 1-10 mm |
| cube pose error | 0.5 deg + 5 mm | 0.2-5 deg, 2-50 mm |
| outlines | 6 px too fat + up to 2 px wobble | exact to 20 px fat, 2-8 px thin |
| hull | cube 0.45 m, 96^3 voxels, one view may disagree, margin 1.5 cm, then `_clean` | margin 0-5 cm |
| cylinder | `target_lock` defaults (margin 4 cm) | |
| registration | point-to-plane ICP, Tukey kernel 6 mm, 6 mm voxels capped at 20,000 points a frame, 30/12 mm correspondence distances, chain + skip-2 + last/first loop closures + pose graph + 1 polish pass | app: colour ICP, 1.5-5 mm voxels, 2 polish passes |
| ICP step gate | chain 3 deg / 3 cm, loop 15 deg / 15 cm from the tracker's relative pose; loop closure refused above 1.6 x the median chain rmse | stands in for the app's step checks |
| wrap margins | 1, 2, 3 cm | |
| free-space carving | 2 cm in front of the surface, 2 votes, 5 mm voxels | |
| rough point model | cube views cut by the cylinder, 3 mm thinning, discard distance 1/2/4 cm | |
| sphere cut (e) | radius 0.5 m around the designated object | 0.3-0.8 m |

## 3. Idea 1: does cutting help or hurt registration (hand-held)?

### Across sensors (default drift; "m1 deg median / worst single frame")

| sensor | n | tracker only | uncut (room in) | isolate_subject | cylinder | scaffold hull | background_ref | uncut reg time s | hull reg time s |
|---|---|---|---|---|---|---|---|---|---|
| Kinect v2 | 5 | 0.40 / 1.4 | 0.03 / 0.1 | 0.52 / 5.4 | 0.25 / 4.5 | 0.20 / 1.6 | - | 11.1 | 1.1 |
| Kinect v1 | 5 | 0.40 / 1.4 | 0.15 / 1.1 | 0.86 / 7.6 | 0.39 / 3.9 | 0.17 / 0.7 | - | 12.6 | 1.4 |
| RealSense SR305 | 5 | 0.40 / 1.4 | 0.07 / 0.5 | 0.22 / 4.1 | 0.32 / 23.7 | 0.16 / 0.8 | - | 9.9 | 1.4 |
| RealSense D415 | 5 | 0.40 / 1.4 | 0.07 / 2.2 | 0.17 / 2.2 | 0.22 / 17.7 | 0.13 / 0.6 | - | 13.8 | 1.1 |
| Kinect v2 (turntable) | 4 | 0.39 / 1.1 | 5.00 / 14.2 | 0.53 / 9.7 | 0.15 / 0.7 | 0.14 / 1.0 | 0.28 / 16.6 | 26.7 | 0.9 |
| RealSense SR305 (turntable) | 4 | 0.39 / 1.1 | 3.30 / 14.1 | 0.19 / 8.5 | 0.12 / 0.6 | 0.25 / 0.9 | 0.49 / 17.7 | 24.7 | 1.5 |

Fig 1: `results/fig1_registration_by_cut.png` (the last two groups are the turntable runs; the uncut turntable bars run off the top).

### Kinect v2 in detail, both drift levels ("registered on" gives m1; the other columns apply the best final cut, chosen by leak + (1 - completeness))


**Tracker drift 0.3 deg + 3 mm per frame, 5 objects.** Tracker poses with no registration: m1 median 0.40 deg / 9.8 mm, worst frame 1.44 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.03 (0.04) -> max 0.10 | 0.9 (max 12) | hull&cyl | 0.000 (0.136) | 1.57 | 0.961 (0.774) | 0.95 / 0.99 | 11.1 |
| (b) isolate_subject (today) | 0.52 (2.10) -> max 5.38 | 9.0 (max 69) | cyl | 0.073 (1.000) | 2.12 | 0.756 (0.000) | 0.93 / 0.80 | 13.4 |
| (c) cylinder lock | 0.25 (0.40) -> max 4.46 | 3.2 (max 56) | hull | 0.000 (0.090) | 1.57 | 0.886 (0.782) | 0.00 / 0.89 | 1.1 |
| (d) scaffold hull (fat6 outlines) | 0.20 (0.80) -> max 1.56 | 2.5 (max 21) | hull&cyl | 0.000 (0.000) | 1.57 | 0.962 (0.883) | 0.21 / 0.99 | 1.1 |
| (e) table+object, far room removed (r 0.5 m) | 1.70 (4.83) -> max 8.06 | 31.2 (max 105) | cyl | 0.006 (0.245) | 2.82 | 0.828 (0.597) | 0.91 / 0.86 | 11.3 |

**Tracker drift 0.8 deg + 8 mm per frame, 5 objects.** Tracker poses with no registration: m1 median 1.58 deg / 26.3 mm, worst frame 3.62 deg / 46.3 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.03 (0.27) -> max 1.02 | 0.9 (max 38) | hull&cyl | 0.000 (0.398) | 1.57 | 0.961 (0.636) | 0.96 / 0.99 | 10.9 |
| (b) isolate_subject (today) | 1.59 (1.90) -> max 5.38 | 18.2 (max 69) | cyl | 0.009 (0.991) | 2.98 | 0.695 (0.000) | 0.93 / 0.75 | 9.9 |
| (c) cylinder lock | 0.37 (1.36) -> max 8.34 | 2.9 (max 106) | hull&cyl | 0.000 (0.481) | 1.54 | 0.903 (0.501) | 0.43 / 0.90 | 1.1 |
| (d) scaffold hull (fat6 outlines) | 0.19 (0.27) -> max 0.95 | 2.3 (max 15) | hull&cyl | 0.000 (0.000) | 1.56 | 0.962 (0.883) | 0.29 / 0.99 | 1.2 |
| (e) table+object, far room removed (r 0.5 m) | 0.62 (4.80) -> max 11.91 | 6.8 (max 145) | hull&cyl | 0.000 (0.425) | 1.54 | 0.881 (0.670) | 0.91 / 0.98 | 13.4 |

Reading it:
- **Room in wins registration** at both drift levels and on every sensor; at 0.8 deg + 8 mm per frame it stays at 0.03 deg while the tracker alone is 1.6 deg. Cut registrations remove most but not all drift (hull 0.19, cylinder 0.37, isolate 1.59 deg).
- **Why (my reading, not separately tested)**: in hand-held mode the walls and floor are rigid with the object, so they pin rotation tightly (0.03-0.15 deg). The table plane alone does the opposite: the (e) cut "table + object, far room removed" (sphere) was the worst on Kinect v2 (1.7 deg median, 31 mm), because a textureless plane lets ICP slide along it and the small object is the only in-plane constraint. So it is the *far* structure (walls, corners) that helps, not "any room".
- **Today's `isolate_subject` is not a good registration cut**: its window follows the camera, so the table it keeps differs between neighbouring frames (0.5-0.9 deg on Kinect v2/v1) and on some objects it picked the wrong surface (completeness 0.000 in the worst Kinect v2 case; I did not look into why).
- **Cylinder lock**: median fine, but worst frames 3.9-24 deg on all four sensors. It is designated from the front; in the one case I inspected it cut the back views down to about 1,000 pixels (from 4,000-5,000), probably because the front view underestimates the object's depth, and ICP then mis-registered them.
- **Cost**: room-in registration is about 10x slower than hull or cylinder (10-14 s against 1.1-1.4 s for 24 frames).
- Best final cut for room-in frames: hull AND cylinder.

### What does the cube add after registration?

| sensor | registered on | final cut | leak share med (worst) | completeness med (worst) | obj. err mm |
|---|---|---|---|---|---|
| Kinect v2 | uncut | cylinder only (no cube) | 0.000 (0.000) | 0.897 (0.754) | 1.57 |
| Kinect v2 | uncut | hull only (cube) | 0.208 (0.296) | 0.988 (0.804) | 1.82 |
| Kinect v2 | uncut | hull AND cylinder (cube + designation) | 0.000 (0.136) | 0.961 (0.774) | 1.57 |
| Kinect v1 | uncut | cylinder only (no cube) | 0.000 (0.000) | 0.940 (0.797) | 1.94 |
| Kinect v1 | uncut | hull only (cube) | 0.155 (0.173) | 0.996 (0.992) | 2.07 |
| Kinect v1 | uncut | hull AND cylinder (cube + designation) | 0.000 (0.000) | 0.967 (0.953) | 1.94 |
| RealSense SR305 | uncut | cylinder only (no cube) | 0.000 (0.000) | 0.892 (0.774) | 1.50 |
| RealSense SR305 | uncut | hull only (cube) | 0.220 (0.319) | 0.997 (0.995) | 1.76 |
| RealSense SR305 | uncut | hull AND cylinder (cube + designation) | 0.000 (0.000) | 0.971 (0.950) | 1.51 |
| RealSense D415 | uncut | cylinder only (no cube) | 0.000 (0.000) | 0.935 (0.773) | 1.49 |
| RealSense D415 | uncut | hull only (cube) | 0.148 (0.180) | 0.996 (0.993) | 1.72 |
| RealSense D415 | uncut | hull AND cylinder (cube + designation) | 0.000 (0.000) | 0.969 (0.946) | 1.50 |
| Kinect v2 (turntable) | bg | cylinder only (no cube) | 0.000 (0.001) | 0.960 (0.866) | 1.97 |
| Kinect v2 (turntable) | bg | hull only (cube) | 0.000 (0.001) | 0.960 (0.866) | 1.97 |
| Kinect v2 (turntable) | bg | hull AND cylinder (cube + designation) | 0.000 (0.001) | 0.960 (0.866) | 1.97 |
| RealSense SR305 (turntable) | bg | cylinder only (no cube) | 0.000 (0.000) | 0.998 (0.984) | 1.67 |
| RealSense SR305 (turntable) | bg | hull only (cube) | 0.000 (0.000) | 0.998 (0.984) | 1.67 |
| RealSense SR305 (turntable) | bg | hull AND cylinder (cube + designation) | 0.000 (0.000) | 0.998 (0.984) | 1.67 |

## 4. Idea 2: the photo cube as a cheap first roughing pass (Kinect v2, default drift, 8 objects)

Recall and leak are `lock_bench.score` per frame, once with the tracker's drifted poses (usable before registration) and once with the registered poses. m2/m3 use the registered poses.

| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |
|---|---|---|---|---|---|---|---|---|
| hull[fat6] | 99.9% / 95.9% | 1585 / 2461 | 99.9% / 95.9% | 1537 / 2812 | 0.206 (0.296) | 1.67 | 0.986 (0.804) | 18 |
| hull[exact] | 99.9% / 93.6% | 627 / 1220 | 99.9% / 95.9% | 584 / 1407 | 0.107 (0.208) | 1.75 | 0.986 (0.803) | 16 |
| hull[thin4] | 98.6% / 31.1% | 200 / 613 | 99.8% / 84.9% | 160 / 680 | 0.038 (0.138) | 1.70 | 0.987 (0.803) | 17 |
| hull[auto] | 94.1% / 33.2% | 249 / 964 | 98.3% / 54.2% | 210 / 868 | 0.055 (0.164) | 1.68 | 0.959 (0.777) | 17 |
| hull[auto3] | 99.8% / 54.6% | 510 / 1408 | 99.9% / 56.2% | 516 / 1450 | 0.105 (0.206) | 1.72 | 0.968 (0.796) | 17 |
| hull[fat6] no _clean | 100.0% / 100.0% | 1594 / 2464 | 100.0% / 100.0% | 1547 / 2815 | 0.207 (0.296) | 1.67 | 0.986 (0.804) | 14 |
| rough pts d=1cm | 86.8% / 14.3% | 0 / 290 | 95.3% / 42.9% | 0 / 17 | 0.000 (0.101) | 1.57 | 0.898 (0.791) | 12 |
| rough pts d=2cm | 99.8% / 55.3% | 60 / 802 | 99.3% / 53.2% | 232 / 957 | 0.037 (0.160) | 1.66 | 0.934 (0.802) | 12 |
| rough pts d=4cm | 100.0% / 64.0% | 1135 / 2390 | 100.0% / 62.6% | 1153 / 2513 | 0.157 (0.268) | 1.70 | 0.976 (0.803) | 13 |
| hull[fat6]&rough2cm | 99.6% / 55.0% | 60 / 802 | 99.2% / 53.2% | 232 / 957 | 0.037 (0.160) | 1.66 | 0.934 (0.802) | 30 |
| hull[auto3]&rough2cm | 93.7% / 51.5% | 36 / 660 | 94.5% / 53.2% | 175 / 550 | 0.028 (0.158) | 1.64 | 0.859 (0.795) | 33 |
| cylinder lock | 91.4% / 23.1% | 0 / 2939 | 92.9% / 22.2% | 0 / 0 | 0.000 (0.000) | 1.55 | 0.832 (0.754) | 21 |
| isolate_subject | 98.2% / 0.0% | 44310 / 58884 | 98.2% / 0.0% | 44310 / 58884 | 0.925 (1.000) | 1.86 | 0.969 (0.000) | 2 |

Hull build: fat6: median volume 10.65 L, views with no outline 0 of 40, build 337 ms; exact: median volume 7.16 L, views with no outline 0 of 40, build 287 ms; thin4: median volume 5.21 L, views with no outline 0 of 40, build 319 ms; auto: median volume 4.84 L, views with no outline 0 of 40, build 403 ms; auto3: median volume 6.13 L, views with no outline 0 of 40, build 390 ms

- **Scaffold hull, painted outlines**: recall 99.9% (worst 94-96%) at exact or 6 px fat outlines, but 11-21% of the model is room (hull plus margin plus outline tolerance). 4 px thin outlines: leak drops (0.04) but the worst frame's recall falls to 31% with tracker poses.
- **Automatic outlines (no painting, `target_lock` designation in each cube view)**: this is the weak spot. Plain auto: recall median 94.1%, worst 33.2% (tracker poses), 54.2% registered, completeness 0.959. With 3 px grown: median 99.8% but worst 54.6%/56.2%. Reason: the designated cluster is cut at depth steps and above the plane, so it loses rims and low parts, and in some views the designation picks a part of the object. Usable when a person can review the hull; not safe unattended. Failures to designate at all: 0 of 40 views in this run.
- **Rough point model (2b)**: discard distance 2 cm is the sweet spot: leak share 0.037, completeness 0.934, recall median 99.8% with tracker poses but worst 55% (late frames under drift); 1 cm loses recall (87% median, worst 14%); 4 cm lets room through (0.157). Runs in about 12 ms a frame.
- **Intersection of hull and rough model** adds nothing over the rough model alone here (0.037 / 0.934), because the rough model is already tighter.
- **Cylinder lock**: leak 0, but completeness 0.83 and recall 91-93% (worst 22%) over a full orbit. Yesterday's 98%/85% was measured on a 70 deg arc next to the designation view (section 10).
- `isolate_subject`: leak share 0.925; completeness 0.969 only because it keeps everything.

What this model cannot say (idea 2): real hand painting and edge snapping (the simulator has no colour; outlines are the truth mask with scripted errors); real cube poses (here an independent random error; in the app they come from the same tracker, so cube error would be correlated with the scan's drift); objects with hollows, thin parts, black or shiny surfaces; hands in the cube pictures.

## 5. Idea 3: "wrap voxels around the object" (Kinect v2, default drift, 8 objects)

Pass 1 = room-in registration + hull cut. "margin" = re-cut every light-cut frame to within the margin of the first-pass model after stripping points within 8 mm of the table plane and keeping the largest 1.2 cm cluster; "margin_raw" skips that cleanup; "carve_pass1" carves the first-pass points by free space (2 cm, 2 votes); "carve_room" carves all frame points (the room too). Each pass does one polish and re-fuses. Times are single-thread ms for all 24 frames; the wrap re-cuts the uncut-size frames (about 50k points each), which is why it costs seconds; cutting from the hull-cut frames would be cheaper (not tested).

| drift | wrap | margin | pass | n | m1 deg med | leak share med (worst) | obj. err mm | completeness med (worst) | wrap ms | polish ms |
|---|---|---|---|---|---|---|---|---|---|---|
| d03 | carve_pass1 | 2 cm | 2 | 8 | 0.10 | 0.210 (0.294) | 1.68 | 0.987 (0.793) | 170 | 98 |
| d03 | carve_pass1 | 2 cm | 3 | 8 | 0.11 | 0.210 (0.285) | 1.68 | 0.987 (0.793) | 189 | 91 |
| d03 | carve_pass1 | 2 cm | 4 | 8 | 0.14 | 0.210 (0.285) | 1.68 | 0.987 (0.793) | 183 | 76 |
| d03 | carve_room | 2 cm | 2 | 8 | 0.04 | 0.952 (0.967) | 1.71 | 0.987 (0.798) | 4406 | 1939 |
| d03 | carve_room | 2 cm | 3 | 8 | 0.04 | 0.952 (0.967) | 1.73 | 0.987 (0.798) | 4484 | 1853 |
| d03 | margin | 1 cm | 2 | 8 | 0.31 | 0.000 (0.127) | 1.72 | 0.986 (0.803) | 3319 | 72 |
| d03 | margin | 1 cm | 3 | 8 | 0.36 | 0.000 (0.128) | 1.75 | 0.986 (0.804) | 3070 | 70 |
| d03 | margin | 1 cm | 4 | 8 | 0.43 | 0.000 (0.128) | 1.75 | 0.986 (0.799) | 3013 | 61 |
| d03 | margin | 2 cm | 2 | 8 | 0.26 | 0.049 (0.183) | 1.76 | 0.986 (0.804) | 3238 | 75 |
| d03 | margin | 2 cm | 3 | 8 | 0.31 | 0.049 (0.184) | 1.80 | 0.986 (0.803) | 2812 | 73 |
| d03 | margin | 2 cm | 4 | 8 | 0.36 | 0.049 (0.178) | 1.81 | 0.986 (0.804) | 3040 | 65 |
| d03 | margin | 3 cm | 2 | 8 | 0.28 | 0.111 (0.234) | 1.75 | 0.986 (0.803) | 3153 | 77 |
| d03 | margin | 3 cm | 3 | 8 | 0.34 | 0.110 (0.234) | 1.80 | 0.987 (0.803) | 3052 | 66 |
| d03 | margin | 3 cm | 4 | 8 | 0.38 | 0.110 (0.233) | 1.81 | 0.986 (0.800) | 2956 | 88 |
| d03 | margin_raw | 2 cm | 2 | 8 | 0.11 | 0.302 (0.376) | 1.72 | 0.987 (0.802) | 1801 | 117 |
| d03 | margin_raw | 2 cm | 3 | 8 | 0.18 | 0.383 (0.454) | 1.72 | 0.987 (0.802) | 1714 | 128 |
| d03 | pass1 (hull) |  | 1 | 8 | 0.04 | 0.206 (0.296) | 1.67 | 0.986 (0.804) | 16 | 0 |
| d08 | pass1 (hull) |  | 1 | 8 | 0.15 | 0.206 (0.490) | 1.67 | 0.987 (0.658) | 17 | 0 |

Same re-cut but **keeping the registered poses (no polish)**, several sensors:

| sensor | variant | n | m1 deg med | leak share med (worst) | completeness med (worst) |
|---|---|---|---|---|---|
| kinect_v2_hh | pass1 hull | 5 | 0.029 | 0.208 (0.296) | 0.988 (0.804) |
| kinect_v2_hh | wrap 1 cm, poses kept (no polish) | 5 | 0.029 | 0.000 (0.137) | 0.987 (0.803) |
| kinect_v2_hh | wrap 2 cm, poses kept (no polish) | 5 | 0.029 | 0.063 (0.190) | 0.988 (0.804) |
| kinect_v2_hh | wrap 3 cm, poses kept (no polish) | 5 | 0.029 | 0.126 (0.247) | 0.988 (0.803) |
| kinect_v1_hh | pass1 hull | 5 | 0.148 | 0.155 (0.173) | 0.996 (0.992) |
| kinect_v1_hh | wrap 1 cm, poses kept (no polish) | 5 | 0.148 | 0.001 (0.002) | 0.995 (0.990) |
| kinect_v1_hh | wrap 2 cm, poses kept (no polish) | 5 | 0.148 | 0.066 (0.081) | 0.995 (0.992) |
| kinect_v1_hh | wrap 3 cm, poses kept (no polish) | 5 | 0.148 | 0.122 (0.140) | 0.995 (0.992) |
| realsense_d415_hh | pass1 hull | 5 | 0.072 | 0.148 (0.180) | 0.996 (0.993) |
| realsense_d415_hh | wrap 1 cm, poses kept (no polish) | 5 | 0.072 | 0.001 (0.005) | 0.995 (0.992) |
| realsense_d415_hh | wrap 2 cm, poses kept (no polish) | 5 | 0.072 | 0.061 (0.084) | 0.996 (0.993) |
| realsense_d415_hh | wrap 3 cm, poses kept (no polish) | 5 | 0.072 | 0.122 (0.143) | 0.996 (0.993) |
| realsense_sr305_hh | pass1 hull | 5 | 0.072 | 0.220 (0.319) | 0.997 (0.995) |
| realsense_sr305_hh | wrap 1 cm, poses kept (no polish) | 5 | 0.072 | 0.002 (0.003) | 0.997 (0.994) |
| realsense_sr305_hh | wrap 2 cm, poses kept (no polish) | 5 | 0.072 | 0.064 (0.090) | 0.997 (0.995) |
| realsense_sr305_hh | wrap 3 cm, poses kept (no polish) | 5 | 0.072 | 0.128 (0.149) | 0.997 (0.995) |

- Pass 2 with a 1 cm margin: leak 0.206 -> 0.000, completeness unchanged. 2 cm: 0.049. 3 cm: 0.111.
- **Without the polish (poses kept) a 1 cm wrap gave leak 0.000-0.002 and the same completeness on all four sensors** (table above), with pose error unchanged. That is the form I would use.
- **Pass 3 adds nothing** (leak and completeness the same to the third decimal) and the pose error creeps up (0.26 -> 0.31 -> 0.36 deg over passes 2-4).
- **The first model must be object-only.** With the raw first model the wrap made things worse (0.302-0.383) than pass 1 (0.206).
- **Free-space carving cannot discriminate room from object**: carving all points left 0.952 leak; carving the first-pass points changed nothing (0.210). Room surfaces are real surfaces every frame saw; carving only removes phantoms (flying pixels, misregistered doubles), and on this data there were few.
- The polish pass after a wrap lowers pose quality (0.03 deg room-in -> 0.26-0.43 deg) because it re-registers object-only frames. Keeping the poses removes that cost.

What this model cannot say (idea 3): a real voxel grid (KD-tree distance is used, equivalent to a dilated occupancy up to voxel rounding), colour-based space carving (Kutulakos-Seitz), TSDF fusion, hollow objects where a wrap could close or open cavities.

## 6. Idea 4: checkpoint audit inside the pipeline (Kinect v2, 3 objects x 2 victims x 2 sabotages)

Checkpoints = the four side cube views (with their 0.5 deg + 5 mm pose error). "truth" = yesterday's baseline cut (truth mask, and for the spoiled frame a rectangle that keeps the spoil). Others use the cut the pipeline would use. "pre" = after tracking, before registration, poses with accumulated drift; "post" = after the room-in registration.

| sabotage | audit placed | cut used for the audit | cases | detected | wrong names per sabotaged run | wrong names per CLEAN run (mean / max) |
|---|---|---|---|---|---|---|
| pose | pre | truth | 6 | 33% | 3.00 | 3.67 / 9 |
| pose | pre | cyl | 6 | 33% | 5.17 | 5.00 / 9 |
| pose | pre | hull | 6 | 17% | 1.00 | 1.33 / 4 |
| pose | pre | isolate | 6 | 33% | 0.00 | 0.00 / 0 |
| pose | post | truth | 6 | 0% | 0.00 | 0.00 / 0 |
| pose | post | cyl | 6 | 0% | 0.00 | 0.00 / 0 |
| pose | post | hull | 6 | 0% | 0.00 | 0.00 / 0 |
| pose | post | isolate | 6 | 0% | 0.00 | 0.00 / 0 |
| spoil | pre | truth | 6 | 50% | 3.00 | 3.67 / 9 |
| spoil | pre | cyl | 6 | 0% | 5.00 | 5.00 / 9 |
| spoil | pre | hull | 6 | 0% | 1.17 | 1.33 / 4 |
| spoil | pre | isolate | 6 | 0% | 0.00 | 0.00 / 0 |
| spoil | post | truth | 6 | 67% | 0.00 | 0.00 / 0 |
| spoil | post | cyl | 6 | 0% | 0.00 | 0.00 / 0 |
| spoil | post | hull | 6 | 0% | 0.00 | 0.00 / 0 |
| spoil | post | isolate | 6 | 0% | 0.00 | 0.00 / 0 |

Effect of dropping what the audit (hull cut) flagged. m1 over the frames kept; m2/m3 of the final hull-cut model. 'clean' = no sabotage:

| sabotage | variant | cases | m1 deg med (worst) | m1 mm med | leak share med | completeness med (worst) | frames dropped (mean) |
|---|---|---|---|---|---|---|---|
| pose | no sabotage (reference) | 6 | 0.03 (0.03) | 2.6 | 0.208 | 0.991 (0.804) |  |
| pose | sabotaged, no audit | 6 | 0.02 (0.04) | 1.9 | 0.206 | 0.991 (0.803) |  |
| pose | audit after registration, drop | 6 | 0.02 (0.04) | 1.9 | 0.206 | 0.991 (0.803) | 0.0 |
| pose | audit before registration, drop, re-register | 6 | 0.02 (0.04) | 1.9 | 0.206 | 0.991 (0.643) | 1.2 |
| spoil | no sabotage (reference) | 6 | 0.03 (0.03) | 2.6 | 0.208 | 0.991 (0.804) |  |
| spoil | sabotaged, no audit | 6 | 0.03 (0.05) | 2.2 | 0.209 | 0.991 (0.803) |  |
| spoil | audit after registration, drop | 6 | 0.03 (0.05) | 2.2 | 0.209 | 0.991 (0.803) | 0.0 |
| spoil | audit before registration, drop, re-register | 6 | 0.03 (0.05) | 2.2 | 0.209 | 0.991 (0.649) | 1.2 |

- **Yesterday's result does not survive a real cut.** With the truth cut, spoiled frames were found 50-67%; with the cylinder, hull or isolate cut 0%: the cut had already thrown away the hand patch and scrambled pixels, and it also keeps the model clean. (Yesterday's 100% on spoiled frames used a rectangle truth mask that deliberately kept the spoil.)
- **Pose jumps** (3 deg + 25 mm) were found 0-33% and, more importantly, **registration removes them** (m1 unchanged with or without the sabotage), so there was nothing left to find after registration.
- **Placement (i), before registration** names 1.3 (hull), 3.7 (truth) or 5.0 (cylinder) frames wrongly on a CLEAN run (0 with the isolate cut, which also finds 0-33%), because accumulated drift makes late frames disagree with the checkpoints. Dropping them cost completeness in the worst case (0.80 -> 0.64).
- **Placement (ii), after registration** is quiet (0 wrong names with every cut) but also found nothing worth dropping. In the end-to-end runs (idea 5) it dropped 1.6-2.0 clean frames per run on average on Kinect v2, v1 and D415 (0.0 on SR305) and changed nothing in leak or completeness.
- Verdict: in this simulator the audit does not pay once there is a cut and a registration; its value would be for failures the simulator does not produce (a tracker that slips by tens of degrees, an object bumped). Detection for the bump case was not retested.

What this model cannot say (idea 4): real tracker failure modes (the sabotage is one frame with 3 deg + 25 mm; ICP can absorb that, a 30 deg slip it may not), a bumped object, the hand in a real depth frame (a flat patch at 0.35 m is below the Kinect minimum range, so a real sensor would return zeros there), and n is small (6 cases per cell, 3 objects).

## 7. Idea 5: full pipelines (Kinect v2; default and 0.8 deg + 8 mm drift)

P0 today. P1 designate -> cylinder. P2 register on room-in frames, hull cut with registered poses. P3 = P2 + audit drop after registration; P3b = audit before registration. P4 = P3 + 1-3 cm wrap (with the polish pass; see section 5, keeping poses is better). **P5 = Matthew's order exactly**: cube -> rough point model -> discard far points (before registration) -> register -> scaffold hull -> wrap around the first-pass object (5a without wrap, 5b with). P6 (a step I added): after room-in registration use hull AND rough-model gate, audit, then object-only wrap. PU = room-in registration -> hull cut (same as P2).

| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |
|---|---|---|---|---|---|---|---|---|---|
| d03 | P0 isolate_subject | 8 | 1.29 (2.41) | 17.7 | 0.932 (1.000) | 2.52 | 0.750 (0.000) | 12.1 |  |
| d03 | P1 cylinder | 8 | 0.27 (8.81) | 3.9 | 0.015 (0.238) | 1.62 | 0.860 (0.782) | 1.2 |  |
| d03 | P2 light reg + cube hull | 8 | 0.04 (1.33) | 3.2 | 0.206 (0.296) | 1.67 | 0.986 (0.804) | 11.3 |  |
| d03 | P3 = P2 + audit drop (after reg) | 8 | 0.03 (1.33) | 3.6 | 0.206 (0.296) | 1.67 | 0.986 (0.804) | 11.3 | 1.8 |
| d03 | P3b = audit before reg | 8 | 0.06 (1.35) | 3.6 | 0.206 (0.473) | 1.75 | 0.984 (0.643) | 10.7 | 2.0 |
| d03 | P4 = P3 + wrap 1cm | 8 | 0.29 (1.10) | 5.7 | 0.000 (0.127) | 1.72 | 0.986 (0.803) | 15.4 | 1.8 |
| d03 | P4 = P3 + wrap 2cm | 8 | 0.24 (1.10) | 5.7 | 0.049 (0.183) | 1.75 | 0.986 (0.804) | 15.1 | 1.8 |
| d03 | P4 = P3 + wrap 3cm | 8 | 0.27 (1.10) | 5.9 | 0.111 (0.234) | 1.74 | 0.986 (0.803) | 15.3 | 1.8 |
| d03 | P5a Matthew: cube rough -> discard -> reg -> hull | 8 | 0.19 (1.85) | 2.7 | 0.039 (0.096) | 1.70 | 0.950 (0.829) | 1.8 |  |
| d03 | P5b Matthew: ... -> wrap 1cm | 8 | 0.32 (1.74) | 4.5 | 0.000 (0.004) | 1.65 | 0.931 (0.830) | 2.1 |  |
| d03 | P5b Matthew: ... -> wrap 2cm | 8 | 0.23 (1.74) | 2.0 | 0.028 (0.054) | 1.73 | 0.951 (0.830) | 2.1 |  |
| d03 | P5b Matthew: ... -> wrap 3cm | 8 | 0.22 (1.74) | 2.0 | 0.040 (0.092) | 1.72 | 0.945 (0.830) | 2.1 |  |
| d03 | P6a = P2 + hull&rough gate | 8 | 0.04 (1.33) | 3.2 | 0.037 (0.160) | 1.66 | 0.934 (0.802) | 12.1 |  |
| d03 | P6b = P6a + audit + wrap 1cm | 8 | 0.19 (1.38) | 5.1 | 0.000 (0.129) | 1.66 | 0.960 (0.804) | 14.8 | 1.0 |
| d03 | P6b = P6a + audit + wrap 2cm | 8 | 0.24 (1.39) | 5.8 | 0.048 (0.182) | 1.77 | 0.975 (0.802) | 15.0 | 1.0 |
| d03 | P6b = P6a + audit + wrap 3cm | 8 | 0.25 (1.39) | 5.4 | 0.108 (0.239) | 1.77 | 0.981 (0.804) | 14.9 | 1.0 |
| d03 | PU uncut reg -> hull cut | 8 | 0.04 (1.33) | 3.2 | 0.206 (0.296) | 1.67 | 0.986 (0.804) | 11.3 |  |
| d08 | P0 isolate_subject | 8 | 1.47 (1.90) | 21.4 | 0.945 (1.000) | 3.49 | 0.738 (0.000) | 9.9 |  |
| d08 | P1 cylinder | 8 | 0.55 (1.85) | 5.6 | 0.243 (0.623) | 1.69 | 0.899 (0.502) | 1.2 |  |
| d08 | P2 light reg + cube hull | 8 | 0.15 (0.54) | 4.3 | 0.206 (0.490) | 1.67 | 0.987 (0.658) | 11.6 |  |
| d08 | P3 = P2 + audit drop (after reg) | 8 | 0.15 (0.62) | 4.9 | 0.206 (0.490) | 1.67 | 0.986 (0.658) | 11.7 | 1.8 |
| d08 | P3b = audit before reg | 8 | 0.20 (0.62) | 5.7 | 0.206 (0.490) | 1.67 | 0.986 (0.658) | 11.2 | 0.6 |
| d08 | P4 = P3 + wrap 1cm | 8 | 0.35 (1.09) | 5.6 | 0.000 (0.409) | 1.69 | 0.986 (0.660) | 15.5 | 1.8 |
| d08 | P4 = P3 + wrap 2cm | 8 | 0.29 (1.09) | 4.6 | 0.049 (0.451) | 1.75 | 0.986 (0.662) | 15.6 | 1.8 |
| d08 | P4 = P3 + wrap 3cm | 8 | 0.34 (1.09) | 4.9 | 0.111 (0.460) | 1.74 | 0.986 (0.662) | 15.3 | 1.8 |
| d08 | P5a Matthew: cube rough -> discard -> reg -> hull | 8 | 0.34 (3.54) | 7.6 | 0.038 (0.377) | 1.72 | 0.903 (0.614) | 1.8 |  |
| d08 | P5b Matthew: ... -> wrap 1cm | 8 | 0.55 (3.22) | 9.7 | 0.000 (0.277) | 1.58 | 0.901 (0.583) | 2.2 |  |
| d08 | P5b Matthew: ... -> wrap 2cm | 8 | 0.37 (3.22) | 8.2 | 0.021 (0.313) | 1.71 | 0.903 (0.600) | 2.1 |  |
| d08 | P5b Matthew: ... -> wrap 3cm | 8 | 0.36 (3.22) | 7.5 | 0.035 (0.342) | 1.68 | 0.905 (0.620) | 2.1 |  |
| d08 | P6a = P2 + hull&rough gate | 8 | 0.15 (0.54) | 4.3 | 0.037 (0.307) | 1.66 | 0.935 (0.658) | 12.6 |  |
| d08 | P6b = P6a + audit + wrap 1cm | 8 | 0.25 (2.14) | 5.2 | 0.000 (0.341) | 1.66 | 0.960 (0.660) | 15.6 | 1.0 |
| d08 | P6b = P6a + audit + wrap 2cm | 8 | 0.29 (1.89) | 4.8 | 0.047 (0.418) | 1.79 | 0.975 (0.661) | 14.9 | 1.0 |
| d08 | P6b = P6a + audit + wrap 3cm | 8 | 0.30 (1.89) | 5.1 | 0.108 (0.451) | 1.80 | 0.981 (0.662) | 15.0 | 1.0 |
| d08 | PU uncut reg -> hull cut | 8 | 0.15 (0.54) | 4.3 | 0.206 (0.490) | 1.67 | 0.987 (0.658) | 11.6 |  |

Per-stage time in ms, median over objects, default drift, single thread:

- P0 isolate_subject: reg_prep 923, reg_chain 8870, reg_graph 2, polish 1989, cut 60, designate 0 ms
- P1 cylinder: reg_prep 74, reg_chain 288, reg_graph 2, polish 71, cut 521, designate 130 ms
- PU uncut reg -> hull cut: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 19 ms
- P2 light reg + cube hull: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18 ms
- P3 = P2 + audit drop (after reg): reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, audit 38 ms
- P3b = audit before reg: reg_prep 1599, reg_chain 5930, reg_graph 2, polish 2044, audit 65, designate 130, hull_build 337, cut 32 ms
- P4 = P3 + wrap 1cm: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, audit 38, wrap 3235, polish2 71 ms
- P4 = P3 + wrap 2cm: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, audit 38, wrap 3309, polish2 82 ms
- P4 = P3 + wrap 3cm: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, audit 38, wrap 2937, polish2 82 ms
- P5a Matthew: cube rough -> discard -> reg -> hull: reg_prep 87, reg_chain 232, reg_graph 2, polish 66, designate 130, rough_model 110, rough_cut 289, hull_build 337, final_cut 424 ms
- P5b Matthew: ... -> wrap 1cm: reg_prep 87, reg_chain 232, reg_graph 2, polish 66, designate 130, rough_model 110, rough_cut 289, hull_build 337, final_cut 424, wrap 259, polish2 83 ms
- P5b Matthew: ... -> wrap 2cm: reg_prep 87, reg_chain 232, reg_graph 2, polish 66, designate 130, rough_model 110, rough_cut 289, hull_build 337, final_cut 424, wrap 259, polish2 75 ms
- P5b Matthew: ... -> wrap 3cm: reg_prep 87, reg_chain 232, reg_graph 2, polish 66, designate 130, rough_model 110, rough_cut 289, hull_build 337, final_cut 424, wrap 237, polish2 59 ms
- P6a = P2 + hull&rough gate: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 724, rough_model 110 ms
- P6b = P6a + audit + wrap 1cm: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, rough_model 110, audit 25, wrap 3034, polish2 68 ms
- P6b = P6a + audit + wrap 2cm: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, rough_model 110, audit 25, wrap 2947, polish2 75 ms
- P6b = P6a + audit + wrap 3cm: reg_prep 1710, reg_chain 6820, reg_graph 2, polish 2066, cut 38, designate 130, hull_build 337, final_cut 18, rough_model 110, audit 25, wrap 2863, polish2 87 ms

(Totals in the table add every stage. The wrap's 3 s is the KD-tree re-cut of uncut-size frames. `reg_chain` dominates room-in registration; the cut registrations are about 8x cheaper.)

Across sensors, default drift:

| sensor | pipeline | m1 deg med (worst) | leak share med (worst) | completeness med (worst) | total compute s |
|---|---|---|---|---|---|
| Kinect v2 | P0 isolate_subject | 1.29 (2.41) | 0.932 (1.000) | 0.750 (0.000) | 12.1 |
| Kinect v2 | P1 cylinder | 0.27 (8.81) | 0.015 (0.238) | 0.860 (0.782) | 1.2 |
| Kinect v2 | P2 light reg + cube hull | 0.04 (1.33) | 0.206 (0.296) | 0.986 (0.804) | 11.3 |
| Kinect v2 | P4 = P3 + wrap 2cm | 0.24 (1.10) | 0.049 (0.183) | 0.986 (0.804) | 15.1 |
| Kinect v2 | P5a Matthew: cube rough -> discard -> reg -> hull | 0.19 (1.85) | 0.039 (0.096) | 0.950 (0.829) | 1.8 |
| Kinect v2 | P5b Matthew: ... -> wrap 2cm | 0.23 (1.74) | 0.028 (0.054) | 0.951 (0.830) | 2.1 |
| Kinect v1 | P0 isolate_subject | 0.86 (2.80) | 0.916 (0.941) | 0.934 (0.708) | 12.5 |
| Kinect v1 | P1 cylinder | 0.39 (0.55) | 0.177 (0.467) | 0.937 (0.791) | 1.7 |
| Kinect v1 | P2 light reg + cube hull | 0.15 (0.36) | 0.155 (0.173) | 0.996 (0.992) | 13.1 |
| Kinect v1 | P4 = P3 + wrap 2cm | 0.15 (0.30) | 0.067 (0.082) | 0.995 (0.969) | 18.3 |
| Kinect v1 | P5a Matthew: cube rough -> discard -> reg -> hull | 0.29 (0.34) | 0.065 (0.104) | 0.991 (0.926) | 2.2 |
| Kinect v1 | P5b Matthew: ... -> wrap 2cm | 0.34 (0.42) | 0.048 (0.056) | 0.987 (0.927) | 2.7 |
| RealSense SR305 | P0 isolate_subject | 0.22 (0.76) | 0.808 (0.843) | 0.996 (0.973) | 4.6 |
| RealSense SR305 | P1 cylinder | 0.32 (10.12) | 0.000 (0.154) | 0.893 (0.775) | 1.5 |
| RealSense SR305 | P2 light reg + cube hull | 0.07 (0.25) | 0.220 (0.319) | 0.997 (0.995) | 10.5 |
| RealSense SR305 | P4 = P3 + wrap 2cm | 0.13 (0.21) | 0.068 (0.091) | 0.998 (0.995) | 17.8 |
| RealSense SR305 | P5a Matthew: cube rough -> discard -> reg -> hull | 0.14 (0.28) | 0.057 (0.087) | 0.965 (0.911) | 2.7 |
| RealSense SR305 | P5b Matthew: ... -> wrap 2cm | 0.12 (0.20) | 0.053 (0.060) | 0.964 (0.911) | 3.4 |
| RealSense D415 | P0 isolate_subject | 0.17 (1.14) | 0.860 (0.889) | 0.995 (0.964) | 5.4 |
| RealSense D415 | P1 cylinder | 0.22 (4.42) | 0.000 (0.295) | 0.915 (0.870) | 1.4 |
| RealSense D415 | P2 light reg + cube hull | 0.07 (0.92) | 0.148 (0.180) | 0.996 (0.993) | 14.4 |
| RealSense D415 | P4 = P3 + wrap 2cm | 0.10 (0.37) | 0.064 (0.085) | 0.996 (0.988) | 18.2 |
| RealSense D415 | P5a Matthew: cube rough -> discard -> reg -> hull | 0.14 (0.25) | 0.049 (0.091) | 0.984 (0.918) | 2.2 |
| RealSense D415 | P5b Matthew: ... -> wrap 2cm | 0.13 (0.25) | 0.043 (0.054) | 0.986 (0.918) | 2.9 |
| Kinect v2 (turntable) | P0 isolate_subject | 0.53 (1.56) | 0.436 (0.576) | 0.950 (0.880) | 1.2 |
| Kinect v2 (turntable) | P1 cylinder | 0.15 (0.37) | 0.486 (0.619) | 0.995 (0.993) | 2.0 |
| Kinect v2 (turntable) | P2 light reg + cube hull | 0.28 (9.60) | 0.000 (0.001) | 0.960 (0.866) | 1.7 |
| Kinect v2 (turntable) | P4 = P3 + wrap 2cm | 0.21 (7.26) | 0.000 (0.001) | 0.970 (0.864) | 2.1 |
| Kinect v2 (turntable) | P5a Matthew: cube rough -> discard -> reg -> hull | 0.11 (0.13) | 0.197 (0.205) | 0.995 (0.993) | 2.4 |
| Kinect v2 (turntable) | P5b Matthew: ... -> wrap 2cm | 0.09 (0.10) | 0.297 (0.316) | 0.995 (0.993) | 2.9 |
| RealSense SR305 (turntable) | P0 isolate_subject | 0.19 (2.45) | 0.422 (0.487) | 0.997 (0.995) | 1.4 |
| RealSense SR305 (turntable) | P1 cylinder | 0.12 (0.35) | 0.437 (0.624) | 0.998 (0.998) | 2.3 |
| RealSense SR305 (turntable) | P2 light reg + cube hull | 0.19 (2.45) | 0.132 (0.135) | 0.997 (0.996) | 2.0 |
| RealSense SR305 (turntable) | P4 = P3 + wrap 2cm | 0.23 (2.69) | 0.225 (0.252) | 0.997 (0.996) | 2.8 |
| RealSense SR305 (turntable) | P5a Matthew: cube rough -> discard -> reg -> hull | 0.12 (0.36) | 0.135 (0.142) | 0.998 (0.998) | 3.8 |
| RealSense SR305 (turntable) | P5b Matthew: ... -> wrap 2cm | 0.13 (0.34) | 0.231 (0.252) | 0.999 (0.998) | 4.7 |

Fig 2: `results/fig2_pipeline_error.png` (leak + missing share per pipeline per sensor).

- **Best accuracy**: room-in registration, then cut. P2 (hull) 0.04 deg, completeness 0.986, but 0.21 room; with the cylinder added (idea 1 table) 0.000 room, 0.961 completeness. P4 reaches leak 0.049 with completeness 0.986 and costs 15 s.
- **Best cost/benefit**: P5a/P5b (Matthew's order): 2 s, leak 0.03-0.04, completeness 0.95, m1 0.19-0.23 deg. It loses at high drift (0.8 deg + 8 mm: completeness 0.90, worst 0.61; Kinect v2). On the other three sensors at default drift it matched P2's completeness within about 3 points (v1 0.991 against 0.996, D415 0.984 against 0.996, SR305 0.965 against 0.997).
- P0 (today) is worst on every sensor: the model is 81-93% room.
- P1 (cylinder alone) has a clean model but loses 6-14% of the object and has frames that fail registration.
- P3 (audit) = P2 numerically; P6b was no better than P4.

What this model cannot say (idea 5): real colour ICP, the app's step checks and feature support, TSDF fusion and meshing, real tracker behaviour (drift is a random walk), moving or non-rigid scenes, a person painting the cube.

## 8. Sensor generality: does FOV / working distance change the picture?

Picture statistics from the simulated frames (median over frames):

| sensor | object share of valid pixels | valid pixels farther than 1 m | hull-only model: room share (idea 1 best-case table) |
|---|---|---|---|
| Kinect v2 (70x60 deg, 0.65-0.84 m) | 4.8% | 29% | 0.21 |
| Kinect v1 (57x43 deg, 0.8-1.1 m) | 5.0% | 30% | 0.16 |
| SR305 (69x54 deg, 0.35-0.6 m) | 14.2% | 0.8% | 0.22 |
| D415 (64x41 deg, 0.5-0.8 m) | 9.2% | 13% | 0.15 |

- **Far room** (beyond 1 m) is nearly absent for the SR305 (its 1.5 m range limit and 0.5 m distance) and modest for the D415, so cut-based registration costs those sensors less: `isolate_subject` registered at 0.22 / 0.17 deg (SR305 / D415) against 0.52-0.86 on the Kinects. Registering room-in is still the most accurate in the median there (0.07), but the margin is small and the D415 worst frame is worse room-in (2.2 deg) than hull-cut (0.6 deg).
- **The final-model room is not an FOV problem.** The table and room near the base stay inside any hull margin and make 15-22% of a hull-only model on every sensor; `isolate_subject` as a final cut leaves 81-93%. A narrow-FOV close sensor does *not* make the cube/scaffold unnecessary: cylinder alone gives 0.89-0.94 completeness on all four sensors; hull AND cylinder 0.96-0.97.
- **"Register with the room in, cut later" held for all four hand-held sensors at the assumed noise**, with ICP time 10-14 s. It **fails at high noise**: SR305 with sigma 8 mm x Z^2: room-in 0.53 deg against hull-cut 0.21; D415 with sigma 10 mm x Z^2 (2 objects): room-in 4.8 deg, `isolate` 3.3, hull-cut 1.5 (and everything is poor). Both noise numbers are unpublished/assumed, so the break-over noise level (somewhere between 4 and 8 mm x Z^2 for the SR305) is **not** a statement about the real device. At low noise (SR305 2 mm x Z^2) room-in is 0.09 deg and all cuts are fine.
- **Narrow-FOV closer sensors have higher object share** (9-14% against 5%), so object-only ICP has more points and the hull registration is within about 0.1 deg of room-in in the median (SR305 hull 0.16 deg against 0.07).

## 9. Turntable mode (still camera, room static; Kinect v2 = wide, SR305 = narrow)

Here the tracker's poses are the turntable angle; the room does not move with the object. Idea-1 table per sensor (uncut, isolate, background_ref = (f), cylinder, hull):

| sensor | n | tracker only | uncut (room in) | isolate_subject | cylinder | scaffold hull | background_ref | uncut reg time s | hull reg time s |
|---|---|---|---|---|---|---|---|---|---|
| Kinect v2 | 5 | 0.40 / 1.4 | 0.03 / 0.1 | 0.52 / 5.4 | 0.25 / 4.5 | 0.20 / 1.6 | - | 11.1 | 1.1 |
| Kinect v1 | 5 | 0.40 / 1.4 | 0.15 / 1.1 | 0.86 / 7.6 | 0.39 / 3.9 | 0.17 / 0.7 | - | 12.6 | 1.4 |
| RealSense SR305 | 5 | 0.40 / 1.4 | 0.07 / 0.5 | 0.22 / 4.1 | 0.32 / 23.7 | 0.16 / 0.8 | - | 9.9 | 1.4 |
| RealSense D415 | 5 | 0.40 / 1.4 | 0.07 / 2.2 | 0.17 / 2.2 | 0.22 / 17.7 | 0.13 / 0.6 | - | 13.8 | 1.1 |
| Kinect v2 (turntable) | 4 | 0.39 / 1.1 | 5.00 / 14.2 | 0.53 / 9.7 | 0.15 / 0.7 | 0.14 / 1.0 | 0.28 / 16.6 | 26.7 | 0.9 |
| RealSense SR305 (turntable) | 4 | 0.39 / 1.1 | 3.30 / 14.1 | 0.19 / 8.5 | 0.12 / 0.6 | 0.25 / 0.9 | 0.49 / 17.7 | 24.7 | 1.5 |

- **Room-in registration collapses**: Kinect v2 5.0 deg / 63 mm, SR305 3.3 deg / 32 mm, against 0.39 deg for the tracker alone. The static room tells ICP "no motion". Confirmed.
- **`background_ref` as the first stage: confirmed for the model** (cut at 0.000 leak, recall 99.9-100%, completeness 0.96 Kinect v2 / 0.998 SR305, 1.2-1.5 s). The cube or hull adds nothing on top of it (identical numbers in the "what does the cube add" table). Hull-only or cylinder-only models keep the turntable disc and some table (leak 0.2-0.5).
- **But registering on the `background_ref` cut is not the best registration**: median 0.28 / 0.49 deg and one failed frame of 9.6 / 8.9 deg. The cylinder (0.12-0.15 deg) and the hull (0.14-0.25) registered best, and Matthew's rough-model order (P5a) gave 0.11-0.12 deg. (The tracker pose is already in the object frame, so the cylinder and the hull sit exactly where they should.) A sensible turntable chain: `background_ref` -> final cut; cylinder/rough-model cut -> registration.
- Wide-FOV Kinect v2 and narrow SR305 behaved alike here, because the effect is about the static room, not the FOV. `background_ref` model noise floor is Kinect-v2-specific; it worked on SR305 data too (its tolerance follows each pixel's measured jitter).
- The designation (cylinder lock) in turntable mode can swallow the turntable disc (one inspected SR305 case: 41 cm wide for an object 16 cm tall), and its leak is 0.44-0.49.

What this model cannot say (turntable): a real turntable (axis wobble, step error, shiny disc), lighting or shadows, things that move in the room, an empty-scene reference that goes stale.

## 10. Idea 6: sensitivity (Kinect v2, 2 objects only: indicative, not statistics)

Hull cut after room-in registration unless stated. Completeness medians of 0.900 here are the mean of the two objects (0.99 and 0.80).

| sweep | value | n | leak share med (worst) | obj. err mm | completeness med (worst) | m1 deg med |
|---|---|---|---|---|---|---|
| outline | exact | 2 | 0.162 (0.208) | 2.14 | 0.900 (0.803) | 0.02 |
| outline | fat3 | 2 | 0.205 (0.250) | 2.06 | 0.900 (0.803) | 0.02 |
| outline | fat6 | 2 | 0.250 (0.296) | 2.13 | 0.900 (0.804) | 0.02 |
| outline | fat12 | 2 | 0.320 (0.362) | 2.21 | 0.900 (0.803) | 0.02 |
| outline | fat20 | 2 | 0.395 (0.430) | 2.04 | 0.900 (0.803) | 0.02 |
| outline | thin2 | 2 | 0.133 (0.178) | 2.12 | 0.900 (0.803) | 0.02 |
| outline | thin4 | 2 | 0.097 (0.138) | 2.12 | 0.900 (0.803) | 0.02 |
| outline | thin8 | 2 | 0.011 (0.011) | 1.76 | 0.828 (0.732) | 0.02 |
| outline | auto | 2 | 0.090 (0.164) | 2.00 | 0.815 (0.804) | 0.02 |
| outline | auto3 | 2 | 0.133 (0.206) | 2.03 | 0.844 (0.803) | 0.02 |
| cube_pose_err | 0.2deg+2.0mm | 2 | 0.245 (0.295) | 2.15 | 0.900 (0.804) | 0.02 |
| cube_pose_err | 0.5deg+5.0mm | 2 | 0.250 (0.296) | 2.13 | 0.900 (0.804) | 0.02 |
| cube_pose_err | 1.0deg+10.0mm | 2 | 0.254 (0.291) | 2.16 | 0.900 (0.804) | 0.02 |
| cube_pose_err | 2.0deg+20.0mm | 2 | 0.250 (0.271) | 1.95 | 0.900 (0.803) | 0.02 |
| cube_pose_err | 5.0deg+50.0mm | 2 | 0.263 (0.334) | 1.98 | 0.541 (0.475) | 0.02 |
| hull_margin_m | 0.0 | 2 | 0.178 (0.226) | 2.14 | 0.900 (0.803) | 0.02 |
| hull_margin_m | 0.005 | 2 | 0.205 (0.253) | 2.09 | 0.900 (0.804) | 0.02 |
| hull_margin_m | 0.015 | 2 | 0.250 (0.296) | 2.13 | 0.900 (0.804) | 0.02 |
| hull_margin_m | 0.03 | 2 | 0.304 (0.349) | 1.97 | 0.900 (0.804) | 0.02 |
| hull_margin_m | 0.05 | 2 | 0.372 (0.412) | 2.10 | 0.900 (0.802) | 0.02 |
| wrap_margin_m | 0.005 | 2 | 0.063 (0.126) | 2.27 | 0.894 (0.795) | 0.08 |
| wrap_margin_m | 0.01 | 2 | 0.064 (0.127) | 1.96 | 0.900 (0.803) | 0.10 |
| wrap_margin_m | 0.02 | 2 | 0.131 (0.183) | 2.07 | 0.900 (0.804) | 0.07 |
| wrap_margin_m | 0.03 | 2 | 0.186 (0.234) | 2.11 | 0.900 (0.803) | 0.09 |
| wrap_margin_m | 0.05 | 2 | 0.288 (0.332) | 2.15 | 0.899 (0.802) | 0.05 |
| drift | 0.1deg+1.0mm | 2 | 0.253 (0.301) | 2.12 | 0.901 (0.805) | 0.03 |
| drift_wrap2cm | 0.1deg+1.0mm | 2 | 0.134 (0.189) | 2.21 | 0.900 (0.803) | 0.10 |
| drift | 0.3deg+3.0mm | 2 | 0.249 (0.293) | 2.14 | 0.901 (0.805) | 0.02 |
| drift_wrap2cm | 0.3deg+3.0mm | 2 | 0.128 (0.176) | 2.10 | 0.901 (0.805) | 0.06 |
| drift | 0.8deg+8.0mm | 2 | 0.342 (0.481) | 2.38 | 0.829 (0.662) | 0.04 |
| drift_wrap2cm | 0.8deg+8.0mm | 2 | 0.250 (0.421) | 2.38 | 0.830 (0.663) | 0.11 |
| drift | 1.5deg+15.0mm | 2 | 0.560 (0.579) | 2.94 | 0.791 (0.754) | 0.08 |
| drift_wrap2cm | 1.5deg+15.0mm | 2 | 0.590 (0.639) | 3.10 | 0.788 (0.750) | 0.14 |
| drift | 2.5deg+25.0mm | 2 | 0.759 (0.763) | 4.17 | 0.627 (0.491) | 4.40 |
| drift_wrap2cm | 2.5deg+25.0mm | 2 | 0.809 (0.811) | 4.15 | 0.632 (0.496) | 4.48 |

Where the winning pipeline breaks (Kinect v2, indicative):
- **Tracker drift** (means of the 2 objects): usable to 0.8 deg + 8 mm per frame (completeness 0.83, leak 0.34); at 1.5 deg + 15 mm per frame leak 0.56 and completeness 0.79; at 2.5 deg + 25 mm per frame registration itself fails (4.4 deg median error) and the model is 76% room. A wrap does not rescue those.
- **Cube pose error**: no effect up to 2 deg + 20 mm; at 5 deg + 50 mm the hull cuts the object (completeness 0.54).
- **Outline error**: fat outlines cost room (exact 0.16, fat 6 px 0.25, fat 20 px 0.40) but no object; thin outlines cut object once 8 px thin (completeness 0.83) with the safe-side effect of low leak (0.01).
- **Hull margin**: leak rises with margin (0 cm 0.18, 1.5 cm 0.25, 5 cm 0.37); completeness unchanged up to 5 cm. A margin of 0 is acceptable with accurate cube poses.
- **Wrap margin**: 0.5-1 cm leaves 0.06, 2 cm 0.13, 5 cm 0.29; completeness only drops at 0.5 cm (0.894).

## 11. Verdict per sensor

- **Kinect v2 (wide, 0.65-0.84 m, TOF)**: room-in registration (0.03 deg) + hull AND cylinder cut (0 room, completeness 0.96). Cheap alternative: Matthew's order (2 s, 0.04 room, 0.95), but not above about 0.8 deg of drift per frame. The hull alone is not enough (21% room). Skip the audit. Automatic outlines are risky.
- **Kinect v1 (640x480, 57x43 deg, 0.8-1.1 m)**: same as v2; hull completeness is higher (0.996) and the rough-model discriminator is better (leak 0.055, completeness 0.991), so Matthew's order is the best cost/benefit here (2.2 s, leak 0.065, completeness 0.991; room-in + hull: 13 s, 0.155, 0.996).
- **RealSense SR305 (0.35-0.6 m, 1.5 m limit)**: little far room, so even `isolate_subject` registers acceptably (0.22 deg), but its final model is 81% room. Room-in registration wins in the median (0.07 deg) unless the noise is near or above 8 mm x Z^2 (unpublished, so measure it). Cylinder lock was weak here (completeness 0.89, one worst frame at 24 deg), perhaps because the object fills 14% of the picture; not tested. Hull AND cylinder: 0.000 room, 0.971 completeness.
- **RealSense D415 (0.5-0.8 m, active stereo)**: like the Kinects in the table; D415 noise at 10 mm x Z^2 breaks all registrations (4.8 deg), so check the real noise first. The simulator does not model stereo-specific holes.
- **Turntable, any sensor**: `background_ref` first for the cut; never register with the room in.

## 12. Per-sensor tables

### Kinect v1, hand-held
Objects: idea 1 n=5, ideas 2-5 n=5. Picture statistics (median over frames): object = 5.0% of valid pixels, 30% of valid pixels are farther than 1 m, 56% of pixels have depth.

**Idea 1: registration on differently cut frames (default drift 0.3 deg + 3 mm per frame)**


**Tracker drift 0.3 deg + 3 mm per frame, 5 objects.** Tracker poses with no registration: m1 median 0.40 deg / 9.8 mm, worst frame 1.41 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.15 (0.36) -> max 1.10 | 3.5 (max 15) | hull&cyl | 0.000 (0.000) | 1.94 | 0.967 (0.953) | 0.94 / 1.00 | 12.6 |
| (b) isolate_subject (today) | 0.86 (2.80) -> max 7.61 | 13.9 (max 114) | cyl | 0.018 (0.216) | 2.55 | 0.879 (0.623) | 0.92 / 0.93 | 12.5 |
| (c) cylinder lock | 0.39 (0.55) -> max 3.94 | 5.3 (max 60) | cyl | 0.000 (0.290) | 1.93 | 0.935 (0.741) | 0.18 / 0.94 | 1.4 |
| (d) scaffold hull (fat6 outlines) | 0.17 (0.26) -> max 0.67 | 2.5 (max 11) | hull&cyl | 0.000 (0.000) | 1.89 | 0.969 (0.951) | 0.18 / 1.00 | 1.4 |

**Idea 2: photo cube as a discriminator**

| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |
|---|---|---|---|---|---|---|---|---|
| hull[fat6] | 99.9% / 98.8% | 2507 / 3556 | 99.9% / 98.8% | 2188 / 4059 | 0.155 (0.173) | 2.07 | 0.996 (0.992) | 24 |
| hull[exact] | 99.8% / 82.9% | 1092 / 1962 | 99.9% / 98.8% | 1044 / 2273 | 0.080 (0.107) | 2.05 | 0.995 (0.992) | 22 |
| hull[auto3] | 99.7% / 49.0% | 978 / 1906 | 99.9% / 72.6% | 856 / 1268 | 0.068 (0.096) | 2.03 | 0.994 (0.857) | 25 |
| rough pts d=2cm | 100.0% / 66.1% | 668 / 1573 | 100.0% / 61.8% | 570 / 1849 | 0.055 (0.074) | 2.08 | 0.991 (0.902) | 17 |
| hull[fat6]&rough2cm | 99.7% / 65.9% | 664 / 1570 | 99.8% / 61.8% | 569 / 1848 | 0.055 (0.074) | 2.08 | 0.991 (0.902) | 43 |
| cylinder lock | 93.8% / 50.1% | 0 / 5833 | 95.9% / 41.2% | 0 / 0 | 0.000 (0.000) | 1.94 | 0.940 (0.797) | 29 |
| isolate_subject | 99.9% / 0.0% | 65208 / 83870 | 99.9% / 0.0% | 65208 / 83870 | 0.905 (0.917) | 1.95 | 0.992 (0.899) | 3 |

Hull build: fat6: median volume 10.15 L, views with no outline 0 of 25, build 275 ms; exact: median volume 7.29 L, views with no outline 0 of 25, build 252 ms; auto3: median volume 5.20 L, views with no outline 0 of 25, build 452 ms

**Idea 5: end-to-end pipelines (default drift)**

| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |
|---|---|---|---|---|---|---|---|---|---|
| d03 | P0 isolate_subject | 5 | 0.86 (2.80) | 13.9 | 0.916 (0.941) | 2.95 | 0.934 (0.708) | 12.5 |  |
| d03 | P1 cylinder | 5 | 0.39 (0.55) | 5.3 | 0.177 (0.467) | 2.02 | 0.937 (0.791) | 1.7 |  |
| d03 | P2 light reg + cube hull | 5 | 0.15 (0.36) | 3.5 | 0.155 (0.173) | 2.07 | 0.996 (0.992) | 13.1 |  |
| d03 | P3 = P2 + audit drop (after reg) | 5 | 0.16 (0.36) | 3.5 | 0.155 (0.173) | 2.07 | 0.996 (0.969) | 13.1 | 1.6 |
| d03 | P4 = P3 + wrap 2cm | 5 | 0.15 (0.30) | 3.2 | 0.067 (0.082) | 2.06 | 0.995 (0.969) | 18.3 | 1.6 |
| d03 | P5a Matthew: cube rough -> discard -> reg -> hull | 5 | 0.29 (0.34) | 4.2 | 0.065 (0.104) | 2.00 | 0.991 (0.926) | 2.2 |  |
| d03 | P5b Matthew: ... -> wrap 2cm | 5 | 0.34 (0.42) | 6.1 | 0.048 (0.056) | 1.96 | 0.987 (0.927) | 2.7 |  |
| d03 | PU uncut reg -> hull cut | 5 | 0.15 (0.36) | 3.5 | 0.155 (0.173) | 2.07 | 0.996 (0.992) | 13.1 |  |


### RealSense SR305, hand-held
Objects: idea 1 n=5, ideas 2-5 n=5. Picture statistics (median over frames): object = 14.2% of valid pixels, 1% of valid pixels are farther than 1 m, 58% of pixels have depth.

**Idea 1: registration on differently cut frames (default drift 0.3 deg + 3 mm per frame)**


**Tracker drift 0.3 deg + 3 mm per frame, 5 objects.** Tracker poses with no registration: m1 median 0.40 deg / 9.8 mm, worst frame 1.41 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.07 (0.25) -> max 0.49 | 0.7 (max 6) | hull&cyl | 0.000 (0.000) | 1.51 | 0.971 (0.950) | 0.92 / 1.00 | 9.9 |
| (b) isolate_subject (today) | 0.22 (0.76) -> max 4.08 | 2.5 (max 30) | hull&cyl | 0.000 (0.000) | 1.61 | 0.971 (0.946) | 0.81 / 1.00 | 4.6 |
| (c) cylinder lock | 0.32 (10.12) -> max 23.67 | 2.5 (max 180) | hull | 0.000 (0.052) | 1.62 | 0.893 (0.772) | 0.00 / 0.89 | 1.3 |
| (d) scaffold hull (fat6 outlines) | 0.16 (0.28) -> max 0.77 | 1.1 (max 9) | hull&cyl | 0.000 (0.000) | 1.54 | 0.972 (0.950) | 0.25 / 1.00 | 1.4 |
| (e) table+object, far room removed (r 0.5 m) | 0.13 (1.87) -> max 6.90 | 4.3 (max 54) | hull&cyl | 0.000 (0.005) | 1.76 | 0.971 (0.950) | 0.85 / 1.00 | 9.1 |

**Idea 2: photo cube as a discriminator**

| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |
|---|---|---|---|---|---|---|---|---|
| hull[fat6] | 100.0% / 98.4% | 7684 / 15219 | 100.0% / 99.0% | 7503 / 17699 | 0.220 (0.319) | 1.76 | 0.997 (0.995) | 24 |
| hull[exact] | 100.0% / 84.8% | 5424 / 12177 | 100.0% / 99.0% | 5138 / 13749 | 0.184 (0.278) | 1.77 | 0.997 (0.995) | 26 |
| hull[auto3] | 99.9% / 61.6% | 4312 / 9111 | 100.0% / 69.8% | 3558 / 9443 | 0.152 (0.273) | 1.79 | 0.997 (0.852) | 27 |
| rough pts d=2cm | 99.7% / 54.7% | 1610 / 6360 | 99.1% / 50.6% | 1604 / 7109 | 0.049 (0.082) | 1.70 | 0.960 (0.890) | 32 |
| hull[fat6]&rough2cm | 99.6% / 54.7% | 1610 / 6325 | 99.1% / 50.6% | 1604 / 7071 | 0.049 (0.082) | 1.70 | 0.960 (0.890) | 63 |
| cylinder lock | 88.8% / 13.7% | 0 / 7171 | 89.6% / 30.0% | 0 / 0 | 0.000 (0.000) | 1.50 | 0.892 (0.774) | 31 |
| isolate_subject | 100.0% / 19.0% | 112611 / 139007 | 100.0% / 19.0% | 112611 / 139007 | 0.809 (0.846) | 1.68 | 0.995 (0.995) | 3 |

Hull build: fat6: median volume 16.97 L, views with no outline 0 of 25, build 290 ms; exact: median volume 15.32 L, views with no outline 0 of 25, build 280 ms; auto3: median volume 15.11 L, views with no outline 0 of 25, build 536 ms

**Idea 3: wrap pass**

| drift | wrap | margin | pass | n | m1 deg med | leak share med (worst) | obj. err mm | completeness med (worst) | wrap ms | polish ms |
|---|---|---|---|---|---|---|---|---|---|---|
| d03 | carve_pass1 | 2 cm | 2 | 5 | 0.06 | 0.223 (0.328) | 1.76 | 0.998 (0.995) | 842 | 123 |
| d03 | carve_pass1 | 2 cm | 3 | 5 | 0.09 | 0.223 (0.329) | 1.74 | 0.998 (0.995) | 730 | 93 |
| d03 | carve_pass1 | 2 cm | 4 | 5 | 0.11 | 0.223 (0.329) | 1.75 | 0.998 (0.994) | 979 | 108 |
| d03 | carve_room | 2 cm | 2 | 5 | 0.07 | 0.927 (0.946) | 1.77 | 0.998 (0.995) | 8809 | 1396 |
| d03 | carve_room | 2 cm | 3 | 5 | 0.06 | 0.927 (0.946) | 1.80 | 0.998 (0.995) | 8082 | 1713 |
| d03 | margin | 1 cm | 2 | 5 | 0.13 | 0.002 (0.003) | 1.67 | 0.998 (0.994) | 5687 | 93 |
| d03 | margin | 1 cm | 3 | 5 | 0.14 | 0.002 (0.004) | 1.74 | 0.998 (0.994) | 6009 | 68 |
| d03 | margin | 1 cm | 4 | 5 | 0.18 | 0.002 (0.004) | 1.75 | 0.998 (0.994) | 5994 | 67 |
| d03 | margin | 2 cm | 2 | 5 | 0.13 | 0.068 (0.091) | 1.77 | 0.998 (0.995) | 5733 | 70 |
| d03 | margin | 2 cm | 3 | 5 | 0.14 | 0.067 (0.089) | 1.78 | 0.998 (0.995) | 5234 | 79 |
| d03 | margin | 2 cm | 4 | 5 | 0.12 | 0.066 (0.087) | 1.79 | 0.998 (0.995) | 5484 | 82 |
| d03 | margin | 3 cm | 2 | 5 | 0.10 | 0.127 (0.149) | 1.77 | 0.998 (0.995) | 4762 | 82 |
| d03 | margin | 3 cm | 3 | 5 | 0.10 | 0.120 (0.149) | 1.80 | 0.998 (0.995) | 5373 | 91 |
| d03 | margin | 3 cm | 4 | 5 | 0.08 | 0.126 (0.149) | 1.80 | 0.998 (0.995) | 4760 | 86 |
| d03 | margin_raw | 2 cm | 2 | 5 | 0.09 | 0.365 (0.466) | 1.77 | 0.998 (0.995) | 2636 | 134 |
| d03 | margin_raw | 2 cm | 3 | 5 | 0.08 | 0.471 (0.567) | 1.78 | 0.998 (0.995) | 2222 | 206 |
| d03 | pass1 (hull) |  | 1 | 5 | 0.07 | 0.220 (0.319) | 1.76 | 0.997 (0.995) | 26 | 0 |

**Idea 5: end-to-end pipelines (default drift)**

| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |
|---|---|---|---|---|---|---|---|---|---|
| d03 | P0 isolate_subject | 5 | 0.22 (0.76) | 2.5 | 0.808 (0.843) | 1.84 | 0.996 (0.973) | 4.6 |  |
| d03 | P1 cylinder | 5 | 0.32 (10.12) | 2.5 | 0.000 (0.154) | 1.71 | 0.893 (0.775) | 1.5 |  |
| d03 | P2 light reg + cube hull | 5 | 0.07 (0.25) | 0.7 | 0.220 (0.319) | 1.76 | 0.997 (0.995) | 10.5 |  |
| d03 | P3 = P2 + audit drop (after reg) | 5 | 0.07 (0.25) | 0.7 | 0.220 (0.319) | 1.76 | 0.997 (0.995) | 10.6 | 0.0 |
| d03 | P4 = P3 + wrap 2cm | 5 | 0.13 (0.21) | 1.3 | 0.068 (0.091) | 1.77 | 0.998 (0.995) | 17.8 | 0.0 |
| d03 | P5a Matthew: cube rough -> discard -> reg -> hull | 5 | 0.14 (0.28) | 0.9 | 0.057 (0.087) | 1.78 | 0.965 (0.911) | 2.7 |  |
| d03 | P5b Matthew: ... -> wrap 2cm | 5 | 0.12 (0.20) | 0.7 | 0.053 (0.060) | 1.78 | 0.964 (0.911) | 3.4 |  |
| d03 | PU uncut reg -> hull cut | 5 | 0.07 (0.25) | 0.7 | 0.220 (0.319) | 1.76 | 0.997 (0.995) | 10.5 |  |


### RealSense D415, hand-held
Objects: idea 1 n=5, ideas 2-5 n=5. Picture statistics (median over frames): object = 9.2% of valid pixels, 13% of valid pixels are farther than 1 m, 66% of pixels have depth.

**Idea 1: registration on differently cut frames (default drift 0.3 deg + 3 mm per frame)**


**Tracker drift 0.3 deg + 3 mm per frame, 5 objects.** Tracker poses with no registration: m1 median 0.40 deg / 9.8 mm, worst frame 1.41 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.07 (0.92) -> max 2.16 | 1.4 (max 22) | hull&cyl | 0.000 (0.000) | 1.50 | 0.969 (0.946) | 0.94 / 1.00 | 13.8 |
| (b) isolate_subject (today) | 0.17 (1.14) -> max 2.20 | 2.7 (max 25) | hull&cyl | 0.000 (0.000) | 1.54 | 0.970 (0.939) | 0.86 / 1.00 | 5.4 |
| (c) cylinder lock | 0.22 (4.42) -> max 17.72 | 1.6 (max 200) | hull | 0.000 (0.085) | 1.62 | 0.915 (0.870) | 0.00 / 0.92 | 1.1 |
| (d) scaffold hull (fat6 outlines) | 0.13 (0.26) -> max 0.58 | 1.3 (max 10) | hull&cyl | 0.000 (0.000) | 1.49 | 0.970 (0.947) | 0.18 / 1.00 | 1.1 |

**Idea 2: photo cube as a discriminator**

| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |
|---|---|---|---|---|---|---|---|---|
| hull[fat6] | 100.0% / 99.2% | 3522 / 5874 | 100.0% / 99.2% | 3458 / 7183 | 0.148 (0.180) | 1.72 | 0.996 (0.993) | 21 |
| hull[exact] | 99.9% / 88.1% | 1949 / 3510 | 100.0% / 99.2% | 1922 / 4765 | 0.088 (0.131) | 1.76 | 0.996 (0.993) | 21 |
| hull[auto3] | 99.9% / 62.0% | 1578 / 2946 | 100.0% / 72.5% | 1370 / 2285 | 0.065 (0.095) | 1.70 | 0.996 (0.865) | 22 |
| rough pts d=2cm | 100.0% / 62.2% | 778 / 2843 | 99.9% / 55.1% | 882 / 3390 | 0.049 (0.075) | 1.84 | 0.985 (0.890) | 23 |
| hull[fat6]&rough2cm | 99.9% / 62.2% | 778 / 2837 | 99.8% / 55.1% | 881 / 3390 | 0.049 (0.075) | 1.84 | 0.985 (0.890) | 44 |
| cylinder lock | 92.8% / 42.8% | 0 / 5408 | 94.8% / 34.3% | 0 / 0 | 0.000 (0.000) | 1.49 | 0.935 (0.773) | 26 |
| isolate_subject | 100.0% / 5.2% | 77800 / 103022 | 100.0% / 5.2% | 77800 / 103022 | 0.862 (0.885) | 1.79 | 0.995 (0.993) | 2 |

Hull build: fat6: median volume 11.19 L, views with no outline 0 of 25, build 291 ms; exact: median volume 9.45 L, views with no outline 0 of 25, build 263 ms; auto3: median volume 9.73 L, views with no outline 0 of 25, build 490 ms

**Idea 5: end-to-end pipelines (default drift)**

| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |
|---|---|---|---|---|---|---|---|---|---|
| d03 | P0 isolate_subject | 5 | 0.17 (1.14) | 2.7 | 0.860 (0.889) | 1.61 | 0.995 (0.964) | 5.4 |  |
| d03 | P1 cylinder | 5 | 0.22 (4.42) | 1.6 | 0.000 (0.295) | 1.50 | 0.915 (0.870) | 1.4 |  |
| d03 | P2 light reg + cube hull | 5 | 0.07 (0.92) | 1.4 | 0.148 (0.180) | 1.72 | 0.996 (0.993) | 14.4 |  |
| d03 | P3 = P2 + audit drop (after reg) | 5 | 0.07 (0.66) | 1.1 | 0.152 (0.180) | 1.72 | 0.996 (0.988) | 14.5 | 2.0 |
| d03 | P4 = P3 + wrap 2cm | 5 | 0.10 (0.37) | 1.3 | 0.064 (0.085) | 1.81 | 0.996 (0.988) | 18.2 | 2.0 |
| d03 | P5a Matthew: cube rough -> discard -> reg -> hull | 5 | 0.14 (0.25) | 1.2 | 0.049 (0.091) | 1.74 | 0.984 (0.918) | 2.2 |  |
| d03 | P5b Matthew: ... -> wrap 2cm | 5 | 0.13 (0.25) | 1.1 | 0.043 (0.054) | 1.69 | 0.986 (0.918) | 2.9 |  |
| d03 | PU uncut reg -> hull cut | 5 | 0.07 (0.92) | 1.4 | 0.148 (0.180) | 1.72 | 0.996 (0.993) | 14.4 |  |


### Kinect v2, TURNTABLE (still camera, room static)
Objects: idea 1 n=4, ideas 2-5 n=4. Picture statistics (median over frames): object = 3.6% of valid pixels, 35% of valid pixels are farther than 1 m, 61% of pixels have depth.

**Idea 1: registration on differently cut frames (default drift 0.3 deg + 3 mm per frame)**


**Tracker drift 0.3 deg + 3 mm per frame, 4 objects.** Tracker poses with no registration: m1 median 0.39 deg / 9.1 mm, worst frame 1.10 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 5.00 (8.55) -> max 14.18 | 62.9 (max 178) | hull | 0.326 (0.544) | 2.83 | 0.877 (0.648) | 0.97 / 0.88 | 26.7 |
| (b) isolate_subject (today) | 0.53 (1.56) -> max 9.70 | 4.8 (max 111) | hull | 0.210 (0.280) | 2.35 | 0.951 (0.879) | 0.44 / 0.95 | 1.2 |
| (f) background_ref (empty scene) | 0.28 (9.60) -> max 16.56 | 4.8 (max 221) | cyl | 0.000 (0.001) | 1.97 | 0.960 (0.866) | 0.00 / 0.96 | 1.3 |
| (c) cylinder lock | 0.15 (0.37) -> max 0.72 | 2.3 (max 9) | hull | 0.198 (0.206) | 1.80 | 0.995 (0.993) | 0.49 / 1.00 | 1.9 |
| (d) scaffold hull (fat6 outlines) | 0.14 (0.47) -> max 0.97 | 1.8 (max 17) | hull&cyl | 0.191 (0.201) | 1.79 | 0.995 (0.993) | 0.23 / 1.00 | 0.9 |

**Idea 2: photo cube as a discriminator**

| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |
|---|---|---|---|---|---|---|---|---|
| hull[fat6] | 99.9% / 97.6% | 1686 / 2460 | 99.9% / 97.6% | 1651 / 2847 | 0.220 (0.347) | 2.22 | 0.962 (0.864) | 16 |
| hull[exact] | 99.9% / 97.6% | 710 / 1276 | 99.9% / 97.6% | 721 / 1401 | 0.114 (0.153) | 2.22 | 0.962 (0.868) | 15 |
| hull[auto3] | 99.9% / 49.0% | 2983 / 5138 | 99.9% / 75.8% | 2852 / 5119 | 0.371 (0.559) | 2.15 | 0.909 (0.862) | 16 |
| rough pts d=2cm | 100.0% / 99.2% | 5993 / 7223 | 100.0% / 100.0% | 5930 / 7223 | 0.431 (0.700) | 2.20 | 0.962 (0.863) | 29 |
| background_ref (empty scene) | 100.0% / 98.6% | 0 / 0 | 100.0% / 98.6% | 0 / 0 | 0.000 (0.001) | 1.97 | 0.960 (0.866) | 3 |
| hull[fat6]&rough2cm | 99.9% / 97.6% | 1686 / 2460 | 99.9% / 97.6% | 1576 / 2847 | 0.206 (0.347) | 2.22 | 0.962 (0.864) | 41 |
| cylinder lock | 99.9% / 97.6% | 5963 / 12193 | 99.9% / 97.6% | 6001 / 7168 | 0.425 (0.708) | 2.20 | 0.962 (0.862) | 19 |
| isolate_subject | 99.9% / 0.0% | 6002 / 7186 | 99.9% / 0.0% | 6002 / 7186 | 0.441 (0.714) | 2.09 | 0.961 (0.862) | 2 |

Hull build: fat6: median volume 10.09 L, views with no outline 0 of 20, build 240 ms; exact: median volume 6.64 L, views with no outline 0 of 20, build 234 ms; auto3: median volume 11.43 L, views with no outline 0 of 20, build 349 ms

**Idea 5: end-to-end pipelines (default drift)**

| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |
|---|---|---|---|---|---|---|---|---|---|
| d03 | P0 isolate_subject | 4 | 0.53 (1.56) | 4.8 | 0.436 (0.576) | 2.29 | 0.950 (0.880) | 1.2 |  |
| d03 | P1 cylinder | 4 | 0.15 (0.37) | 2.3 | 0.486 (0.619) | 1.78 | 0.995 (0.993) | 2.0 |  |
| d03 | P2 light reg + cube hull | 4 | 0.28 (9.60) | 4.8 | 0.000 (0.001) | 1.97 | 0.960 (0.866) | 1.7 |  |
| d03 | P3 = P2 + audit drop (after reg) | 4 | 0.28 (9.60) | 4.8 | 0.000 (0.001) | 1.97 | 0.960 (0.866) | 1.8 | 0.0 |
| d03 | P4 = P3 + wrap 2cm | 4 | 0.21 (7.26) | 4.5 | 0.000 (0.001) | 1.87 | 0.970 (0.864) | 2.1 | 0.0 |
| d03 | P5a Matthew: cube rough -> discard -> reg -> hull | 4 | 0.11 (0.13) | 1.4 | 0.197 (0.205) | 1.80 | 0.995 (0.993) | 2.4 |  |
| d03 | P5b Matthew: ... -> wrap 2cm | 4 | 0.09 (0.10) | 1.1 | 0.297 (0.316) | 1.73 | 0.995 (0.993) | 2.9 |  |
| d03 | PU uncut reg -> hull cut | 4 | 5.00 (8.55) | 62.9 | 0.326 (0.544) | 2.83 | 0.877 (0.648) | 27.1 |  |
| d03 | Pbg background_ref cut -> reg -> fuse | 4 | 0.28 (9.60) | 4.8 | 0.000 (0.001) | 1.97 | 0.960 (0.866) | 1.3 |  |


### RealSense SR305, TURNTABLE
Objects: idea 1 n=4, ideas 2-5 n=4. Picture statistics (median over frames): object = 14.4% of valid pixels, 2% of valid pixels are farther than 1 m, 55% of pixels have depth.

**Idea 1: registration on differently cut frames (default drift 0.3 deg + 3 mm per frame)**


**Tracker drift 0.3 deg + 3 mm per frame, 4 objects.** Tracker poses with no registration: m1 median 0.39 deg / 9.1 mm, worst frame 1.10 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 3.30 (6.41) -> max 14.07 | 32.2 (max 111) | hull&cyl | 0.159 (0.513) | 2.83 | 0.934 (0.655) | 0.95 / 0.92 | 24.7 |
| (b) isolate_subject (today) | 0.19 (2.45) -> max 8.46 | 2.0 (max 63) | hull | 0.132 (0.135) | 2.01 | 0.997 (0.996) | 0.42 / 1.00 | 1.4 |
| (f) background_ref (empty scene) | 0.49 (8.94) -> max 17.70 | 3.5 (max 110) | cyl | 0.000 (0.000) | 1.67 | 0.998 (0.984) | 0.00 / 1.00 | 1.5 |
| (c) cylinder lock | 0.12 (0.35) -> max 0.64 | 1.4 (max 4) | hull&cyl | 0.135 (0.142) | 1.77 | 0.998 (0.998) | 0.44 / 1.00 | 2.0 |
| (d) scaffold hull (fat6 outlines) | 0.25 (0.62) -> max 0.88 | 2.0 (max 6) | hull&cyl | 0.127 (0.134) | 1.76 | 0.998 (0.998) | 0.29 / 1.00 | 1.5 |

**Idea 2: photo cube as a discriminator**

| method | recall med / worst (tracker poses) | leak px med / worst (tracker poses) | recall med / worst (registered poses) | leak px med / worst (registered) | m2 leak share | m2 obj. err mm | m3 completeness med (worst) | cut ms/frame |
|---|---|---|---|---|---|---|---|---|
| hull[fat6] | 100.0% / 99.0% | 6761 / 16717 | 100.0% / 99.0% | 6879 / 18598 | 0.289 (0.333) | 1.95 | 0.998 (0.997) | 26 |
| hull[exact] | 99.9% / 90.1% | 4640 / 14096 | 100.0% / 99.0% | 4755 / 15591 | 0.245 (0.289) | 2.03 | 0.998 (0.997) | 26 |
| hull[auto3] | 99.8% / 68.1% | 18382 / 44832 | 99.9% / 72.4% | 19366 / 43303 | 0.457 (0.568) | 1.98 | 0.998 (0.863) | 24 |
| rough pts d=2cm | 100.0% / 99.9% | 34613 / 48614 | 100.0% / 100.0% | 34752 / 48879 | 0.419 (0.479) | 2.11 | 0.998 (0.997) | 63 |
| background_ref (empty scene) | 99.9% / 88.2% | 0 / 0 | 99.9% / 88.2% | 0 / 0 | 0.000 (0.000) | 1.69 | 0.998 (0.997) | 4 |
| hull[fat6]&rough2cm | 100.0% / 99.0% | 4674 / 10310 | 100.0% / 99.0% | 4698 / 11029 | 0.130 (0.142) | 2.06 | 0.998 (0.997) | 84 |
| cylinder lock | 100.0% / 99.0% | 34848 / 61406 | 100.0% / 99.0% | 33651 / 45951 | 0.410 (0.469) | 2.11 | 0.998 (0.997) | 29 |
| isolate_subject | 100.0% / 4.1% | 26637 / 47149 | 100.0% / 4.1% | 26637 / 47149 | 0.422 (0.487) | 2.05 | 0.997 (0.995) | 3 |

Hull build: fat6: median volume 13.60 L, views with no outline 0 of 20, build 271 ms; exact: median volume 11.71 L, views with no outline 0 of 20, build 298 ms; auto3: median volume 24.41 L, views with no outline 0 of 20, build 509 ms

**Idea 5: end-to-end pipelines (default drift)**

| drift | pipeline | n | m1 deg med (worst) | m1 mm med | m2 leak share med (worst) | m2 obj. err mm | m3 completeness med (worst) | m4 total compute s (median) | frames dropped |
|---|---|---|---|---|---|---|---|---|---|
| d03 | P0 isolate_subject | 4 | 0.19 (2.45) | 2.0 | 0.422 (0.487) | 2.05 | 0.997 (0.995) | 1.4 |  |
| d03 | P1 cylinder | 4 | 0.12 (0.35) | 1.4 | 0.437 (0.624) | 1.80 | 0.998 (0.998) | 2.3 |  |
| d03 | P2 light reg + cube hull | 4 | 0.19 (2.45) | 2.0 | 0.132 (0.135) | 2.01 | 0.997 (0.996) | 2.0 |  |
| d03 | P3 = P2 + audit drop (after reg) | 4 | 0.19 (2.45) | 2.0 | 0.132 (0.135) | 2.01 | 0.997 (0.996) | 2.1 | 0.0 |
| d03 | P4 = P3 + wrap 2cm | 4 | 0.23 (2.69) | 2.0 | 0.225 (0.252) | 1.98 | 0.997 (0.996) | 2.8 | 0.0 |
| d03 | P5a Matthew: cube rough -> discard -> reg -> hull | 4 | 0.12 (0.36) | 1.3 | 0.135 (0.142) | 1.76 | 0.998 (0.998) | 3.8 |  |
| d03 | P5b Matthew: ... -> wrap 2cm | 4 | 0.13 (0.34) | 1.4 | 0.231 (0.252) | 1.79 | 0.999 (0.998) | 4.7 |  |
| d03 | PU uncut reg -> hull cut | 4 | 3.30 (6.41) | 32.2 | 0.335 (0.552) | 2.76 | 0.926 (0.656) | 25.3 |  |
| d03 | Pbg background_ref cut -> reg -> fuse | 4 | 0.49 (8.94) | 3.5 | 0.000 (0.000) | 1.67 | 0.998 (0.984) | 1.5 |  |


### Noise sensitivity runs (idea 1 only, 2-3 objects each, hand-held)

**SR305 with sigma 2 mm Z^2**


**Tracker drift 0.3 deg + 3 mm per frame, 3 objects.** Tracker poses with no registration: m1 median 0.37 deg / 9.8 mm, worst frame 1.10 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.09 (0.11) -> max 0.21 | 0.9 (max 5) | hull&cyl | 0.000 (0.000) | 1.44 | 0.970 (0.951) | 0.94 / 1.00 | 11.4 |
| (b) isolate_subject (today) | 0.20 (0.27) -> max 0.98 | 1.6 (max 7) | hull&cyl | 0.000 (0.000) | 1.37 | 0.971 (0.947) | 0.82 / 1.00 | 2.3 |
| (d) scaffold hull (fat6 outlines) | 0.24 (0.28) -> max 0.65 | 2.1 (max 6) | hull&cyl | 0.000 (0.000) | 1.42 | 0.970 (0.951) | 0.31 / 1.00 | 1.5 |

**SR305 with sigma 8 mm Z^2**


**Tracker drift 0.3 deg + 3 mm per frame, 3 objects.** Tracker poses with no registration: m1 median 0.37 deg / 9.8 mm, worst frame 1.10 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 0.53 (0.80) -> max 1.75 | 6.4 (max 21) | hull&cyl | 0.000 (0.133) | 2.46 | 0.972 (0.773) | 0.86 / 1.00 | 11.6 |
| (b) isolate_subject (today) | 0.65 (1.91) -> max 4.80 | 4.8 (max 36) | hull&cyl | 0.000 (0.000) | 2.35 | 0.971 (0.951) | 0.76 / 1.00 | 5.4 |
| (d) scaffold hull (fat6 outlines) | 0.21 (0.67) -> max 1.83 | 1.1 (max 19) | hull&cyl | 0.000 (0.000) | 2.01 | 0.973 (0.951) | 0.31 / 1.00 | 1.8 |

**D415 with sigma 10 mm Z^2**


**Tracker drift 0.3 deg + 3 mm per frame, 2 objects.** Tracker poses with no registration: m1 median 0.39 deg / 10.3 mm, worst frame 1.10 deg / 18.5 mm.

| registered on | m1 deg med (worst frame) | m1 mm med (worst) | best final cut | leak share med (worst) | obj. err mm | completeness med (worst) | leak/compl. with no final cut | reg time s |
|---|---|---|---|---|---|---|---|---|
| (a) uncut, room in (<= range limit) | 4.84 (9.22) -> max 21.38 | 47.4 (max 219) | hull&cyl | 0.091 (0.182) | 3.38 | 0.881 (0.772) | 0.83 / 0.94 | 12.3 |
| (b) isolate_subject (today) | 3.26 (3.41) -> max 11.32 | 34.5 (max 93) | hull&cyl | 0.101 (0.151) | 3.51 | 0.754 (0.611) | 0.44 / 0.76 | 1.8 |
| (d) scaffold hull (fat6 outlines) | 1.46 (2.17) -> max 8.46 | 14.5 (max 45) | hull&cyl | 0.020 (0.040) | 3.30 | 0.903 (0.816) | 0.12 / 0.92 | 1.6 |



## 13. What this model cannot say (summary)

- Real sensors: only resolution, FOV, range, a quadratic or native noise sigma and quantisation are modelled. Real structured-light/stereo holes, multipath, temperature drift, motion blur, and the Kinect's flying pixels beyond the simulator's recipe are not.
- Colour: no pictures. The outlines, the edge snapping and every colour-ICP / feature-matching benefit of the real pipeline (which would help the plane-dominated cuts) are unsimulated.
- Tracker: drift is a random walk of small steps; real failures (slips, lost track, scale error) are not modelled, and the cube's pose error is independent of the scan drift.
- Registration here is geometry-only point-to-plane ICP with a robust kernel and step gates written by me. The app uses colour ICP, picture features and different checks; absolute m1 values would differ, and the plane-sliding failures of the sphere cut and the wide-room cuts might shrink with colour.
- Objects: ellipsoid and box piles on a flat table. No hollow, thin, shiny or black objects, no hands.
- Timings are single-thread on this container's cores, not on a 7th-gen i3. Ratios are more trustworthy than seconds.
- Small n: 3-8 objects per cell, 2 for the sweeps. Medians of 2-5 objects are not statistics.
- "Wrap" is a KD-tree distance, "fusion" is a point merge, "m2 leak" counts the table near the base as room.

## 14. Doubtful or wrong things found in the existing modules and docs

1. **`tools/kinect_scene_sim.py` lets the camera enter the furniture and has no minimum range.** My probe: the checkpoint-bench orbit (height 0.28-0.36 m, radius 0.7-0.85 m) at 240 deg puts the camera inside the chair box (median depth 112 mm, 0 object pixels). Frame 16 of yesterday's 24-frame checkpoint runs was therefore garbage, and anything within 0.5 m (a chair top 8 cm from the lens) is rendered although a Kinect v2 returns nothing there. That broke `isolate_subject` in my first test (it locks onto the 8 cm surface). My wrapper clips depth at the sensor minimum and removes any furniture box the orbit passes through (3 of 8 Kinect v2 objects needed it).
2. **`tools/kinect_scene_sim.py` noise**: the corner term divides by hard-coded 256 and 212 pixels, so it is only right for 512x424. (Irrelevant to my sensors, which replace the noise model, but a trap for the next person.)
3. **`docs/target-locking.md` and `docs/picture-cube-scaffold.md` measured on a 70 deg arc, next to the designation/front-cube view.** Over a full 360 deg orbit the cylinder lock keeps 91-93% of the object in the median and 22% in the worst frame (yesterday: 98% / 85%), and misses the object's back (completeness 0.83-0.94). The scaffold looks better in a 70 deg arc than all around (thin outlines worst recall 31% here).
4. **`docs/picture-cube-scaffold.md` says the follow-up cleanup (`_clean`) is untried**, but `tools/scaffold_bench.py` applies `TL._clean` after the hull. The reported leak/recall include it. (My runs use it too and show the no-clean variant: it changes leak by under 1%.)
5. **`docs/checkpoint-check.md`**: "79% pose, 100% spoiled" used the truth mask (and for spoiled frames a rectangle that keeps the spoil); the app's real cut removes the spoil. With real cuts: 0-33% pose, 0% spoil; false names on clean runs 1.3-5 per run before registration. Also the sabotaged hand patch is at 0.35 m, below the Kinect's range.
6. **`tools/lock_bench.py`: `isolate_subject` recall changes with drift (98.3% exact vs 17.5% drifting in `docs/lock-bench-results.txt`)** although `isolate_subject` never uses the pose. I did not find the cause (the drift runs draw different random objects because `small_motion` consumes the same generator); in my runs the isolate recall is pose-independent. Treat that table row as not reliable.
7. `scantastic.register_and_merge` pairs frame 0 with every later frame as a loop candidate; on a 360 deg orbit most of those pairs have almost no overlap (their ICP accepts or rejects by the fitness and rmse checks). I used a smaller set of closures (skip-2 and last/first); I did not test the app's full set.
8. In my own code (so it can be checked): ICP robustness needed a Tukey kernel and step gates, without which the object-only registrations had single failed steps of 12-160 deg. The app's colour ICP would behave differently.

## 15. Files

- `tools/pipeline_sim.py` (experiments, PARAMS imported from `tools/pipeline_params.py`), `tools/pipeline_lib.py` (scene, sensors, cuts, registration, fusion, wraps, audit), `tools/pipeline_params.py` (every assumed number, SENSORS), `tools/pipeline_extra.py` (wrap without polish), `tools/pipeline_report.py`, `tools/pipeline_compose.py`, `tools/pipeline_text_head.md`, `tools/pipeline_text_tail.md`
- `results/pipeline_results.json` (aggregated tables + raw per-object rows), `results/RESULTS_pipeline.md`, `results/fig1_registration_by_cut.png`, `results/fig2_pipeline_error.png`, `results/run_all.sh`, logs `results/run*.log`, `results/extra_nopolish*.json`
- Reproduce: `python tools/pipeline_sim.py A SENSOR hand|turn N full|mid|lite|reg`, then `python tools/pipeline_report.py winner TAG`, `python tools/pipeline_sim.py B ...`, `python tools/pipeline_report.py report`, `python tools/pipeline_compose.py`. The Kinect v2 scenes for objects 0, 1, 2, 4, 6 were first built by an earlier version of `build_scene` (same objects and orbits, different noise draws), so a rebuild gives the same shapes but not bit-identical noise.
