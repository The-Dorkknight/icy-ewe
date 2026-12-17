# Checkpoint pictures that audit the scan ("does the cloud look like the photo, and if not, which frame spoiled it?")

*Scantastic add-on 0.5.0-wip. Copyright Matthew Armstrong. Text CC BY-SA 4.0; code PolyForm Noncommercial 1.0.0 (source-available).*

> **Correction (15 Dec 2026):** the detection rates below used the true object outline as the cut (and, for spoiled frames, a rectangle that kept the spoil). With the app's real cuts it found 0-33 % of pose jumps before alignment, 0 % after, and 0 % of spoiled frames (the cut had already removed them). Frame 16 of these runs had the camera inside simulated furniture. The audit is parked. See `pipeline-plan.md`.

**Status: research and a prototype, NOT wired into the app.** All numbers are from **made-up pictures**
(`tools/kinect_scene_sim.py`, a full orbit of 24 frames). **No Kinect was used.** Real hand-held tracking errors are not random jitter.

## The idea
Skip the voxel carving. Track the camera or object rotation as the scan runs. At each quarter turn the app already holds a checkpoint picture. Look at the
finished (or half-finished) scan from where that picture was taken: does it look like the picture? If not, find the frame that spoiled it, and say why.
This is *analysis by synthesis*: render what the scan predicts, compare it with what the camera saw, and blame the part that disagrees.

## Why it works with a depth camera
The checkpoint is not just a photo, it is a whole RGBD picture. A depth picture says more than "the object is here": its rays also say
"nothing is in front of this surface". So any scan point that lands **in front of** a checkpoint's surface contradicts it (a free-space violation); a point on
the surface agrees; a point behind it is merely hidden, so it counts for nothing. That gives a score per frame per checkpoint with no outlines, no paint, no voxels:

`score = contradicting points / (contradicting + agreeing points)`, judged only when at least 300 points overlap, and ignoring pixels next to depth edges (mixed readings).

A frame whose average score stands out from the others (median and MAD, as Pasta Inspector does with noise) is named. Then **why**:
slide the frame back into place against all the other frames (rigid ICP). If it now agrees with the checkpoints, its **pose** was wrong, and the slide is the correction (degrees and mm).
If it still contradicts them, its **content** is bad: noisy depth, a hand in view, or the object moved.
A pose that jumped and *stayed* jumped shows up as a step: later frames disagree with the checkpoints from before the jump, and earlier frames with those after it.

## Made-up-data results (8 invented objects, 24 frames each, checkpoints at 0, 90, 180, 270 degrees)
| Case | Result |
|---|---|
| Clean run (drift 0.2 deg + 2 mm a frame) | median 0 frames wrongly named (up to 3 in the worst run); "step" falsely reported in 2 of 8 runs |
| One frame's pose jumped (3 deg + 25 mm) | named in 79 %; of those, called a **pose** error 18 of 19 times |
| Pose jumped at a frame and stayed jumped | step found in 15 of 24 cases, **at the right frame (median error 0 frames)** |
| One frame's depth spoiled (a hand patch + 15 % scrambled pixels) | named in **100 %**, called **content** 24 of 24 times |
| Object bumped 15 degrees during one frame | named in only 33 % (the move is small next to the tolerance) |

The "does the cloud look like the picture" figure (share of the checkpoint's object reproduced from the other frames, leaving out the checkpoint and its two neighbours)
reads **83 % on a clean run** and 79 % with a spoiled frame. It is a coarse overall gauge: one bad frame barely moves it. The per-frame score is the real detector. Judge the 83 % against a healthy run, not against 100 %.
Full output: `docs/checkpoint-bench-results.txt`.

## Compared with voxel carving
- No outlines, no painting, no grid. The whole check is a depth comparison, about as cheap as the scan's own alignment.
- It audits the scan; it does not cut it. Voxel carving stops room getting in, this tells you a frame is bad. They do different jobs, and could be used together:
  outlines for the cut, checkpoints for the audit.
- It cannot judge frames whose view barely overlaps any checkpoint (they come back "can't judge"), such as grazing angles.

## Honest limits
- Made-up pictures with random drift; a real tracker slips in jumps, and sometimes the whole checkpoint is the wrong one.
- The cut was the true object outline (a stand-in for the app's own cut). A leaky cut puts room points in front of checkpoint surfaces and raises every score.
- **Not detected:** a small bump of the object (33 %), and a step in 9 of 24 cases. Clean runs sometimes false-alarm (2 of 8 steps, up to 3 frames named).
- The pose correction is only a suggestion; the frame might also be dropped, which is what most users would want first.
- Needs the tracker to run on Kinect pictures, which has never happened. Needs a checkpoint every 90 degrees to be meaningful: with only the front picture there is nothing to compare late frames against.

## How it could appear in the app
After a scan: "Checked against 4 pictures: frames 9 and 14 look wrong. Frame 9: it sits 3 degrees / 25 mm out of place (fixed by sliding it back).
Frame 14: still contradicts the left picture (47 % of its points): noisy depth, a hand in view, or the object moved. [Drop them] [Slide 9 back] [Keep all]"
and a live traffic light while scanning that uses only the checkpoints taken so far.
