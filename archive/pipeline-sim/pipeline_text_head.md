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

{{CROSS_REG}}

Fig 1: `results/fig1_registration_by_cut.png` (the last two groups are the turntable runs; the uncut turntable bars run off the top).

### Kinect v2 in detail, both drift levels ("registered on" gives m1; the other columns apply the best final cut, chosen by leak + (1 - completeness))

{{V2_IDEA1}}

Reading it:
- **Room in wins registration** at both drift levels and on every sensor; at 0.8 deg + 8 mm per frame it stays at 0.03 deg while the tracker alone is 1.6 deg. Cut registrations remove most but not all drift (hull 0.19, cylinder 0.37, isolate 1.59 deg).
- **Why (my reading, not separately tested)**: in hand-held mode the walls and floor are rigid with the object, so they pin rotation tightly (0.03-0.15 deg). The table plane alone does the opposite: the (e) cut "table + object, far room removed" (sphere) was the worst on Kinect v2 (1.7 deg median, 31 mm), because a textureless plane lets ICP slide along it and the small object is the only in-plane constraint. So it is the *far* structure (walls, corners) that helps, not "any room".
- **Today's `isolate_subject` is not a good registration cut**: its window follows the camera, so the table it keeps differs between neighbouring frames (0.5-0.9 deg on Kinect v2/v1) and on some objects it picked the wrong surface (completeness 0.000 in the worst Kinect v2 case; I did not look into why).
- **Cylinder lock**: median fine, but worst frames 3.9-24 deg on all four sensors. It is designated from the front; in the one case I inspected it cut the back views down to about 1,000 pixels (from 4,000-5,000), probably because the front view underestimates the object's depth, and ICP then mis-registered them.
- **Cost**: room-in registration is about 10x slower than hull or cylinder (10-14 s against 1.1-1.4 s for 24 frames).
- Best final cut for room-in frames: hull AND cylinder.

### What does the cube add after registration?

{{CROSS_CUBE}}

## 4. Idea 2: the photo cube as a cheap first roughing pass (Kinect v2, default drift, 8 objects)

Recall and leak are `lock_bench.score` per frame, once with the tracker's drifted poses (usable before registration) and once with the registered poses. m2/m3 use the registered poses.

{{V2_IDEA2}}

- **Scaffold hull, painted outlines**: recall 99.9% (worst 94-96%) at exact or 6 px fat outlines, but 11-21% of the model is room (hull plus margin plus outline tolerance). 4 px thin outlines: leak drops (0.04) but the worst frame's recall falls to 31% with tracker poses.
- **Automatic outlines (no painting, `target_lock` designation in each cube view)**: this is the weak spot. Plain auto: recall median 94.1%, worst 33.2% (tracker poses), 54.2% registered, completeness 0.959. With 3 px grown: median 99.8% but worst 54.6%/56.2%. Reason: the designated cluster is cut at depth steps and above the plane, so it loses rims and low parts, and in some views the designation picks a part of the object. Usable when a person can review the hull; not safe unattended. Failures to designate at all: 0 of 40 views in this run.
- **Rough point model (2b)**: discard distance 2 cm is the sweet spot: leak share 0.037, completeness 0.934, recall median 99.8% with tracker poses but worst 55% (late frames under drift); 1 cm loses recall (87% median, worst 14%); 4 cm lets room through (0.157). Runs in about 12 ms a frame.
- **Intersection of hull and rough model** adds nothing over the rough model alone here (0.037 / 0.934), because the rough model is already tighter.
- **Cylinder lock**: leak 0, but completeness 0.83 and recall 91-93% (worst 22%) over a full orbit. Yesterday's 98%/85% was measured on a 70 deg arc next to the designation view (section 10).
- `isolate_subject`: leak share 0.925; completeness 0.969 only because it keeps everything.

What this model cannot say (idea 2): real hand painting and edge snapping (the simulator has no colour; outlines are the truth mask with scripted errors); real cube poses (here an independent random error; in the app they come from the same tracker, so cube error would be correlated with the scan's drift); objects with hollows, thin parts, black or shiny surfaces; hands in the cube pictures.

## 5. Idea 3: "wrap voxels around the object" (Kinect v2, default drift, 8 objects)

Pass 1 = room-in registration + hull cut. "margin" = re-cut every light-cut frame to within the margin of the first-pass model after stripping points within 8 mm of the table plane and keeping the largest 1.2 cm cluster; "margin_raw" skips that cleanup; "carve_pass1" carves the first-pass points by free space (2 cm, 2 votes); "carve_room" carves all frame points (the room too). Each pass does one polish and re-fuses. Times are single-thread ms for all 24 frames; the wrap re-cuts the uncut-size frames (about 50k points each), which is why it costs seconds; cutting from the hull-cut frames would be cheaper (not tested).

{{V2_IDEA3}}

Same re-cut but **keeping the registered poses (no polish)**, several sensors:

{{V2_EXTRA}}

- Pass 2 with a 1 cm margin: leak 0.206 -> 0.000, completeness unchanged. 2 cm: 0.049. 3 cm: 0.111.
- **Without the polish (poses kept) a 1 cm wrap gave leak 0.000-0.002 and the same completeness on all four sensors** (table above), with pose error unchanged. That is the form I would use.
- **Pass 3 adds nothing** (leak and completeness the same to the third decimal) and the pose error creeps up (0.26 -> 0.31 -> 0.36 deg over passes 2-4).
- **The first model must be object-only.** With the raw first model the wrap made things worse (0.302-0.383) than pass 1 (0.206).
- **Free-space carving cannot discriminate room from object**: carving all points left 0.952 leak; carving the first-pass points changed nothing (0.210). Room surfaces are real surfaces every frame saw; carving only removes phantoms (flying pixels, misregistered doubles), and on this data there were few.
- The polish pass after a wrap lowers pose quality (0.03 deg room-in -> 0.26-0.43 deg) because it re-registers object-only frames. Keeping the poses removes that cost.

What this model cannot say (idea 3): a real voxel grid (KD-tree distance is used, equivalent to a dilated occupancy up to voxel rounding), colour-based space carving (Kutulakos-Seitz), TSDF fusion, hollow objects where a wrap could close or open cavities.

## 6. Idea 4: checkpoint audit inside the pipeline (Kinect v2, 3 objects x 2 victims x 2 sabotages)

Checkpoints = the four side cube views (with their 0.5 deg + 5 mm pose error). "truth" = yesterday's baseline cut (truth mask, and for the spoiled frame a rectangle that keeps the spoil). Others use the cut the pipeline would use. "pre" = after tracking, before registration, poses with accumulated drift; "post" = after the room-in registration.

{{V2_IDEA4}}

- **Yesterday's result does not survive a real cut.** With the truth cut, spoiled frames were found 50-67%; with the cylinder, hull or isolate cut 0%: the cut had already thrown away the hand patch and scrambled pixels, and it also keeps the model clean. (Yesterday's 100% on spoiled frames used a rectangle truth mask that deliberately kept the spoil.)
- **Pose jumps** (3 deg + 25 mm) were found 0-33% and, more importantly, **registration removes them** (m1 unchanged with or without the sabotage), so there was nothing left to find after registration.
- **Placement (i), before registration** names 1.3 (hull), 3.7 (truth) or 5.0 (cylinder) frames wrongly on a CLEAN run (0 with the isolate cut, which also finds 0-33%), because accumulated drift makes late frames disagree with the checkpoints. Dropping them cost completeness in the worst case (0.80 -> 0.64).
- **Placement (ii), after registration** is quiet (0 wrong names with every cut) but also found nothing worth dropping. In the end-to-end runs (idea 5) it dropped 1.6-2.0 clean frames per run on average on Kinect v2, v1 and D415 (0.0 on SR305) and changed nothing in leak or completeness.
- Verdict: in this simulator the audit does not pay once there is a cut and a registration; its value would be for failures the simulator does not produce (a tracker that slips by tens of degrees, an object bumped). Detection for the bump case was not retested.

What this model cannot say (idea 4): real tracker failure modes (the sabotage is one frame with 3 deg + 25 mm; ICP can absorb that, a 30 deg slip it may not), a bumped object, the hand in a real depth frame (a flat patch at 0.35 m is below the Kinect minimum range, so a real sensor would return zeros there), and n is small (6 cases per cell, 3 objects).

## 7. Idea 5: full pipelines (Kinect v2; default and 0.8 deg + 8 mm drift)

P0 today. P1 designate -> cylinder. P2 register on room-in frames, hull cut with registered poses. P3 = P2 + audit drop after registration; P3b = audit before registration. P4 = P3 + 1-3 cm wrap (with the polish pass; see section 5, keeping poses is better). **P5 = Matthew's order exactly**: cube -> rough point model -> discard far points (before registration) -> register -> scaffold hull -> wrap around the first-pass object (5a without wrap, 5b with). P6 (a step I added): after room-in registration use hull AND rough-model gate, audit, then object-only wrap. PU = room-in registration -> hull cut (same as P2).

{{V2_IDEA5}}

Per-stage time in ms, median over objects, default drift, single thread:

{{V2_STAGES}}

(Totals in the table add every stage. The wrap's 3 s is the KD-tree re-cut of uncut-size frames. `reg_chain` dominates room-in registration; the cut registrations are about 8x cheaper.)

Across sensors, default drift:

{{CROSS_PIPES}}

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

{{CROSS_REG}}

- **Room-in registration collapses**: Kinect v2 5.0 deg / 63 mm, SR305 3.3 deg / 32 mm, against 0.39 deg for the tracker alone. The static room tells ICP "no motion". Confirmed.
- **`background_ref` as the first stage: confirmed for the model** (cut at 0.000 leak, recall 99.9-100%, completeness 0.96 Kinect v2 / 0.998 SR305, 1.2-1.5 s). The cube or hull adds nothing on top of it (identical numbers in the "what does the cube add" table). Hull-only or cylinder-only models keep the turntable disc and some table (leak 0.2-0.5).
- **But registering on the `background_ref` cut is not the best registration**: median 0.28 / 0.49 deg and one failed frame of 9.6 / 8.9 deg. The cylinder (0.12-0.15 deg) and the hull (0.14-0.25) registered best, and Matthew's rough-model order (P5a) gave 0.11-0.12 deg. (The tracker pose is already in the object frame, so the cylinder and the hull sit exactly where they should.) A sensible turntable chain: `background_ref` -> final cut; cylinder/rough-model cut -> registration.
- Wide-FOV Kinect v2 and narrow SR305 behaved alike here, because the effect is about the static room, not the FOV. `background_ref` model noise floor is Kinect-v2-specific; it worked on SR305 data too (its tolerance follows each pixel's measured jitter).
- The designation (cylinder lock) in turntable mode can swallow the turntable disc (one inspected SR305 case: 41 cm wide for an object 16 cm tall), and its leak is 0.44-0.49.

What this model cannot say (turntable): a real turntable (axis wobble, step error, shiny disc), lighting or shadows, things that move in the room, an empty-scene reference that goes stale.

## 10. Idea 6: sensitivity (Kinect v2, 2 objects only: indicative, not statistics)

Hull cut after room-in registration unless stated. Completeness medians of 0.900 here are the mean of the two objects (0.99 and 0.80).

{{V2_IDEA6}}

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

{{SENSOR_BLOCKS}}
