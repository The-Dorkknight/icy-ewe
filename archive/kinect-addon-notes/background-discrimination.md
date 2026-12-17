# Background discrimination for a wide-view depth camera (Kinect v2)

*Scantastic add-on 0.2.0-wip. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0 (source-available).*

**Status: work in progress.** Every measured number below comes from **made-up pictures** drawn by
`tools/kinect_scene_sim.py`. **No Kinect was used.** The noise model in the simulator is an assumption
taken from published measurements (below); real rooms will differ. Treat the tables as "which design is
worth trying first", not as proof it works.

## The problem
The Kinect v2 sees 70° x 60° (512 x 424 depth). A subject on a turntable fills about 3,000 of 217,000
pixels; the rest is room. The old "nearest thing in the middle" cut (`isolate_subject`) assumes the
subject is the nearest object. In a wide view the table, a chair or a laptop is often nearer, and the cut
kept about 11,700 pixels of room instead of about 3,000 of subject (made-up data). That extra
room is also what the stitcher has to chew on, which is one plausible reason the scan "drags"
(not measured on a real machine).

## What the literature says (read for this note)
- **Kinect v2 noise grows with distance and is far worse at the picture edge.** Centre patch 1.14 mm at 0.8 m,
  1.40 mm at 1.5 m, 2.69 mm at 3 m (Tölgyessy et al., PMC7827245). At a corner roughly 24 mm against 4.4 mm
  at the centre, at 1 m, on a prototype (Sarbolandi et al. 2015, arXiv 1505.05459). Invalid or wrong
  pixels appear at grazing angles (10-30°). A fixed 8 mm tolerance is therefore too tight at the edges
  and too loose in the centre.
- **Per-pixel statistics beat one global threshold.** Camplani et al., "Modelling depth for nonparametric
  foreground segmentation" (arXiv 1609.09240): a model per pixel, spread measured from the pixel's own
  history (MAD), a track of "no depth here" pixels, and an "undefined" third class instead of forcing
  every pixel to be background or foreground.

## What Pasta Inspector contributes (techniques re-used)
Pasta Inspector (the spaghetti detector, formerly SpaghettiCam) never judges one picture alone, only the
*change against a learned reference*. These parts carried over:
1. **Learn the reference, and the noise with it.** Median and MAD per cell over at least 8 empty-scene pictures.
2. **Measured noise sets the threshold.** Tolerance per pixel = the larger of what was measured and a
   Kinect-like floor (so a lucky quiet cell does not become a trap).
3. **Hysteresis.** A strong threshold (5 sigma) finds subject, a weak one (3 sigma) grows it, and a
   weak region is only kept if it contains enough strong pixels.
4. **Persistence.** Small specks (< 60 pixels) are dropped.
5. **Self-checks.** Pasta Inspector watches for a moved camera or a jumped light. Here `room_moved()`
   compares the flat parts of the room with the reference and warns if more than 2 % disagree.
6. **Min/max pooling when going to low resolution.** Cells keep the *nearest* value as well as the median, so a thin
   object is not averaged into the wall behind it.

Not carried over (not done, not tested): the colour/chroma shadow test, sigma-delta slow updating, and
ViBe / codebook models. I could not open the Pasta Inspector repository from this session, so these
come from earlier notes, not from reading its code.

## Design chosen
Record the empty scene (15 pictures, camera still). Keep it at **4 x 4 pixel cells**
(median, nearest, spread, valid share): about a fifth of a full-size float picture. Between cells the
reference is bilinear (exact on the flat table), at step cells (neighbours differing by > 3 cm, or holes)
it takes the cell's nearest value. Pixels with no depth in the empty scene are "unknown" and kept only if
joined to sure subject pixels. About 3 ms a picture.

## Made-up-data results (36 pictures of 12 invented objects per case)
Recall = share of the subject's interior kept (after the app's own 2 px edge trim). Leak = kept pixels
more than 5 px from the real subject.

| Case | Method | Recall median / worst | Leak median (px) | Kept (px) |
|---|---|---|---|---|
| Still camera | old nearest-in-middle | 0 % | 11,708 | 11,708 |
| | old plane cut | 95.6 % / 49.5 % | 42 | 2,908 |
| | old fixed 8 mm empty scene | 95.5 % / 49.5 % | 0 | 2,579 |
| | **new, 4 px cells** | **99.2 % / 97.5 %** | 0 | 3,086 |
| | new, 8 px cells | 96.7 % / 88.5 % | 0 | 2,916 |
| | new, 16 px cells | 79.9 % / 60.8 % | 2,294 | 4,670 |
| | new, full resolution | 100 % / 98.9 % | 0 | 3,180 |
| Double noise | old fixed 8 mm | 91.0 % / 50.6 % | 0 | 1,964 |
| | **new, 4 px cells** | **99.4 % / 94.4 %** | 0 | 2,311 |
| Camera nudged 0.4° (2.6 px) | old fixed 8 mm | 96.2 % | 0 | 2,324 |
| | **new, 4 px cells** | **99.7 %** | 0 | 2,707 |
| Camera nudged 1.0° (6.4 px) | old fixed 8 mm | 99.3 % | 0 | 2,742 |
| | new, 4 px cells | 99.1 % | **5,095** | 8,034 |
| | new, 8 px cells | 97.9 % | 1,022 | 3,860 |
| | new, full resolution | 100 % | 11,536 | 14,479 |
| Camera nudged 2.5° (16 px) | all new variants | 95-99 % | 14,000-20,000 | 16,000-23,000 |

What this says, for made-up data:
- 4 px cells keep nearly all the subject, and use far less memory than full resolution. 16 px cells are too coarse.
- On a still camera the new reference beats the old cuts, mostly in the worst case (the old ones lose half a subject sometimes).
- **A moved camera is the new method's weak point.** The old cuts hid it only because they ran
  `isolate_subject` afterwards, which fails the other way in a wide view. From about 1° (6 px) the new
  cut leaks room. Coarser cells leak less, but lose recall. That is why the "camera moved" warning exists:
  it fired on 100 % of pictures at 1° and 2.5° and on 0 % at 0°, 0.12° and 0.4° (the 0.4° case needs no warning: it leaks nothing).
  The warning appears in the merge report after merging, not live.
- Possible next step: run `room_moved` live and refuse to scan until the empty scene is re-recorded.

## Honest limits
- Made-up pictures, assumed noise model (0.6 + 0.7 z mm, up to 4x at corners), no real Kinect, no real room, no real turntable.
- The reference is only used for the **turntable** mode (camera still). A hand-held scan has no still background.
- Nothing here measured the speed on a 7th-gen i3: the cut costs about 3 ms a picture, but the Kinect decoding itself (CPU) is not touched.
- Only the Kinect path uses the new reference. The RealSense path is unchanged.

## Sources
- Tölgyessy et al., "Evaluation of the Azure Kinect and Its Comparison to Kinect V1 and Kinect V2", PMC7827245.
- Sarbolandi, Lefloch, Kolb, "Kinect Range Sensing: Structured-Light versus Time-of-Flight Kinect", arXiv 1505.05459.
- Camplani et al., "Modelling depth for nonparametric foreground segmentation using RGBD devices", arXiv 1609.09240.
