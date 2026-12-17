# The picture-cube scaffold (outline a few pictures first, then scan inside the envelope)

*Scantastic add-on 0.4.0-wip. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0 (source-available).*

> **Corrections (15 Dec 2026):** (1) the speck clean-up WAS applied in these numbers (it changes room share by under 1 %); (2) GrabCut is listed as expired on Google Patents (US 7,660,463), so it is no longer a patent worry; (3) over a full orbit the hull alone leaves 15-22 % room on every sensor tested; hull AND cylinder, then a 1 cm wrap, removes it. See `pipeline-plan.md`.

**Status: research and a prototype, NOT wired into the app.** Every measured number is from **made-up pictures**
(`tools/kinect_scene_sim.py`). **No Kinect was used.** The outline-refining step (snapping a rough paint to edges) was **not
tested at all**, because the simulator has no colour pictures.

## The idea
Start every scan with 5-6 picture requests (front, left, back, right, top, bottom optional). Paint a rough outline round the
object in each. Build a 3D envelope (the "scaffold") from the outlines. Then scan, and throw away anything outside it.
Loose photos from a good camera can be added as extra outlines.

## It already has a name: the visual hull
Intersecting the cones back-projected from several silhouettes is *shape from silhouette*; the result is the **visual hull**
(Laurentini 1994). Properties that decide how it can be used here (lecture notes: [Utah CS6320](https://www.sci.utah.edu/~gerig/CS6320-S2013/Materials/CS6320-S2013-Shape-from-Silhouttes-I.pdf)):
- **It contains the real object** (if the outlines do). So it is a *safe cutter*: it never removes true surface.
- **It cannot see hollows**; it converges to the object minus concavities as views are added. Fine for a cutter, useless as the shape itself.
- Voxel carving is simple: keep a voxel only if it lands inside every outline. Space carving (Kutulakos and Seitz, 2000, [paper](https://www.cs.toronto.edu/~kyros/pubs/00.ijcv.carve.pdf)) carries on from there using colour agreement.
- The weak point is **outline errors**: an outline painted too tight cuts real surface away, and one wrong view empties the hull.

Closest published work: [Zuo et al., ICCV 2015](https://openaccess.thecvf.com/content_iccv_2015/papers/Zuo_Interactive_Visual_Hull_ICCV_2015_paper.pdf)
uses GrabCut for the outlines, intersects the calibrated views, and lets the user scribble inner contours for hollows (45 pictures, about 20 minutes per
model, for glass and shiny things). Our version is much lighter: 5-6 pictures, no hollows, and the hull is only a cutter.

## What this repo already has to build it from
- The five or six pictures are **RGBD frames of the scan itself** (the Kinect gives depth with each), so their poses come from
  the tracker like any frame; the cube prompts ("front, left...") give the tracker a coarse start, they do not need a tripod.
- **Edge snapping** from your Image to Sketch work: the "freehand snap-to-image" idea is exactly "paint roughly, snap to the edge". Its edge-tracing methods and
  confidence scoring would turn a rough paint into an outline. I did not connect them.
- **Pasta Inspector's habit**: judge against a learned reference, tolerate noise, say so when a check fails. Here: one view may disagree
  (`allow=1`) without emptying the hull, and the scaffold is grown by 1.5 cm before cutting.
- The designation prototype (`target_lock.py`) already finds where the object is; it centres and sizes the cube.

## Made-up-data results (12 invented objects, scan frames 9 positions, 0.65-0.9 m)
Recall = share of the object's interior kept. Leak = kept pixels more than 5 px from the object. Kept/object = kept pixels divided by the object's size (1.0 = a perfect cut).
Outline "fat" = 6 px too generous, "thin" = 4 px too tight, wobble of up to 2 px always added.

| Case | Method | Recall median / worst | Leak median / worst (px) | Kept / object |
|---|---|---|---|---|
| 5 outlines, fat | today's cut | 95 % / 0 % | 38,342 / 46,349 | 7.6x |
| | cylinder lock (from last research) | 95.6 % / 70.9 % | 0 / 0 | 0.74x |
| | **scaffold** | **99.7 % / 96.8 %** | 1,337 / 2,377 | 1.06x |
| | scaffold inside a roomy cylinder | 98.1 % / 84.0 % | 0 / 0 | 0.77x |
| 5 outlines, exact | scaffold, one view may disagree | 99.7 % / 96.8 % | 491 / 1,213 | 0.92x |
| | scaffold, no disagreement allowed | 99.7 % / 96.8 % | 210 / 838 | 0.85x |
| 5 outlines, thin | scaffold, one view may disagree | 99.5 % / 92.3 % | 110 / 598 | 0.83x |
| | scaffold, no disagreement allowed | 97.7 % / 60.8 % | 0 / 313 | 0.78x |
| 3 outlines (front, left, top) | scaffold | 99.8 % / 95.8 % | 2,382 / 4,931 | 1.16x |
| 2 outlines (front, left) | scaffold | 99.8 % / 97.0 % | 5,321 / 16,706 | 1.83x |
| Cube pictures' poses off by 2 degrees + 20 mm | scaffold | 99.7 % / 96.8 % | 1,124 / 2,283 | 1.01x |
| Scan tracker bad (0.8 deg + 8 mm a picture) | scaffold | 99.7 % / 77.1 % | 1,394 / 2,759 | 1.05x |

Full output: `docs/scaffold-bench-results.txt`. About 15 ms per frame after the scaffold is built.

What this says (for made-up data):
- **The scaffold keeps the object far better than a cylinder** (worst case 97 % against 71 %), because it follows the object's own shape
  instead of one remembered radius. That is the real gain.
- **It lets some room through** (a few hundred to a few thousand pixels, 10-30 % of an object). Hull looseness, the 1.5 cm margin and the outline tolerance add up.
  Putting a roomy cylinder round it removes the leak but gives back the cylinder's lost recall. A follow-up cleanup (keep only the piece joined to the object, depth-step cuts) is untried.
- **Five pictures are worth having; two are not** (1.8x too big, leaking up to 17,000 px). Three is acceptable. Prompting for "top" matters.
- **A generous paint is safer than a tight one**: thin outlines with strict rules drop recall to 61 % in the worst case. Hence "paint generously" in the prompt, and `allow=1`.
- Pose error of the cube pictures (2 degrees, 2 cm) barely changed anything. The hull is forgiving of that.

## Honest limits
- Outlines in the test come from the true object with deliberate errors. **A real person painting, and the snap to edges, are untested.**
- GrabCut is the usual way to refine such paint and is in OpenCV. **I have seen it reported to be covered by a Microsoft patent and have not checked its status**,
  so do not rely on it before that is checked; the Image to Sketch edge methods are the alternative.
- Loose high-quality photos: they need a pose and a focal length. The way would be to match each photo's features against the nearest RGBD view (which has depth) and solve its pose,
  with the focal length from the photo's EXIF data or from your printed token sheet. **Not built or tested.**
- Shiny, clear and black objects give bad outlines and bad depth alike; the scaffold does not rescue them.
- Hollows (cups, handles) are not carved, so room inside them stays; a cut that must be exact there needs the depth data, not the hull.
- The whole thing needs the tracker to work on Kinect pictures, which has never been run.

## Suggested use in the app, if you like it
1. "Start scan" asks for 5 pictures with a small diagram of the cube; "top" is not optional (the table shows why).
2. Each picture: paint a generous outline (a thick brush), the app snaps it to the nearest edge.
3. The scaffold is built; the app shows its rough size ("object about 12 x 9 x 14 cm") as a sanity check, and warns if it comes out much bigger than the designated object.
4. Scanning continues as now, with every frame cut by the scaffold, and points outside it counted so you can see how much was thrown away.
5. Extra photos add outlines later; the scaffold only ever gets tighter, so "undo last outline" must be kept.
