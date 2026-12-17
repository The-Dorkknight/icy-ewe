# Designating and locking onto an object (hand-held Kinect scans)

*Scantastic add-on 0.3.0-wip. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0 (source-available).*

> **Correction (15 Dec 2026):** the results below were measured on a 70-degree arc next to the designation view. Over a full 360-degree orbit the cylinder keeps 91-93 % of the object (worst frame 22 %), so it must not be the only cut; use it AND the picture-cube hull. The "today's cut" rows under drift draw different random objects and are not comparable. See `pipeline-plan.md`.

**Status: research and a prototype. It is NOT wired into the app yet.** All measured numbers come from
**made-up pictures** (`tools/kinect_scene_sim.py`, a camera orbiting an object on a table). **No Kinect was used.**

## What happens today
The hand-held cut, `isolate_subject`, decides again on every picture: "the surface nearest the camera in the middle
30-70 % of the view, and what joins it within -10/+22 cm". Nothing remembers *which* object you meant. On a Kinect's
wide view the nearest thing in the middle is often the table in front of the object, so the cut keeps the table.
(Made-up data: about 36,000-42,000 pixels kept where the object is about 4,000-5,000.) The room is not the
only problem: the more room the stitcher gets, the longer it chews.

## What the literature does
| Source | How the object is chosen | How it stays chosen | What it admits |
|---|---|---|---|
| [Object Modelling with a Handheld RGB-D Camera](https://arxiv.org/pdf/1505.05643) | Remove the supporting plane(s), cluster what is left, the user picks one cluster (or draws a box) | Keyframe tracking (KLT features, then depth); the object is the stored pixel set per keyframe | Bad past 60 degrees of surface angle; texture-less objects need textured background; ~1-2 mm error against laser models; best at about 1 m or closer |
| [PickScan](https://arxiv.org/pdf/2411.11196) | Scan the empty scene first, then pick the thing up and put it down: what moved, next to the hand, is the object | XMem mask tracking, BundleSDF reconstruction | Needs the pick-up gesture; about an hour per object; small test (3 scenes) |
| Pointing-and-holding scanner (2018 PG paper, [PDF](https://graphics.cs.uh.edu/wp-content/uploads/papers/2018/2018-PG-3DObjectScanning.pdf)) | Point the picture centre at the object and hold for 8 pictures; depth edges give boxes, the centre window sets the depth range | Box from the last picture, ORB features inside it, plane removed under the box; about 6 ms a picture | Object must stand on a plane, not touch others, not be hidden; relocalising after a pause takes about 1 s |
| [Editing Reality (TU Wien thesis)](https://repositum.tuwien.at/bitstream/20.500.12708/6735/5/Huber%20Christoph%20-%202016%20-%20Editing%20reality%20a%20tool%20for%20interactive%20segmentation%20and...pdf.txt) | RANSAC planes (user says yes/no), then Euclidean clusters or region growing | none: offline editing | Clusters merge when objects touch; nothing nearer than about 35 cm |

Common pattern: **(1) find the supporting plane, (2) take the cluster above it that you pointed at, (3) remember it
as a volume or as a pixel set tied to the tracker, (4) never trust one picture alone.**

## What Pasta Inspector adds
Same habit as the empty-scene reference: remember something learned once, judge each new picture against it,
and say so when the check fails. Here: the designation is made on several pictures and must agree (size within 40 %),
and a re-found object is accepted only if its size and height still match the remembered one; otherwise the picture
is reported "unsure" and keeps nothing instead of guessing. (I could not open the Pasta Inspector repository from this
session; this comes from earlier notes.)

## Kinect facts that matter here
Depth 512 x 424, 70 x 60 degrees, range about 0.5-4.5 m: nothing is seen closer than about 0.5 m, so a hand-held
scan is done from about 0.6-1.0 m (the made-up test uses 0.65-0.9 m). Noise rises with distance and toward the picture corners.

## Design in the prototype (`target_lock.py`)
1. **Designate**: aim the middle of the picture at the object and hold (6 pictures, 5 must agree), or give a clicked pixel.
2. **Plane**: RANSAC on points within 45 cm of the spot you pointed at (so a far wall cannot win); the plane must lie below it.
3. **Object**: the connected cluster above the plane (more than 1 cm), cut at depth steps over 2 cm. Its radius and height are measured.
4. **Remember** a standing cylinder on the plane, in the tracker's coordinates (the live tracker already gives a camera-to-first-camera pose).
5. **Lock**: each picture's points are moved by the tracker pose; keep those inside the cylinder plus a 4 cm margin for drift, above the plane; drop specks under 60 pixels.
6. **Track lost**: look again around where the object was last seen; accept only a same-size find, else keep nothing (status "unsure").

About 22 ms a picture in the test (numpy only).

## Made-up-data results (16 invented objects, 9 positions each, camera 0.65-0.9 m away, 70-degree arc)
Recall = share of the object's interior kept (after the app's own 2 px edge trim). Leak = kept pixels more than 5 px from the object.

| Case | Method | Recall median / worst | Leak median / worst (px) | Kept (px) |
|---|---|---|---|---|
| Exact poses | today's cut | 98.3 % / 0 % | 37,822 / 51,816 | 42,052 |
| | **locked** | **98.1 % / 85.3 %** | **0 / 0** | 4,974 |
| Tracker drifts 0.3 deg + 3 mm a picture | **locked** | 98.0 % / 60.2 % | 0 / 3,065 | 4,229 |
| Same, 10 % of pictures lost | **locked** | 97.9 % / 0 % (the "unsure" pictures) | 0 / 3,065 | 4,202 |
| Bad tracker, 0.8 deg + 8 mm a picture | **locked** | 97.7 % / 45.6 % | 0 / 4,557 | 4,360 |

(Today's cut shows high recall only because it keeps almost the whole table too.) Full output: `docs/lock-bench-results.txt`.
Margin sweep (made-up data): a bigger margin raises the worst-case recall under drift but lets more room through
(1.5 cm: worst 37 %; 4 cm: 62 %; 6 cm: 76 % but leak up to 12,600 px). 4 cm is the compromise.

## Honest limits
- Made-up pictures, drift modelled as random jitter. A real tracker's errors are not random: it can slip suddenly.
- **The tracker was never run on Kinect pictures.** The whole lock is only as good as the pose it is given.
- Object must stand on a flat support and not touch other things, as in the papers. A held-in-the-air object, a
  hanging object and two touching objects are not handled. PickScan's pick-up trick is the idea to try for those.
- Not wired into the app: there is no click or "lock" button, and nothing calls `TargetLock.cut` during capture yet.
- Worst cases (45-60 % recall under drift) are real: the cylinder cuts the object when the pose has drifted further than the margin.

## Next step (needs your say)
Wire it into the hand-held path: a "Lock on object" button (aim and hold, or click in the live view), a status line
("locked: object 9 cm wide, 14 cm tall" / "unsure: move back to where it was"), then use it in place of `isolate_subject`
when locked. It needs the 0.11.0 source to do safely.
