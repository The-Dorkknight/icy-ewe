# Which scan ideas are practical, and where they go in the pipeline (any depth scanner)

*Scantastic add-on 0.6.0-wip research note, 15 Dec 2026. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0 (source-available).*
*Research and write-up: Opus. Simulations: a Sonnet agent, checked by Opus (one case re-run and reproduced; table rows spot-checked against the raw data).*

**Every measured number here comes from MADE-UP pictures** (a ray-cast simulator of a room, a table and invented objects). No real scanner,
no real tracker, no colour pictures, no real hand painting. Four sensor profiles were simulated from published figures; where a figure is not
published it is an assumption and is marked. Full tables: `docs/research/pipeline-results.md` (the agent's report).

## The short version

- **Yes to multipass.** As in Twoo STEP, cheap roughing first and refinement last works. The order matters, and the order is different for hand-held and turntable scans.
- **Hand-held (camera moves, object stays put), every sensor tested:**
  - **Register with the room left in, and cut only for the final model.**
  - The table, walls and floor move rigidly with the object, so they are free tracking help.
  - Microsoft's Kinect Fusion guidance says the same: a moving sensor over a static scene "is much more robust as there is a larger amount of varied data for camera tracking".
- **Turntable (camera still, object turns): the opposite.**
  - The still room tells the alignment "nothing moved", and room-in alignment collapsed (3-5 degrees median error).
  - Here the empty-scene reference is the first stage for the model.
- **The best final cut is the picture-cube hull AND the designated cylinder together**, then a 1 cm "wrap" around the first object-only model. That gives about zero room and 96-99 % completeness on all four sensors.
- **Your order (cube -> rough model -> discard -> align -> hull -> wrap) is the best cheap pipeline.** It takes about 2 s against 11-15 s, with 3-4 % room and 95 % completeness. It is ideal as a **Draft** mode. It breaks when tracker drift is large.
- **The checkpoint audit did not earn its place.** Once there is a real cut and an alignment, the cut has already removed spoiled pixels and the alignment has already fixed pose jumps. Park it.

## Verdict per idea

| Idea | Practical? | Where it goes | Evidence (made-up data) |
|---|---|---|---|
| Low-res empty-scene reference (`background_ref.py`) | Yes, cheap (about 1.2-1.5 s for a whole scan) | **Turntable only: first stage, for the model cut.** Not for alignment. Useless hand-held (no still background) | Turntable model: 0.000 room, 96-99.8 % completeness. Aligning on its cut frames had single bad frames of 9-18 degrees, so align on the cylinder or hull cut instead (0.12-0.25 degrees) |
| Designate + cylinder lock (`target_lock.py`) | Yes, very cheap | **Designation** (centres and sizes the cube), and **half of the final cut** (AND with the hull). Not the only cut, not the alignment cut | Over a full 360-degree orbit it keeps 91-93 % (worst frame 22 %): it is chosen from the front and underestimates depth. AND with the hull: 0 room. Turntable: can swallow the disc |
| Picture cube / voxel hull (`scaffold.py`) | Yes with **painted, generous** outlines; about 0.3-0.4 s to build | **Final cut** (AND cylinder), and the source of the **rough model** in Draft mode | Hull alone leaves 15-22 % room (table near the base sits inside any hull) on every sensor. Automatic outlines (no painting): median fine, worst frames 33-56 %, **not safe unattended** |
| "Rough model" discriminator (your cube-first idea) | Yes, cheapest of all (about 12 ms a frame) | **Draft mode first stage**, before alignment | Discard points more than 2 cm from the 5-view rough model: 3.7 % room, completeness 0.93; 1 cm is too tight, 4 cm too loose |
| Voxel wrap around the object | Yes, in one form only | **Last stage**: re-cut within 1 cm of the first object-only model (table stripped, largest cluster), **keeping the poses** | Room 0.21 -> 0.000-0.002 on all four sensors with no completeness loss. With a re-polish afterwards, poses got worse (0.03 -> 0.3 degrees). A 3rd pass adds nothing. Without the table strip it made things worse |
| Free-space carving (depth rays empty the voxels they pass through) | Works, but **not for this job** | Leave it to the TSDF fusion the app already has | The room is real surface every frame saw, so carving cannot tell it from the object (room 0.21 -> 0.21). It only removes phantoms (flying pixels, doubled surfaces) |
| Checkpoint audit (`checkpoint_check.py`) | Works in principle; **did not pay here** | Parked. At most a warning light for huge slips | With real cuts: 0-33 % of pose jumps found before alignment, 0 % after (the alignment had fixed them); 0 % of spoiled frames (the cut had removed the spoil); up to 5 clean frames wrongly named per run before alignment |
| Loose high-quality photos | Probably yes, **for colour, not shape** | After meshing: colour/texture stage | Not simulated (no colour). Route: pose from feature matches against the nearest RGBD frame (PnP), then Open3D's colour-map optimisation (Zhou and Koltun 2014), which refines each photo's pose and warp against the mesh |

## Recommended pipelines

**Hand-held, Draft (cheap, any sensor; about 2 s of compute in the test, so expect a few times that on a 7th-gen i3):**
1. Picture cube: 5 RGBD views, generous painted outlines. Designate the object (cylinder) in the front view.
2. Rough model = the 5 views cut by their outlines.
3. Discard every scan frame's points farther than 2 cm from the rough model.
4. Align the remaining (object-only) frames.
5. Final cut: hull. Then wrap 1-2 cm around the object-only model.

*Results:* 0-3 % room, 93-95 % completeness. *Limit:* above about 0.8 degrees + 8 mm of drift per frame it loses parts (worst object 61 %).

**Hand-held, Fine (accurate; about 11-15 s in the test, about 10x Draft):**
1. Align the frames with the room in (within the sensor's range).
2. Final cut: hull AND cylinder, placed with the aligned poses.
3. Wrap 1 cm around the object-only model, keeping the poses (no re-polish).

*Results:* pose error 0.03-0.15 degrees, about 0 % room, 96-99 % completeness. This is the same split as Twoo STEP: the Draft is the roughing pass, the Fine is the refinement.

**Turntable (still camera), any sensor:**
1. Record the empty scene. `background_ref` cuts the frames for the model.
2. Align on cylinder- or hull-cut frames, never room-in.
3. Fuse.
4. Optional 1 cm wrap.

## Does it depend on the scanner?
Four profiles were tested:

| Sensor | Resolution | Field of view | Range |
|---|---|---|---|
| Kinect v2 (time of flight) | 512x424 | 70x60 degrees | 0.5-4.5 m |
| Kinect v1 (structured light) | 640x480 | 57x43 degrees | |
| RealSense SR305 (coded light) | 640x480 | 69x54 degrees | 0.2-1.5 m |
| RealSense D415 (active stereo) | simulated at 640x360 | 64x41 degrees | from 0.45 m |

- **The final-model room problem is the same on all of them.** The table near the base stays inside any envelope: 15-22 % of a hull-only model. A narrow, close sensor does **not** make the cube and wrap unnecessary.
- **Far room matters for alignment, and that does depend on the sensor:**
  - SR305: almost none beyond 1 m (0.8 % of pixels), so even today's cut aligns tolerably on it.
  - D415: 13 %. Kinects: about 30 %.
- **Noise can flip "align with the room in".** With an assumed SR305 noise of 8 mm x Z^2, the hull-cut alignment beat room-in (0.21 against 0.53 degrees). With a D415 at 10 mm x Z^2 everything aligned badly.
  - The SR305 noise is **not published**. The D415's ±2 % is only a datasheet upper bound.
  - So **measure each device's noise once**, then let the app choose room-in or hull-cut alignment from it.

## What changed from yesterday's notes (corrections)
1. **The cylinder lock was too rosy.** Yesterday's 98 % / worst 85 % was measured on a 70-degree arc next to the designation view. Over a full orbit: 91-93 %, worst frame 22 %. It cannot be the only cut.
2. **The checkpoint audit was flattered.** "79 % of pose jumps, 100 % of spoiled frames" used the true object outline as the cut, and for spoiled frames a rectangle that kept the spoil. With the app's real cuts it finds little that alignment and cutting have not already handled.
3. **The simulator let the camera drive into furniture and showed surfaces nearer than the Kinect's 0.5 m minimum.** Frame 16 of yesterday's 24-frame checkpoint runs was garbage. The new runs clip at each sensor's range and move furniture out of the camera's path.
4. **The scaffold note said the speck clean-up was untried.** It was in fact applied; it changes the room share by under 1 %.
5. **GrabCut (for snapping painted outlines to edges) is not a patent worry.** Google Patents lists US 7,660,463 as expired (its note: not a legal opinion).
6. **One row in the cylinder-lock results is not comparable with the others.** The drift rows of `lock-bench-results.txt` draw different random objects, because the drift steps use the same random generator. So the "today's cut 17.5 %" row there cannot be compared with the 98.3 % row.

## Why these results are believable, and why they might not hold
- **Supported by the literature:**
  - Room-in alignment for a moving camera: Microsoft Kinect Fusion guidance.
  - "One missed outline removes real object" for hulls (Landabaso et al. 2006: a 2D miss always propagates to 3D). Hence the "one view may disagree" rule and generous painting.
  - The audit's core test is Merrell et al.'s free-space violation (ICCV 2007). It is sound, but needs good cuts to be useful.
- **Not modelled:**
  - Colour and picture features (the app's tracker and colour ICP use them).
  - Real tracker slips and a bumped object (the audit's remaining use case).
  - Stereo holes on plain surfaces, multipath on Kinect v2 walls, people moving in the room.
  - Hollow, thin, shiny or black objects.
- **Room-in alignment needs a busy room.** In a bare room with plain walls, it may slide.
- **Sample sizes are small** (3-8 objects per case, 2 for the sensitivity sweeps). Times are single-thread on this container, not on a 7th-gen i3. Ratios are more trustworthy than seconds.

## What to measure on real hardware first (cheapest decisive tests)
1. **Room-in vs cut alignment, hand-held:** the same 24 frames of a real object, aligned both ways, with the "doubled surface" checked. This decides the Fine pipeline.
2. **Each scanner's noise:** a flat wall at 0.5, 1 and 1.5 m, 30 frames each. This settles the SR305/D415 assumptions and sets room-in vs cut.
3. **Painted outline time and quality:** how long 5 generous outlines take, and whether edge snapping (GrabCut or your Image to Sketch edges) keeps them on the safe (fat) side.
4. **Turntable:** an empty-scene reference + cylinder-aligned scan of a mug, checking the disc is gone.

## Sources
- Microsoft, Kinect Fusion (Kinect for Windows 1.8 documentation): https://learn.microsoft.com/en-us/previous-versions/windows/kinect-1.8/dn188670(v=ieb.10)
- Merrell et al., "Real-time visibility-based fusion of depth maps", ICCV 2007: https://paulmerrell.org/wp-content/uploads/2021/06/Merrell_DepthMapFusion07.pdf
- Landabaso, Pardàs, Casas, "Reconstruction of 3D shapes considering inconsistent 2D silhouettes", 2006: https://imatge.upc.edu/web/sites/default/files/pub/cLandabaso06a.pdf
- Shape from silhouettes lecture notes (Utah CS6320): https://www.sci.utah.edu/~gerig/CS6320-S2013/Materials/CS6320-S2013-Shape-from-Silhouttes-I.pdf
- Kutulakos and Seitz, "A theory of shape by space carving", IJCV 2000: https://www.cs.toronto.edu/~kyros/pubs/00.ijcv.carve.pdf
- GrabCut patent status, US 7,660,463: https://patents.google.com/patent/US7660463
- Open3D colour map optimisation (Zhou and Koltun 2014): https://www.open3d.org/docs/latest/tutorial/pipelines/color_map_optimization.html
- Khoshelham and Elberink, "Accuracy and resolution of Kinect depth data", Sensors 2012: https://pmc.ncbi.nlm.nih.gov/articles/PMC3304120/
- Intel RealSense SR30x datasheet: https://www.mouser.com/datasheet/2/612/RealSense_SR30x_Product_Datasheet_Rev_002-1665917.pdf
- Intel RealSense D400 series datasheet: https://www.intel.com/content/dam/support/us/en/documents/emerging-technologies/intel-realsense-technology/Intel-RealSense-D40-Series-Datasheet.pdf
- Kinect v2 noise: Tölgyessy et al., PMC7827245; Sarbolandi et al., arXiv 1505.05459 (see background-discrimination.md)
