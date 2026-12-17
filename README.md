# Icy Ewe

**3D scanning on the cheap: turning a scratched, second-hand depth camera and a slow laptop into a 3D scanner that doesn’t lose the plot. A hobbyist’s field guide and a defensive publication.**

Matthew Armstrong (The-Dorkknight) · Version 1.2, 17 December 2026 (first published as “Depth Perception”, 2 November 2026)

Defensive publication · CC BY-SA 4.0 · Scantastic 0.9.0 – 0.11.0 · Made-up test data, said so

<p align="center"><img src="docs/images/cover.jpg" width="100%"><br><sub>“Icy Ewe”, the cover art and the title of this paper: a sheep in a parka points a scanner at an icy rune stone. Say it out loud: icy ewe sounds like “I see you”, which is a depth camera’s whole job, and this one is doing it on the cheap, in the cold, with second-hand kit. (The ewe is wearing glasses because the camera’s window is scratched.)</sub></p>

## Contents

- [The short version](#the-short-version)
- [1. Why this exists](#1-why-this-exists)
- [2. How a depth-camera scanner works, in two minutes](#2-how-a-depth-camera-scanner-works-in-two-minutes)
- [3. What already exists](#3-what-already-exists)
- [4. The method, in enough detail to rebuild it](#4-the-method-in-enough-detail-to-rebuild-it)
  - [4.1 Capturing a clean frame](#41-capturing-a-clean-frame)
  - [4.2 Picture features: a second opinion on every step](#42-picture-features-a-second-opinion-on-every-step)
  - [4.3 Chaining frames, with guards](#43-chaining-frames-with-guards)
  - [4.4 The room check, for plain objects](#44-the-room-check-for-plain-objects)
  - [4.5 Loop closures on a leash](#45-loop-closures-on-a-leash)
  - [4.6 Polish, and leaving out what moved](#46-polish-and-leaving-out-what-moved)
  - [4.7 Turntable mode: one axis to rule them all](#47-turntable-mode-one-axis-to-rule-them-all)
  - [4.8 Live tracking: knowing you’re lost while you can still do something about it](#48-live-tracking-knowing-youre-lost-while-you-can-still-do-something-about-it)
  - [4.9 Slow PCs: slow, but never falling over](#49-slow-pcs-slow-but-never-falling-over)
  - [4.10 Speed profiles, side-by-side alignment and the graphics card](#410-speed-profiles-side-by-side-alignment-and-the-graphics-card)
  - [4.11 The sensor check: mapping a scratched window](#411-the-sensor-check-mapping-a-scratched-window)
  - [4.12 From frames to a mesh](#412-from-frames-to-a-mesh)
- [5. A tour of the app](#5-a-tour-of-the-app)
- [6. The mistakes, for free](#6-the-mistakes-for-free)
- [7. The numbers](#7-the-numbers)
- [8. A test plan, for anyone with a depth camera](#8-a-test-plan-for-anyone-with-a-depth-camera)
- [9. Wide views, Kinects and a multipass pipeline (new in 1.2)](#9-wide-views-kinects-and-a-multipass-pipeline-new-in-12)
  - [9.1 The four cameras](#91-the-four-cameras)
  - [9.2 A low-resolution picture of the empty scene (turntable)](#92-a-low-resolution-picture-of-the-empty-scene-turntable)
  - [9.3 Picking the object once and remembering it](#93-picking-the-object-once-and-remembering-it)
  - [9.4 The picture cube](#94-the-picture-cube)
  - [9.5 Checkpoint pictures that audit the scan](#95-checkpoint-pictures-that-audit-the-scan)
  - [9.6 Multipass: rough first, refine last](#96-multipass-rough-first-refine-last)
  - [9.7 Does colour add anything to depth?](#97-does-colour-add-anything-to-depth)
  - [9.8 A bug found on the way](#98-a-bug-found-on-the-way)
  - [9.9 Corrections to my own earlier notes](#99-corrections-to-my-own-earlier-notes)
  - [9.10 What to measure on real hardware first](#910-what-to-measure-on-real-hardware-first)
- [10. Defensive disclosure](#10-defensive-disclosure)
- [11. Limits, and what hasn’t been tested](#11-limits-and-what-hasnt-been-tested)
- [12. Credits and how this was made](#12-credits-and-how-this-was-made)
- [References](#references)
- [How to cite](#how-to-cite)
- [Files in this repository](#files-in-this-repository)
- [Licence](#licence)

<p align="center"><img src="docs/images/real-face-scan.jpg" width="100%"><br><sub>A real scan on real hardware. A face, scanned with the depth camera inside a Prowise MOVE 3in1 (an Intel RealSense D415) and Scantastic 0.5.1 on 11 October 2026: 31 of 32 frames merged. Its owner called it “a lot better, still gloopy”. Most of this paper is about what happened next.</sub></p>

## The short version

- **The goal:** a free desktop app that turns a cheap depth camera into a tabletop 3D scanner. The cameras are an Intel RealSense SR305 and the D415 inside a Prowise MOVE 3in1, both second-hand, one with a scratched window. The computer is anything down to a 7th-generation Core i3 with no graphics card. The app is called **Scantastic**.
- **The hard part isn’t the camera, it’s lining the frames up.** A scan is dozens of snapshots taken from different places. Put one snapshot a few degrees out and the object grows a second nose. Over 90% of the time a build takes is spent lining frames up.
- **What this paper describes** (in enough detail to rebuild it):
  - picture features (the patterns on the object and the room) used to **check every step** the 3D shape suggests;
  - a rule that only lets a **loop closure** move a frame as far as the chain could really have drifted;
  - a **turntable mode** that holds every frame to one fitted axis, with an optional printed marker ring;
  - **live tracking** that says “TRACKING LOST” before you waste a scan;
  - a **“record now, stitch afterwards”** style for slow PCs, where the slow part runs in its own process with a memory budget and simply tries again on fewer frames if it runs out;
  - **speed profiles**, alignments **side by side** in helper processes, and an **exactly-the-same-answer** **shortcut** for the final polish;
  - a **sensor check** that points the camera at a wall and maps where the window is scratched.
- **How well it works:** on made-up scans with known answers, the version before this work failed every handheld and turntable scan. Now 0 of 40 turntable scans fail, and 1 of 20 held-out handheld scans does. **No real camera has been through the new methods yet.** Section 8 is a test plan.
- **New in 1.2 (December 2026): wide views and any depth camera.** A Kinect v2 sees 70 × 60 degrees, so the object is 5 % of the picture and the rest is room. Section 9 tests, on four simulated cameras (Kinect v2 and v1, RealSense SR305 and D415), how to keep the room out of the model without throwing away the help it gives:
  - **Hand-held:** line the frames up *with* the room in, then cut.
  - **Turntable:** cut the room *first*, using a low-resolution picture of the empty scene.
  - **The cut:** a "picture cube" of five outlined views, combined with a remembered cylinder around the object.
  - **Colour:** it mostly doesn't help line frames up. It earns its place in the outlines and the texture.

  All of section 9 is simulated, and none of it has been near a real Kinect yet.
- **Why a paper:** it’s a **defensive publication**. Section 10 describes the methods and many variations of them and dedicates them to the public, so that they are prior art and nobody can easily patent them and charge hobbyists for them later.

## 1. Why this exists

Proper 3D scanners cost hundreds of pounds. Second-hand depth cameras turn up in odd places: the RealSense SR305 was sold for face login and gesture control, and a D415 sits inside a classroom document camera (the Prowise MOVE 3in1). They see depth, 30 times a second, for the price of a takeaway.

The catch is everything else:

- The software that came with them was made for faces and gestures, not scanning. Intel’s own SDK is a toolbox, not a scanner.
- The cameras are noisy. One of them has a scratched window that makes part of the view flicker.
- The computer it has to run on is a 7th-gen i3 laptop: 2 cores, 4 threads, 8 GB, no graphics card worth the name.
- The existing free scanning software that does this well (SLAM systems such as ORB-SLAM3) is under the GPL. Scantastic is under a noncommercial licence (free to use, not to sell), and the two licences can’t be mixed (section 3).

I’m working on about 50 programming projects at the same time, so I don’t have the time or the brain capacity for humour. Each joke cuts into my four hours of sleep-eating time (efficiency). This paper will therefore keep the jokes to a minimum and the pictures to a maximum.

<p align="center"><img src="docs/images/first-live-picture.jpg" width="100%"><br><sub>The first live picture, 1 October 2026: the colour view and, beside it, the depth the camera sees, with a “nothing in the middle of the view” warning. Everything after this started here.</sub></p>

## 2. How a depth-camera scanner works, in two minutes

A depth camera gives you a picture where each pixel says **how far away** that bit of the world is, as well as **what colour** it is. One such picture is a **frame**: a patch of 3D surface seen from one side.

To scan a whole object you take frames from all round it (moving the camera, or turning the object), then:

1. **Clean each frame.** Throw away the unreliable pixels: the “flying pixels” along outlines, readings too near or too far, and the room behind the object.
2. **Line the frames up.** Work out where the camera was for each frame, so all the patches land in the same place. This is the hard part.
3. **Fuse them.** Every frame “votes” on where the surface is. The noise averages out and one smooth surface is left.
4. **Save a mesh** (STL, OBJ or PLY) for a slicer, Blender or FreeCAD.

<p align="center"><img src="docs/images/pipeline.png" width="100%"><br><sub>The whole pipeline. The lining-up stages (purple, red, teal) are where almost all of the time goes, and where almost all of the clever bits in this paper live.</sub></p>

**Lining up, in one paragraph.** The standard tool is **ICP** (Iterative Closest Point): slide one frame over another until each point sits as close as possible to the other frame’s surface. It’s excellent when the frames start close together, and it’s fooled by smooth or symmetric shapes. A ball fits a ball in any orientation. A plain box fits itself four ways round. You chain frame 1 to 2, 2 to 3 and so on, then add **loop closures** (frame 20 also overlaps frame 1: tie them together) and let a **pose graph** spread out the leftover error. Each wrong link in that chain is a doubled surface in the final model.

<p align="center"><img src="docs/images/time-breakdown.png" width="100%"><br><sub>Where the time goes, measured on one made-up 24-frame handheld scan (Scantastic 0.11.0, a 2-core computer). Lining up is 111 seconds; making the mesh is 16.</sub></p>

## 3. What already exists

This is a well-studied problem. What follows is a hobbyist’s search, not a professional one, and **not legal advice**.

| What | What it does | Why Scantastic didn’t just use it |
|---|---|---|
| KinectFusion (Newcombe et al., 2011) [1] | Live tracking against a fused volume, on a graphics card | Needs a GPU; the volume is the depth fusion Scantastic uses _after lining up_ |
| ElasticFusion, BundleFusion and similar [2] | Dense live reconstruction with loop closure | GPU-only; research or non-commercial licences |
| ORB-SLAM3 [3] | Feature-based SLAM: keyframes, relocalisation, loop closing | GPLv3, which can’t be combined with a noncommercial licence. Its authors offer a paid commercial licence |
| Open3D’s reconstruction system (Choi, Zhou, Koltun, 2015) [4], colored ICP (Park et al., 2017) [5] | Fragments, pose graphs, loop closures checked by geometry; ICP that uses colour as well as shape | **Used**: Open3D (MIT licence) is the engine underneath. The checks in section 4 are built on top of it |
| Visual-plus-geometric loop-closure checks (e.g. Aalto, ICIP 2016) [6] | Accept a loop closure only if image features and shape agree | Same family of idea as section 4.5; the details differ |
| Commercial turntable scanners and photogrammetry rigs | Turntables, often with printed marker mats, to know each turn | Closed software; the marker idea itself is old and well known |
| Patents found with titles close to this work | e.g. scanning an object turned in the hand (US 9,639,943 B1) [7]; power-efficient depth sensing for live reconstruction (US 9,443,350 B2) [8]; turntable scanner calibration (US 2003/0202691) [9] | **Not assessed.** Listed so readers can look. Nothing here is a claim about what they cover |

**The gap Scantastic fills** is not a new algorithm. It’s a set of plain, checkable rules that make standard tools (ICP, ORB features, pose graphs, TSDF fusion) behave on **bad cameras and slow computers**, in a program anyone can run by double-clicking. Section 10 writes those rules down as prior art.

## 4. The method, in enough detail to rebuild it

All numbers are Scantastic’s defaults (0.9.0 to 0.11.0). Distances are in metres at the camera unless they say otherwise.

### 4.1 Capturing a clean frame

- **Depth confidence** can be set stricter for a worn or scratched window (“Strict (worn / scratched glass)”).
- **Edge trim.** Pixels next to a sudden depth jump are dropped: 2 pixels on the SR305, 5 on the D400s, whose outlines are softer.
- **Cut out the subject** (on by default). Keep the surface nearest the camera in the middle of the view, plus everything joined to it without a depth jump, within a slab of depth. The room goes. _Why:_ without this, a still room dominates the alignment. Turn yourself in front of a fixed camera and the room “doesn’t move”, so the frames get lined up to the room and the face comes out doubled. (This is the “second nose” in section 6.)
- **Average when still.** If the camera has hardly moved (under 1 pixel of shift and 1.5 mm of depth change), up to 5 frames are averaged into one capture, pixel by pixel. A pixel from an earlier frame is only used where it agrees.
- **Speed hints** on the live picture: “Steady”, “Moving quickly” (over 150 pixels a second at 640 wide) and “Too fast - slow down” (over 350). Coded-light cameras smear when you rush them.
- **Distance colours.** The live depth picture is green in the best band (30 to 50 cm for the SR305, 35 to 65 cm for the D400s) and fades to red outside it.

### 4.2 Picture features: a second opinion on every step

The 3D shape can’t tell a ball from a rotated ball, but the **pattern on it** can. So every frame also gets:

- up to **1,500 ORB keypoints** (corners in the picture), found on a contrast-boosted greyscale copy (CLAHE);
- keypoints kept only where there’s depth (in turntable mode, also at least 6 pixels inside the depth outline: outline points sit half on the still background and say “nothing moved”);
- each keypoint **lifted into 3D** with its depth.

For two frames, keypoints are matched with **Lowe’s ratio test at 0.9** (0.8 kept too few right matches on plain objects), then a **RANSAC rigid fit**: the 3D motion that the most matches agree with, to within 6 mm. That gives a camera move with a **confidence** that rises from 0 at 12 agreeing matches to 1.0 at 52.

That estimate is the second opinion. It’s used three ways:

1. As **one more starting guess** for ICP.
2. As a **veto**: if the pictures are confident (0.5 or more) and ICP’s answer is more than **2.5° or 12 mm** away from theirs, ICP is wrong (a smooth surface fitting itself in the wrong place), and the frame is placed where the pictures say, then fine-tuned from there.
3. As a **vote** in loop closures (section 4.5).

### 4.3 Chaining frames, with guards

Each new frame is aligned to the last frame that worked:

- **Starting guesses:** the tracker’s or pictures’ guess (if any), “the same move as last time”, and “no move”. ICP (colour ICP, matching within 8.7 mm at the default quality) runs from each; the one with the best two-way overlap wins. Two-way means checking that frame A’s points find frame B’s surface **and** B’s find A’s: a frame full of noise, or of the whole room, finds _something_ near almost every point one way, but not the other way round.
- **If that’s weak** (under 60% overlap), the slower **feature-based global alignment** (FPFH + RANSAC) is tried too.
- **If it’s suspicious** (overlap under 60%, or the surfaces sit more than 1.6 times further apart than usual) **and the pictures don’t vouch for the step**, the frame is also tried against 6 earlier frames spread across the scan. The closest fit wins. This is how a quick swing back to the start re-attaches there.
- **If nothing fits but the pictures are sure,** the picture estimate is used and fine-tuned.
- A frame that fits nothing (under 35% overlap) is **skipped**, not glued on somewhere wrong.

### 4.4 The room check, for plain objects

A plain white box or mug gives the pictures almost nothing to match. But **the room behind it doesn’t move**. So in handheld mode, each frame also keeps a thinned (6 mm) copy of the whole view, before the subject was cut out. When the pictures can’t vouch for a step:

- the two whole-room views are aligned coarse to fine (30, 15, then 8 mm), from each starting guess;
- a fit counts only with at least 60% overlap and under 4 mm average error;
- tables and walls are flat and slide over each other, so among the fits that pass, the one **most picture matches agree with** wins;
- if the room says the object’s own fit is more than 2.5° or 12 mm out, **and** at least as many picture matches side with the room, the room wins.

**The same pictures catch a classic mistake.** If they say the camera hardly moved for most steps (under 1° and 3 mm) while the shape says it did, the object was turned by hand in front of a still camera. The pictures are right about the room and wrong about the object. They’re not allowed to overrule, and the report suggests Turntable mode.

### 4.5 Loop closures on a leash

Loop closures are where the 0.9.0 work found its worst errors. On a plain made-up blob, **40 of 42 accepted closures were wrong**, by tens of degrees: a smooth surface happily fitting itself in the wrong place, with plenty of overlap.

The candidates are: frames 2 to 4 steps apart, every frame against the first, and up to 4 earlier frames seen from within 30° and 20 cm (a “revisit”). Each is aligned (coarse plain ICP at 4 times the match distance, then colour ICP), and kept only with at least 50% two-way overlap and a surface error under 1.6 times the scan’s typical step. Then:

1. **Confirmed by the pictures?** At least 12 picture matches agree with the closure **and** the pictures don’t back their own best estimate clearly better than this closure (0.10.0: a dozen chance matches had “confirmed” closures 18-24° out). Then it’s in.
2. **Not confirmed?** It may only move a frame as far as the chain could have drifted:
   - at most **2° + 0.25° for every step in between that the pictures vouched for + 5° for every step they couldn’t**;
   - at most **8 mm + 2 mm per vouched step + 30 mm per unvouched step**.
3. **Either way**, if the two frames’ own picture features disagree with the closure by more than 2.5° or 12 mm, and either the tracker’s or the pictures’ estimate for that pair was confident, or the pictures clearly prefer their own answer, it’s out.

<p align="center"><img src="docs/images/loop-closure-rule.png" width="100%"><br><sub>The loop-closure rule. Steps the pictures vouched for drift only a fraction of a degree each, so a closure that wants to move a frame by much more than that is a false fit.</sub></p>

### 4.6 Polish, and leaving out what moved

- **Pose graph** (Open3D’s Levenberg-Marquardt optimiser) spreads the leftover error over the chain.
- **Polish (handheld):** every frame is aligned again against the model made from all frames together, in two passes.
- **Frames that disagree** with their neighbours (median point-to-plane offset over 2 times the scan’s typical offset, and more than 0.8 mm) are left out, never more than 40% of them.
- **Areas that moved** (a blink, a mouth, a hand passing through, or a sensor defect that puts a bump at a fixed place in the image) are cut out of just that frame: a patch at least 25 points big, over 3 times the typical offset and 3 mm away, but under 35% of the frame. The other frames still cover it.

### 4.7 Turntable mode: one axis to rule them all

With the camera on a stand and the object on a turntable, **every step is a turn about the same line**. Scantastic uses that hard:

- **Remove what stands still.** Either record the empty turntable first (any pixel within 8 mm of the empty scene is background), or find the table plane and, on top of it, the **turntable’s top**: a flat layer parallel to the table and wider than the object. Left in, the turntable top looks identical at every turn and pulls every step short.
- **Picture features on the object only.** Keypoints near the object’s outline are dropped in turntable mode (they sit on the still background and said “nothing moved”).
- **Fit the axis to the steps.** Each step’s rotation axis is fitted to one line. A step that doesn’t fit is tried again at the angle the pictures or neighbouring steps suggest. **Each frame’s pose is then just its angle**: the sum of the turns before it. One bad step can’t bend the rest of the scan.
- **Fine-tune axis and turns together.** Each small step measures its turn well but its axis badly (a 12° turn about a line 5 mm away looks almost the same), and on a made-up scan that grew to about 6 mm on the far side of the object. So the axis (4 numbers) and every frame’s turn are fitted together by Gauss-Newton on point-to-plane distances, using each frame and its 4 nearest frames within 45°, with each turn held near what its step measured.
- **Close the full turn.** When the scan goes all the way round, the last frames are also matched to the first and the angles are solved again with those closures in, so a little error per step can’t add up to a gap.
- **If the steps don’t fit one axis** (more than 3 mm from it), the scan is treated like a handheld one instead.
- **No free polish.** The handheld polish lets each frame move freely in any direction. On turntable scans of plain objects that undid the axis fit (0.6 mm became 3.5 mm), so turntable scans skip it.
- **Optional marker ring.** A printed ring of ArUco markers lies on the turntable around the object. The object turns with the ring, so the ring’s pose in each frame gives the turn directly.

<p align="center"><img src="docs/images/turntable-axis.png" width="100%"><br><sub>Turntable mode from above. Each frame sits on the fitted axis at the sum of the turns before it; a step that doesn’t fit is re-tried.</sub></p>

<p align="center"><img src="docs/images/marker-ring.png" width="100%"><br><sub>A marker ring of the kind Scantastic prints (an illustration drawn for this paper with OpenCV’s ArUco markers; the app’s own ring has its own layout and a 50 mm check bar).</sub></p>

### 4.8 Live tracking: knowing you’re lost while you can still do something about it

Version 0.10.0 added the parts of SLAM that help here (keyframes, and finding the way back when lost), written from scratch on OpenCV’s ORB features, so the licence stays the same:

- **Keyframes.** Each live picture is matched to the current keyframe, not the frame before, so small errors don’t pile up. A new keyframe is taken after 8°, 4 cm, or when fewer than 60 features still match. 40 recent keyframes are kept.
- **Finding the way back.** When a picture can’t be matched (camera covered, swung away), the tracker tries recent keyframes, then a spread of older ones.
- **TRACKING LOST** appears on the live picture while it’s lost.
- **Each capture starts where the tracker said the camera was.** These guesses carry where they came from and which **track** (one START to STOP, or one recording) they belong to. Guesses from two different tracks are never compared: the object may have been turned over in between. Live guesses may overrule ICP at 2.5° / 12 mm; an older recording’s chained guesses drift more and keep a looser 6° / 4 cm.
- **The camera thread only copies and queues.** Captures are worked out on their own thread, at most 2 waiting. If the PC falls behind, a capture is skipped with a message rather than freezing the live picture.

<p align="center"><img src="docs/images/keyframe-tracking.png" width="100%"><br><sub>Keyframe tracking. Blue arcs: each frame is matched to its keyframe. Red: the camera was covered; the tracker found its way back by matching an older keyframe.</sub></p>

<p align="center"><img src="docs/images/tracking-lost-banner.png" width="100%"><br><sub>The real banner, drawn by the app’s own function over a made-up frame.</sub></p>

### 4.9 Slow PCs: slow, but never falling over

On a slow PC such as a 7th-gen i3, stitching while you scan should starve the camera: frames drop and the picture freezes. (Expected from timings on a 2-core test computer; not yet tried on a real i3.) So there are two **scan styles**:

<p align="center"><img src="docs/images/scan-styles.png" width="100%"><br><sub>Two scan styles. On a slow PC, scanning only records; the heavy work runs afterwards in its own process.</sub></p>

- **The speed check.** The first time it starts, the app times one tracking step on a made-up 640 × 480 picture. With 4 processor threads or fewer, or a step slower than 150 ms, it picks **“Record now, stitch afterwards”**. You can change it.
- **Recording** saves the camera’s frames to disk at most 10 a second, using the same cleaned depth a live capture would get. The frame list (`frames.json`) is rewritten every 10 frames (every 50 on long recordings), to a temporary file that then replaces the old one, so a crash leaves a usable recording minus its last few frames.
- **Stitching** runs in a **separate process** after STOP. It cleans the frames, follows the camera through all of them with the live tracker, and keeps **one frame per 6° or 3 cm** of movement. On a made-up 116-frame recording, aligning every frame took 14 minutes on the 2-core test computer; the 48 frames worth keeping took 4.
- **Memory budget:** at most 30% of free memory at 5 MB a frame, never fewer than 40 or more than 300 frames. A longer recording is thinned to every n-th frame to fit.
- **If it dies**, only the stitching process dies. It’s started again on every 2nd frame, twice at most. A process that dies before doing any work isn’t blamed on memory. The recording stays on disk whatever happens. Build Mesh turns into Cancel while it runs, and the status bar shows the minutes left.

<p align="center"><img src="docs/images/crash-proof-stitching.png" width="100%"><br><sub>Crash-proof stitching. Left: how many frames a stitch may hold. Right: what happens if it still runs out.</sub></p>

<p align="center"><img src="docs/images/motion-thinning.png" width="100%"><br><sub>Thinning a recording by motion. Frames that mostly repeat each other are skipped before the slow part.</sub></p>

### 4.10 Speed profiles, side-by-side alignment and the graphics card

Version 0.11.0 brought over the speed profiles from my STL-to-STEP converter, then measured what actually helps here.

<p align="center"><img src="docs/images/speed-profiles.png" width="100%"><br><sub>Speed profiles. Auto picks one from the computer’s cores and memory.</sub></p>

- **Priority.** Building and stitching run at **low priority** on Potato (“nice 10” on Linux and macOS, “idle” on Windows), so the computer should stay usable. It makes nothing faster; it stops the build hogging the computer.
- **Alignments side by side** (Moderate, and Extreme when no graphics card is in use: with a card, alignments queue on it one at a time). The loop-closure alignments are independent of each other, and so are the starting guesses of one chain step. Helper processes, each holding its own copy of the frames, run them while the main build process works through them too. Answers are put back in the original order and the checks then run in that order, so **the result is the same** (largest pose difference measured: 3 × 10⁻¹³, which is Open3D’s own last-digit noise).
  - A helper ends when its pipe breaks or a watchdog sees the builder gone (Cancel).
  - A helper that dies or fails a task only costs time: the builder does that task itself.
  - The number of helpers is cut to fit in half the free memory (300 MB plus 1.5 times the frames each).
  - Each process gets two Open3D threads per core’s share.
- **Exactly-the-same polish, quicker.** Colour ICP works out a colour gradient for every point of the target, from its neighbours within 2 times the match distance, **on every call**. In the polish the target is the whole model, and each frame only sees part of it. So only the model within **5 times** the match distance of the frame is used. Points further than 3 times can’t change the answer. If the frame moved more than the spare 2 times, or the answer scores differently against the whole model, it’s redone on the whole model. Poses matched the uncropped run to 10⁻¹⁴; the polish took 18 seconds instead of 24 on one made-up scan.
  - _What the three margins are for:_ matches are only made within 1× of a point; each point’s colour gradient looks 2× further; so nothing beyond 3× can change the answer. 5× leaves 2× to spare for the frame moving.
- **Repeatable fallback.** The feature-based fallback alignment uses random sampling. It’s now seeded, so the same frames always give the same answer.
- **The graphics card, with a gate.** Open3D’s newer “tensor” ICP and depth fusion can run on an Nvidia card (CUDA). The standard Open3D for Linux already contains that part. Before a card is used, a separate process runs **the actual steps** (colour ICP between two small made-up surfaces, and a depth fusion) on the card and on the processor, and they must agree to 0.5 mm. During a build, any card error (out of memory, a driver fault) switches the card off and the processor redoes that step; an error is never mistaken for “these frames don’t overlap”.
  - Not used: Nvidia on Windows (Open3D’s Windows CUDA build is a preview), Apple graphics (Open3D has no Metal support), AMD and Intel graphics.

<p align="center"><img src="docs/images/side-by-side.png" width="100%"><br><sub>Side by side. The answers come back in the original order, so the result is the same as one process.</sub></p>

<p align="center"><img src="docs/images/exact-crop.png" width="100%"><br><sub>The exactly-the-same crop. Only the part of the model that can change the answer is used.</sub></p>

### 4.11 The sensor check: mapping a scratched window

Point the camera at a plain flat wall, hold still, and the app collects 30 frames. A flat wall seen by a pinhole camera has **1/depth changing in a straight line across the picture**, so a smooth low-order fit of 1/depth is the “true” wall. That fit also absorbs lens distortion and a slightly bowed wall. (The fit is repeated with the worst pixels left out; the written breakdown in the report uses an even more outlier-proof fit from 2,000 random trials.) A scratch then stands out from it in one of three ways. These are the limits for pixels that get **ignored while scanning**:

| Fault | Ignored when (scaled to 40 cm) | Shown as |
|---|---|---|
| **Flicker** | a pixel’s noise is over 2.5 times the typical noise, and over 1.5 mm | red on the noise map |
| **Steady offset** | a pixel is off the wall by over 5 times the typical spread, and over 2 mm | red (too far) or blue (too near) on the offset map |
| **No depth** | enclosed holes up to 5% of the view, and pixels that lose their depth more than a quarter of the time | purple |

The report’s written diagnosis is more sensitive: it already counts an offset of 3 times the typical spread.

The marked pixels can then be **ignored while scanning**, all of them or only the no-depth ones, and shown live in magenta.

<p align="center"><img src="docs/images/sensor-check-real.jpg" width="100%"><br><sub>A real sensor check, on the D415 at 50 cm (11 October 2026): “noticeable damage”, 8.1% of the view to ignore. Left, flicker; right, steady offset.</sub></p>

<p align="center"><img src="docs/images/sensor-check-made-up.jpg" width="100%"><br><sub>The same check on a made-up wall with one scratch (flicker), one dent (steady offset) and one hole, as drawn by the app.</sub></p>

### 4.12 From frames to a mesh

- **Smooth surface (default):** TSDF fusion in an Open3D VoxelBlockGrid, sized from the scan itself because it reserves its memory up front. On the SR305 the grid follows the Quality slider (2.5 mm at Low, about 1.5 mm in the middle, 1 mm at High) and is smoothed with 5 Taubin passes; the D400s start at a fixed 1 mm grid and 2 passes. Surface seen in only one frame is dropped when there are enough frames.
- **Watertight:** Poisson reconstruction, trimmed back to within 2.5 grid cells of a scanned point.
- **The 3D preview** is coloured by how many frames saw each area, so thin spots show before you print.
- **Cut and make solid:** draw a line across the model to cut it, or let the app find the table. “Make solid” closes an open scan by inside-outside voting along 9 directions.

## 5. A tour of the app

**These screenshots come from the app itself, running on made-up data**, because the camera wasn’t at the computer the paper was written on. They show version 0.10.0’s window; 0.11.0 adds the Speed and graphics card box.

<p align="center"><img src="docs/images/app-main-window.jpg" width="100%"><br><sub>The main window in its default “retro TV” look: live picture on the left (static when no camera is plugged in), settings on the right, and two big buttons.</sub></p>

<p align="center"><img src="docs/images/app-scan-by-height.jpg" width="100%"><br><sub>A made-up scan, coloured by height, with the view cube top right.</sub></p>

<p align="center"><img src="docs/images/app-cutting.jpg" width="100%"><br><sub>Cutting: “Find the table” found the flat base; the part that will go is red, and the yellow handle drags the cut.</sub></p>

<p align="center"><img src="docs/images/app-turntable-panel.jpg" width="100%"><br><sub>Turntable mode in the Scan panel: record the empty turntable, save the marker ring, and the scan-style box.</sub></p>

<p align="center"><img src="docs/images/app-record-stitch.jpg" width="100%"><br><sub>“Record now, stitch afterwards”, chosen for a slow PC, with the honest expectations spelled out in the panel.</sub></p>

<p align="center"><img src="docs/images/app-plain-look.jpg" width="100%"><br><sub>The plain look, for anyone who doesn’t want a wooden television.</sub></p>

## 6. The mistakes, for free

Every one of these happened. Most were caught by measuring, a few by a separate reviewer, and some by the owner of the camera.

| What went wrong | What it looked like | The fix |
|---|---|---|
| The room was in every frame | A still room “won” the alignment, so turning in front of the camera gave a **second nose** | Cut out the subject (4.1) |
| A setting from an older Open3D | The fallback alignment’s RANSAC got a “confidence” of 500, so it never stopped early: 400,000 iterations, every time | Proper (iterations, confidence) values |
| Open3D 0.20’s one-line hole filling | Handed back vertices from memory that had already been freed: garbage in 19 of 30 tries | Keep every step alive and copy the arrays out: 0 of 30 |
| An outline trim made for the D415 | Silently cut 20% of the points from every SR305 frame | Trim per camera (2 px SR305, 5 px D400) |
| Loop closures on smooth shapes | 40 of 42 accepted closures on the plain blob were tens of degrees out | The drift rule (4.5) |
| Picture keypoints on the outline (turntable) | Background corners said “nothing moved”, so every turn came out short | Drop outline keypoints, turntable only (it broke handheld scans when done there too) |
| The turntable’s own top | Looks the same at every turn: pulled every step short | Find it and remove it (4.7) |
| The axis from small steps | About 7 mm out, 6 mm of error on the far side | Fit axis and turns together (4.7) |
| The free polish on turntable scans | 0.6 mm became 3.5 mm on the plain scan target | Turntable scans skip it |
| A dozen chance picture matches | “Confirmed” loop closures 18-24° out | Confirmed only if the pictures don’t prefer their own answer (4.5) |
| The older recording tracker | One bad link put every later frame 0.7 m out, while reporting 0.65 confidence | Stitching uses the keyframe tracker |
| Aligning every recorded frame | 14 minutes for one 116-frame recording | Keep one frame per 6° or 3 cm: 4 minutes |
| Open3D 0.20 on Apple-silicon Macs | Needed Homebrew’s libusb: “Library not loaded” | Macs use Open3D 0.19 (figure below) |
| A graphics-card error | Treated as “no overlap”, so frames could be dropped silently | Switch the card off, redo on the processor |
| Helpers after Cancel | A busy helper kept running | A watchdog ends it within a second |
| A result file for 0.10.0 | Said 0 of 20 failed. Run again, the shipped code fails 1 of 20 | Corrected in 0.11.0’s notes; the rerun is published next to it |
| The "nearest in the middle" cut on a Kinect v2 | On a 70° view it locked onto the table in front of the object and kept about 42,000 px of room | Picture cube + cylinder, empty-scene reference on turntables (9) |
| Measuring the cylinder lock near its starting view | 98 % looked like a solution; over a full orbit the worst frame kept 22 % | Measure over full orbits; cylinder is only half the cut |
| Grading the audit with the true outline | 100 % detection that fell to 0 % with real cuts | Test with the cut the app really uses |
| Colour ICP without a robust kernel | 6-8 times worse alignment in one simulated scene | Add a Tukey kernel (next release) |

<p align="center"><img src="docs/images/mistake-mac-m5.jpg" width="100%"><br><sub>Mistake, live: the first real run on an M5 Mac (24 October 2026). Open3D 0.20 couldn’t find a library that only Homebrew installs. Fixed the same day.</sub></p>

<p align="center"><img src="docs/images/driver-build.jpg" width="100%"><br><sub>Building the camera driver from source on Linux (15 October 2026), before 0.8.0 switched to Intel’s ready-made one. It took a while.</sub></p>

## 7. The numbers

**Everything in this section comes from made-up scans** with known answers (a benchmark that renders 5 objects with rich and plain patterns, with an SR305-like noise model, from known camera paths). A scan **fails** if any kept frame lands more than 3 mm from where it should. Tuning used seeds 0-1; the held-out seeds 1000-1001 were only used to check finished code. Times are on a 2-core cloud computer.

<p align="center"><img src="docs/images/results-chart.png" width="100%"><br><sub>Results. Left: handheld held-out scans that failed, by version. Right: how far out the worst frame typically was, on scans that passed.</sub></p>

| Version, mode | Failed | Typical worst frame |
|---|---|---|
| 0.8.1 (before this work), handheld and turntable | every scan | — |
| 0.9.0 turntable (tuning + held-out) | 0 of 40 | 0.6 mm |
| 0.9.0 handheld, held-out | 0 of 20 (as recorded then; not re-run) | 0.9 mm |
| 0.10.0 live tracking (tuning + held-out) | 0 of 20 each | 1.0 mm |
| 0.10.0 record now, stitch later, held-out | 2 of 20 (one stray frame each, 6-8 mm) | 0.9 mm |
| 0.10.0 handheld held-out, re-run | 1 of 20 (the plain blob, 3.1 mm) | 0.93 mm |
| **0.11.0 handheld held-out** | **1 of 20, the same scan, identical answers on all 20** | **0.93 mm** |
| 0.11.0, graphics-card code run on the processor | 1 of 20 (the same scan) | 0.88 mm |

**Speed, honestly.** On a 7th-gen i3, expect **several minutes** from STOP to a mesh (estimated from the 2-core test computer, which is in the same range; not timed on a real i3). The 0.11.0 speed-ups are small on 2 cores: the polish about a quarter quicker, loop closures about 10% quicker with one helper. More cores and a graphics card should help more, but **neither has been measured**.

## 8. A test plan, for anyone with a depth camera

If you have an SR305, SR300, a D400-series camera or a Prowise MOVE 3in1, please try these and report back (an issue or discussion on the repository, with photos):

1. **Sensor check** on a plain wall at 40-50 cm. Post both maps and the percentage.
2. **Scan target.** Print the app’s 70 mm test block, scan it in Turntable mode, and use “Compare mesh with scan target”. It reports the error in millimetres.
3. **Turntable, with and without the printed ring**, on a plain object (a mug) and a patterned one.
4. **Handheld, both scan styles**, on the same object. Note the time from STOP to mesh and whether TRACKING LOST appeared.
5. **A slow PC.** On a 7th-gen i3 or similar: does “Record now, stitch afterwards” get picked, does it finish, and does the computer stay usable while it works?
6. **A many-core PC or an Nvidia card on Linux:** Potato against Extreme, same scan, time to mesh.

## 9. Wide views, Kinects and a multipass pipeline (new in 1.2)

In December 2026 a Kinect v2 joined the camera drawer and worked on Linux. It immediately showed the weakness of
section 4.1's "nearest thing in the middle" cut. Its view is so wide that the nearest thing in the middle is often the table
in front of the object. In one simulated test that cut kept about 42,000 pixels of room around an object of about 5,000.
The extra room also gives the alignment more points to chew through.

This section is what came out of five days of asking "what if we...". The questions were:

- a low-resolution picture of the empty scene;
- picking the object once and locking onto it;
- a cube of five outlined pictures around the object;
- checkpoint pictures that audit the scan;
- a multipass pipeline that roughs first and refines last;
- whether colour adds anything to depth.

> **Everything measured in this section comes from made-up pictures.** A ray-cast simulator draws a room, furniture, a table and random objects (piles of boxes and blobs), with each camera's published field of view, range and noise. Where a camera's noise isn't published it's an assumption and is labelled as one. There is no real camera, no real tracker and no real hand painting. Samples are small: 3 to 8 objects per case, 2 for the sensitivity sweeps. The full tables, the code and the logs are in [`archive/`](archive/).

### 9.1 The four cameras

| Camera | How it measures | Depth picture | View | Range | Noise used |
|---|---|---|---|---|---|
| Kinect v2 | time of flight | 512 × 424 | 70 × 60° | 0.5-4.5 m | about 1.1 mm at 0.8 m in the middle, much worse in the corners [12, 13] |
| Kinect v1 | structured light | 640 × 480 | 57 × 43° | 0.5-4 m | 1.4 mm × distance² (m) [14] |
| RealSense SR305 | coded light | 640 × 480 | 69 × 54° | 0.2-1.5 m [15] | **not published**: assumed 4 mm × distance², 2-8 tested |
| RealSense D415 | active stereo | 1280 × 720 (simulated at 640 × 360) | 64 × 41° | from 0.45 m [16] | datasheet: under 2 % up to 2 m; assumed 1.4 mm × distance², 10 tested |

### 9.2 A low-resolution picture of the empty scene (turntable)

With the camera still, record the empty turntable once. Keep it as a grid of 4 × 4-pixel cells rather than full size. Each
cell holds four numbers:

- the typical depth (median);
- the nearest depth;
- how much it jitters (median absolute deviation);
- how often it has any depth at all.

Between cells the reference is smooth, so a flat table is exact. Where neighbouring cells jump by more than 3 cm, a cell
uses its nearest value instead, so a thin object isn't averaged into the wall behind it.

How a new picture is judged against the reference:

- **Tolerance.** A pixel's tolerance is the larger of what was measured and a floor from the camera's noise model, which grows towards the corners.
- **Two thresholds.** Pixels more than 5 times the tolerance in front of the reference are sure subject. Pixels more than 3 times in front are kept only if they join sure ones.
- **Specks.** Specks under 60 pixels go.
- **Moved check.** If more than 2 % of the flat room no longer matches, the app says the camera or table moved.

These ideas come from my spaghetti detector, Pasta Inspector. It never judges one picture on its own, only the change from
a learned reference, with the noise measured rather than guessed. It also checks itself.

| Turntable, made-up data | Object kept (median / worst) | Room kept |
|---|---|---|
| Old cut (nearest in the middle) | 0 % | about 11,700 px |
| Old empty scene, fixed 8 mm | 95.5 % / 49.5 % | 0 |
| **New, 4 px cells** | **99.2 % / 97.5 %** | 0 |
| New, 16 px cells | 79.9 % / 60.8 % | about 2,300 px |

**Its weak point** is a knocked camera. From about 1 degree of movement, room starts leaking through. The moved check
caught every case at 1° and above, and raised no false alarm when the camera was still or nudged by 0.12° or 0.4°.

### 9.3 Picking the object once and remembering it

Aim the middle of the picture at the object and hold still for six frames, or click on it. The app then:

1. finds the supporting plane under the spot you aimed at (RANSAC, using only points within 45 cm, so a far wall can't win);
2. takes the connected cluster standing on that plane;
3. remembers it as a standing **cylinder** in the tracker's coordinates.

Every later frame is moved by the tracker's pose and cut to the cylinder, plus a 4 cm margin for drift. If tracking is lost,
the app looks again where the object was last seen. It only accepts a find of the same size, and otherwise keeps nothing
rather than guess.

On a 70° arc next to the starting view it looked excellent: 98 % of the object kept, 85 % in the worst frame. **Over a full
orbit it doesn't.** In the median it keeps 91-93 %, and in the worst frame only 22 %, because the front view underestimates
how deep the object is. So the cylinder is half of the final cut, never the whole of it (9.6).

### 9.4 The picture cube

Start the scan with five pictures: front, left, back, right and top. Paint a generous outline round the object in each.
Then keep only what lies inside every outline. This is the classic **visual hull**, or shape from silhouette [17, 18].

Two properties decide how it can be used:

- **It always contains the real object** (if the outlines do), so it's a safe cutter.
- **It can't see hollows,** so it's useless as the shape itself.

Its known weakness is a single bad outline, which removes real object for good [19]. So the prototype lets one view disagree,
and the prompt says to paint generously.

| Made-up data, full orbit | Object kept (median / worst) | Room left in the model |
|---|---|---|
| Hull alone, outlines 6 px too big | 99.9 % / 95.9 % | 21 % |
| Hull alone, outlines 4 px too small | 98.6 % / 31.1 % | 4 % |
| Hull, automatic outlines (no painting) | 94.1 % / 33.2 % | 6 % |
| Two pictures only | — | 1.8 times too much |

Painting matters, generous is safer than tight, and the top view is not optional. Automatic outlines are fine on average and
dangerous in the worst case, so they need a human to glance at them.

**Even a perfect hull leaves 15-22 % room on every camera tested.** The table next to the object's base sits inside any
envelope. A narrow, close camera doesn't fix that.

### 9.5 Checkpoint pictures that audit the scan

Instead of carving, look at the finished scan from where each cube picture was taken, and ask whether it looks like the picture.
A depth picture says more than "the object is here". It also says "nothing is in front of this surface", the free-space test
of Merrell et al. [20]. A scan point that lands in front of what a checkpoint saw contradicts it.

The audit worked in the following way:

- Each frame gets a score from how many of its points contradict the checkpoints.
- A frame that stands out is named.
- That frame is then slid back into place against the others. If it then agrees, its pose was wrong; if not, its content was bad.

**It looked good, and then it didn't.** With the true object outline as the cut, it named 79 % of frames with a jumped pose
and 100 % of frames with spoiled depth. With the cuts the app would really use, it found 0-33 % before alignment and 0 % after.
That isn't because it's blind. The alignment had already pulled the jumped frames back, and the cut had already thrown the
spoiled pixels away. It is parked, kept for failures the simulator can't produce, such as a tracker slipping by tens of degrees
or a bumped object.

### 9.6 Multipass: rough first, refine last

My STL-to-STEP converter does a cheap roughing pass and refines last. The question was whether a scan can work the same
way, with the cube first, discarding what's out of place, then wrapping a voxel skin around the object at the end. It can, but
the order is different for hand-held and turntable scans.

<p align="center"><img src="docs/images/multipass-pipeline.svg" width="100%"><br><sub>The three routes. Hand-held Draft is the cube-first order; hand-held Fine is the most accurate; turntable cuts the room first.</sub></p>

**Hand-held: line up with the room in.** With the object on a table, the table, walls and floor move rigidly with it, so they
are free help. Microsoft's Kinect Fusion guidance says the same: a moving camera over a still scene "is much more robust as
there is a larger amount of varied data for camera tracking" [21].

| Hand-held, median pose error after alignment (degrees) | Kinect v2 | Kinect v1 | SR305 | D415 |
|---|---|---|---|---|
| Tracker alone (made-up drift) | 0.40 | 0.40 | 0.40 | 0.40 |
| Room in | **0.03** | **0.15** | **0.07** | **0.07** |
| Old cut (nearest in the middle) | 0.52 | 0.86 | 0.22 | 0.17 |
| Hull cut | 0.20 | 0.17 | 0.16 | 0.13 |
| Table kept, far room removed | 1.70 | — | — | — |

It's the far walls and corners that help, not "any room". Keeping just the table made it worse, because a plain plane lets
the alignment slide. The price is time: about 11-14 seconds for 24 frames instead of about 1. At high noise the result
flips. With the assumed noisiest SR305, the hull-cut alignment won (0.21° against 0.53°), so each camera's noise wants
measuring once (9.9).

<p align="center"><img src="docs/images/pipe_fig1_registration_by_cut.jpg" width="100%"><br><sub>Pose error after alignment, by what the frames were cut to. Room in (orange) wins hand-held on every camera, and collapses on the turntable (the two bars running off the top). Made-up data.</sub></p>

**Then cut with the hull AND the cylinder.** Each covers the other's weakness:

| Final cut | Room left | Object complete |
|---|---|---|
| Cylinder alone | 0 | 89-94 % |
| Hull alone | 15-22 % | over 99 % |
| Both | **0** | **96-97 %** |

**Then wrap.** Re-cut every frame to within 1 cm of a first, object-only model (table stripped, largest piece kept), and
*keep the poses*. That removes the last of the room, 0.000-0.002 on all four cameras, at no loss.

What didn't work:

- Lining up again after the wrap made the poses worse (0.03° to 0.3°).
- A third pass added nothing.
- Free-space carving can't tell room from object, because the room is real surface that every frame saw.

**The cube-first order is the best cheap one.** Cube, then a rough model, then discard every point more than 2 cm off,
line up, hull, wrap. It took about 2 seconds against 11-15, leaving 3-4 % room with 95 % of the object. That makes it a
natural **Draft** mode, with the room-in route as **Fine**. It loses parts once the tracker drifts badly (0.8° and 8 mm a
frame: 90 % complete, worst object 61 %).

**Turntable: the opposite.** The still room tells the alignment "nothing moved", and room-in alignment failed (3-5° median
error, against 0.39° for the tracker alone). Here the empty-scene picture (9.2) goes first and gives a model with no room
(96-99.8 % complete). For the alignment itself, use cylinder- or hull-cut frames, which gave 0.12-0.25°.

<p align="center"><img src="docs/images/pipe_fig2_pipeline_error.jpg" width="100%"><br><sub>Model error (room left plus object missing) for four pipelines, six camera set-ups. Lower is better. Made-up data.</sub></p>

### 9.7 Does colour add anything to depth?

The simulator was given textures, shading, cast shadows and the exposure and white-balance drift of real colour cameras. It
also drew two kinds of infrared picture: the Kinect v2's, lit by the camera itself, and the projected-dot kind the other three
cameras make.

<p align="center"><img src="docs/images/colour_fig1_example_frames.jpg" width="100%"><br><sub>The simulator's pictures: colour, grey, Kinect v2 infrared, projector infrared with the emitter on, and with it off. Plain room (top), busy room (middle), a scan frame (bottom). Made-up.</sub></p>

| Lining up, made-up data (median degrees) | Room in | Object only |
|---|---|---|
| Depth only | **0.044** | **0.15** |
| Grey | 0.052 | 0.47 |
| Colour | 0.092 | 0.46 |
| Kinect v2 infrared | 0.094 | 1.54 |
| Projector infrared, emitter on | 0.120 | 0.65, worst frame 19° |

- **Colour mostly doesn't help line frames up,** and it costs 3-4 times the time. It helped only with a badly drifting tracker.
- **Grey is as good as colour** wherever either helped. That's expected, because colour ICP [5] works on brightness.
- **Kinect v2 infrared** was worse than grey on ordinary objects. This was my wrong guess, kept here on purpose.
- **Plain round objects are hopeless:** a plain can or ball came out 1-5° wrong whatever the input.
- **Exposure drift:** if colour is used, match each frame's brightness first (Pasta Inspector again). That cut the worst frame from 4.5° to 1.1°.

**Where colour does pay: outlines.** Depth alone gives a clean outline, but it misses the object's base and misses a coin or
card altogether. Grey and colour edges paint the shadow in as object. **Colour plus Pasta Inspector's shadow test** solves
that: a shadow is darker but keeps its colour, while a real edge changes colour. That combination found all of the object
with 84 % precision. It fails in one case, an object that is just a darker shade of the table's own colour.

<p align="center"><img src="docs/images/colour_fig2_outlines.jpg" width="100%"><br><sub>Outlines from depth, grey, colour, colour with the shadow test, and infrared. Green: right. Red: too big (shadow). Blue: missed. Made-up.</sub></p>

**A per-frame label map** marks each pixel as normal, shadow, highlight or badly exposed, with a brightness level. It's cheap:
25-38 ms and 5 kB a frame. But it was weaker than hoped:

- The shadow labels over-mark, flagging much that isn't shadow.
- The highlight labels mostly missed.
- It gave a small texture gain (about 4 %) and no alignment gain.
- Using it to edit outlines made the outlines worse.

Labelling before JPEG compression is somewhat better, because JPEG blurs colour detail.

**So:** line up on depth, outline with colour plus the shadow test, and add colour texture last without the shadow pixels. A
colour pose-refinement at the end didn't improve the texture and made poses worse.

**Disk:** about 0.45 MB a frame with full-HD colour, so 20 GB holds over 20 minutes at 30 fps.

### 9.8 A bug found on the way

Scantastic's colour alignment (`_colored_icp`) runs Open3D's colour ICP with no robust kernel, so a few bad points can drag
the whole fit. The depth alignments in the simulation use one. In one simulated scene that alone made colour alignment 6-8
times worse (0.16-0.22° against 0.013° with a Tukey kernel). The fix is one argument. It's listed for the next release and
needs a real scan to confirm.

### 9.9 Corrections to my own earlier notes

- The cylinder lock's 98 % / 85 % was measured too close to the starting view. Over a full orbit it's 91-93 %, with a worst frame of 22 % (9.3).
- The checkpoint audit's 79 % / 100 % used the true outline as the cut (9.5).
- The simulator let the camera drive into furniture and showed surfaces closer than the Kinect's 0.5 m minimum. One frame of the early checkpoint runs was garbage. Fixed for every later run.
- GrabCut, the usual tool for snapping a painted outline to an edge, is listed as **expired** on Google Patents (US 7,660,463) [22]. Earlier notes said to avoid it.

### 9.10 What to measure on real hardware first

1. **Room in or cut, hand-held.** Line the same 24 real frames up both ways and look for a doubled surface. This decides the Fine pipeline.
2. **Each camera's noise.** Point it at a flat wall at 0.5, 1 and 1.5 m, 30 frames each, using the sensor check in 4.11. This settles the SR305 and D415 assumptions.
3. **Five painted outlines.** Time how long they take, and check whether edge snapping keeps them on the generous side.
4. **Turntable.** Scan a mug with the empty-scene reference and cylinder-cut alignment, and check the turntable top is gone.

## 10. Defensive disclosure

This section is written to be read as prior art. It describes methods implemented in Scantastic (versions 0.9.0 to 0.11.0, source published at the repository below), and variations of them. **All of them are dedicated to the public.** Anyone may use them, free, for any purpose. The purpose of publishing them is to make it hard for anyone to patent them and restrict their use. Where a number is given, any other value that does the same job is also disclosed. **Not legal advice.**

Version 1.2 (December 2026) covers Scantastic research up to December 2026, including the Kinect add-on prototypes (D14 to D20, with the supporting tests in section 9).

**D1. Choosing between live stitching and record-then-stitch by measuring the computer.** On first start (or on demand) the software times a representative step of its own live processing (feature extraction and matching on a synthetic image; or any other step of the real pipeline) and reads the processor thread count (or, as a variation, memory too). Below a threshold it selects a mode where scanning only records frames (optionally pre-cleaned, rate-limited) and all alignment runs afterwards. The choice is shown to the user with an expected-time warning, and the user can override it. Variations: re-measuring periodically or while scanning; switching modes mid-scan when frames start to drop; thresholds on battery state, temperature or other load; recording at reduced resolution; recording only frames that pass a motion or sharpness test.

**D2. Crash-tolerant deferred stitching.** The deferred alignment runs in a separate operating-system process with a frame budget derived from free memory (a share of it divided by a per-frame cost, clamped to limits). If the process dies, it is restarted on a subsampled set of frames (every 2nd, then every 4th; or any decreasing subset), a bounded number of times. A process that dies before reporting any progress is treated as a different failure from running out of memory. The recording’s index is written atomically (to a temporary file, then renamed) at a decreasing frequency as the recording grows, so a crash loses only the last few frames. Variations: splitting the recording into overlapping chunks that are stitched and then joined; spilling to disk; any other subset rule (by motion, by time, by sharpness).

**D3. Motion-based thinning before global alignment.** A lightweight tracker follows the camera through every recorded frame; only frames that have turned or moved more than a threshold (6° or 3 cm; or any other threshold, including one adapted to the object size or the overlap) from the last kept frame are passed to the expensive alignment, together with their tracked poses as starting guesses. On a turntable, a fixed number of frames spread evenly over the turn.

**D4. Track-scoped, source-weighted pose priors.** Each starting guess carries its source (live tracker, recording tracker, picture features, marker ring) and a track identifier. Guesses from different tracks are never compared or chained. The tolerance with which a guess may overrule a shape-based alignment depends on its source (tight for a keyframe tracker, loose for a drifting frame-to-frame tracker). A guess with low confidence is replaced, for checking purposes, by an independent pairwise estimate from the two frames’ own picture features.

**D5. Drift-bounded loop-closure acceptance.** A loop closure between two frames is accepted without image-feature confirmation only if it moves the frame by no more than a bound that grows with the number of chain steps between the frames, with a small allowance per step that image features vouched for and a large allowance per step they couldn’t (2° + 0.25°/vouched + 5°/unvouched, and 8 mm + 2 mm/vouched + 30 mm/unvouched; or any monotonic function of those counts, step lengths or step confidences). Image-feature confirmation requires both a minimum number of agreeing matches and that the features do not clearly prefer their own best estimate; and any closure the two frames’ own features contradict is rejected. Variations: the same bound applied to chain steps or relocalisation; bounds expressed as covariance in the pose graph instead of accept/reject.

**D6. The still room as a referee.** In handheld scanning of an isolated object, a down-sampled copy of the whole scene (before the object is cut out) is kept per frame. Where image features can’t vouch for a step, the scene copies are aligned coarse to fine from several guesses. Among fits that pass overlap and error thresholds, the one most image-feature matches agree with is chosen, and it overrules the object’s own fit only if the features side with it at least as much. Also: when image features say the camera stood still while the object’s shape says it moved, the software concludes the object was moved in front of a still camera, stops the features from overruling, and suggests a turntable mode.

**D7. Turntable poses as one axis plus angles.** With a still camera, every pairwise step is treated as a rotation about one common axis. The axis is fitted to all steps, off-axis steps are re-tried at an angle from image features or neighbouring steps, and each frame’s pose is the cumulative angle. Axis (tilt and position) and all angles are then refined jointly by least squares over pairs of nearby frames (each frame’s nearest few within 45°; or any other choice of pairs), together with full-turn closures where the scan goes all the way round, with each angle held near its measured step. A free 6-degree-of-freedom refinement is skipped in this mode, and if the steps don’t fit one axis the scan falls back to free handheld-style alignment. Static scenery is removed by an empty-scene snapshot or by detecting the table plane and a turntable top (a flat layer parallel to and above the table, wider than the object). Image keypoints near the object outline are excluded in this mode only. Variations: a printed marker ring giving angles directly (ArUco, AprilTag, coded dots, a printed angle scale); a motorised turntable reporting angles; any mix of these as priors.

**D8. Exact cropping of the target in colour ICP.** When aligning a frame to a much larger target (a fused model, a previous scan), the target is cropped to the region within a margin of the frame’s starting position, where the margin is at least the colour-gradient neighbourhood radius plus the match distance plus an allowance for movement (5 times the match distance in the implementation). The result is accepted only if the frame moved less than the allowance and its fitness and error, re-scored against the whole target, are unchanged; otherwise the alignment is redone on the whole target. Variations: caching target gradients instead; tiling the target; any margin derived the same way for other neighbourhood-based ICP variants.

**D9. Order-preserving parallel alignment with fail-safe helpers.** Independent alignment tasks (loop-closure candidates, multiple starting guesses for one step) are run in helper processes holding copies of the frames, with the main process also working, and answers re-ordered to the original task order so the result equals a single-process run. Helpers are tied to the main process by a pipe and a watchdog; a task that fails in a helper is run only by the main process thereafter; the helper count is limited by free memory; random number generators used in alignment are seeded per call so results don’t depend on which process ran which task.

**D10. A graphics-card gate made of the real work.** Before an accelerator is used, a separate process runs the same alignment and fusion steps on it and on the processor with synthetic input, and the accelerator is enabled only if the answers agree within a tolerance. During use, any accelerator error disables it for the rest of the job and the affected step is redone on the processor; an accelerator error is never interpreted as a negative result (such as “no overlap”). The card list shown to the user gives, per card, whether it can be used and why not.

**D11. A flat-wall sensor map for depth cameras.** The camera is held still in front of a flat wall; a smooth low-order surface is fitted to 1/depth across the image, robustly; pixels are classified as flicker (temporal noise well above typical), steady offset (bias well above typical spread) or missing (enclosed holes), each with an absolute floor scaled to a reference distance. The classes are shown as separate maps and can be excluded from scanning, together or individually. Variations: other reference targets (a sphere, a printed pattern); repeating the check over time to track wear.

**D12. Live-scanning feedback.** A “tracking lost” banner on the live picture when a keyframe tracker can’t place the current frame; speed warnings from image motion and depth change; distance colouring towards a best working band; automatic averaging of frames when the camera is still; and captures queued off the camera’s thread, bounded, with a generation counter so cleared scans don’t receive stale captures.

**D13. Per-frame removal of areas that moved.** After alignment, a coherent patch of one frame (a minimum point count and maximum share of the frame) that sits much further from the other frames than the scan’s typical offset, while the rest of that frame agrees, is excluded from that frame only, and the corresponding pixels are excluded from fusion.

**D14. A low-resolution empty-scene reference with a per-cell noise model.**

The scene is recorded empty from a still camera. Each cell of a coarse grid stores:

- a typical depth;
- a nearest depth (or a near percentile);
- a measured spread;
- a valid share.

Between cells the reference is interpolated. Where neighbouring cells differ by more than a step threshold, the nearest value
is used instead.

Each pixel's tolerance is the larger of the measured spread and a floor from a sensor noise model that may rise with distance
and towards the image corners. Pixels are classified with two thresholds and hysteresis (weak regions are kept only if they
contain enough strong pixels), and small pieces are dropped. Pixels with no depth in the empty scene count as unknown and are
kept only if joined to sure subject pixels. The share of flat-room pixels that disagree with the reference is monitored to
warn that the camera or scene moved.

*Variations:* any cell size, including adapting it to distance; updating the reference slowly from frames judged empty; any
pooling rule (minimum, maximum, percentile); storing the reference as a compressed array or an image.

**D15. Designating an object once and cutting every later frame with a remembered volume.**

A designation finds the supporting plane near a pointed-at pixel (aim and hold for several frames that must agree, or a
click), then the connected cluster above it. That cluster is stored as a volume (a cylinder, box or other primitive) in the
tracker's coordinate frame. Every later frame is transformed by the tracker pose and cut to the volume plus a drift margin.

When tracking is lost, the object is searched for near its last seen position. A find is accepted only if its size is
consistent with the stored one; otherwise nothing is kept.

*Variations:* intersecting this volume with any other envelope (D16); re-estimating the volume as more of the object is seen.

**D16. A picture-cube envelope as a cutter combined with a designation volume.**

A small set of prompted views (for example front, left, back, right and top) is outlined, by painting, by automatic
segmentation, or by painting snapped to image edges. The views are back-projected into a voxel hull that tolerates a set
number of disagreeing views and is grown by a margin.

The final model is cut by the intersection of that hull with a designation volume (D15), using the poses from the main
alignment.

*Variations:* any number of views; extra views from separate high-resolution photos posed by feature matching against the
depth frames; probabilistic hulls; using the hull's estimated size as a sanity check shown to the user.

**D17. Sequence-dependent use of scene structure in alignment.**

For a moving camera with a static scene, frames are aligned with the surrounding scene included (within the sensor's range),
and the object is cut out only afterwards for the model. For a static camera with a moving object (turntable), static scenery
is removed before both alignment and fusion.

The choice may be made from the capture mode, from measured sensor noise, or from a test of whether image motion of the scene
is near zero.

*Variations:* weighting scene points rather than including or excluding them; down-sampling the scene more coarsely than the
object.

**D18. Multipass scan processing, roughing to refinement.**

A cheap first pass builds a rough object model from a few prompted views. Scan points farther than a distance from that
model are discarded before alignment, and the alignment, envelope cut and wrap follow. This runs as a "draft" mode beside a
"fine" mode (D17 alignment, then D16 cut, then wrap).

The wrap re-cuts every frame to within a margin of an object-only first model (supporting plane stripped, largest connected
piece kept), keeping the existing poses rather than re-aligning.

*Variations:* any margins; repeating the wrap; switching from draft to fine automatically when measured tracker drift is high.

**D19. Free-space checkpoint audit.**

Selected frames with known poses act as checkpoints. Every other frame's points are projected into each checkpoint, and
points landing in front of the checkpoint's measured surface, beyond a distance-dependent tolerance and away from depth
edges, count as violations. Frames whose violation share stands out on a robust (median and spread) score are named.

The reason is then diagnosed by re-aligning the frame to the others:

- if it then agrees, its pose was wrong, and the correction is reported;
- if not, its content was bad.

A pose step that persists from one frame on is found by comparing violation shares across the split.

**D20. Appearance used by stage.**

The stages use different inputs:

- **Alignment:** depth only, or brightness only (no hue).
- **Outlines:** colour with a chromaticity shadow test. A pixel darker than its local reference but with the same chromaticity counts as shadow, not object.
- **Texture:** colour, applied last, with optional per-frame brightness matching and optional exclusion of pixels labelled shadow, highlight or badly exposed.

The label map is computed at capture time, before lossy compression, and stored as a small code image with a code table.

*Variations:* infrared amplitude in place of brightness; any label set or code format; using the labels to predict shadows
from the model for validation.

## 11. Limits, and what hasn’t been tested

- **None of the 0.9.0 to 0.11.0 methods has been run on a real camera yet.** The real photos in this paper are from earlier versions.
- All measured results are from made-up scans with a made-up noise model and texture.
- Not run: a real 7th-gen i3, a computer with more than 2 cores, any graphics card, a real out-of-memory death of the stitching process, the Windows launcher, a printed marker ring, a printed scan target.
- 1 of 20 held-out handheld scans still fails (a plain blob), and record-now-stitch-later had 2 of 20 with a stray frame.
- **Section 9 is entirely simulated.** The sensor profiles come from datasheets and papers, or are labelled assumptions. The SR305's noise isn't published.
- **The simulator doesn't model** real trackers (its drift is a smooth random walk), real colour cameras, motion blur, stereo holes on plain surfaces, Kinect v2 multipath, or hollow, shiny and black objects.
- **None of section 9's prototypes is wired into the app yet.** The empty-scene reference is in a Kinect add-on, and the rest are research code.

## 12. Credits and how this was made

- **Built on:** Open3D (MIT) [10], OpenCV (Apache-2.0) [11], Intel’s librealsense (Apache-2.0), NumPy, Pillow and Python’s tkinter.
- **Written with help from Claude** (Anthropic’s AI assistant), which wrote much of the code, ran the benchmarks and drafted this paper. The camera, the scratches, the bug reports from real hardware and the decisions are mine. Every number above came from code that was run, and the made-up ones say so.
- **Not affiliated** with Intel, Prowise, or anyone else named here. RealSense is a trademark of Intel.

Everyone who sends a test result, a correction or prior art I missed will be credited in the next version.

## References

1. R. A. Newcombe et al., “KinectFusion: Real-time dense surface mapping and tracking”, ISMAR 2011.
2. T. Whelan et al., “ElasticFusion: Dense SLAM without a pose graph”, RSS 2015; A. Dai et al., “BundleFusion”, ACM TOG 2017.
3. C. Campos et al., “ORB-SLAM3”, IEEE T-RO 2021. https://github.com/UZ-SLAMLab/ORB_SLAM3
4. S. Choi, Q.-Y. Zhou, V. Koltun, “Robust Reconstruction of Indoor Scenes”, CVPR 2015. https://openaccess.thecvf.com/content_cvpr_2015/html/Choi_Robust_Reconstruction_of_2015_CVPR_paper.html
5. J. Park, Q.-Y. Zhou, V. Koltun, “Colored Point Cloud Registration Revisited”, ICCV 2017.
6. “Robust loop closures for scene reconstruction by combining odometry and visual correspondences”, ICIP 2016. https://users.aalto.fi/~kannalj1/publications/icip2016b.pdf
7. US 9,639,943 B1, “Scanning of a handheld object for 3-dimensional reconstruction”. https://patents.google.com/patent/US9639943
8. US 9,443,350 B2, “Real-time 3D reconstruction with power efficient depth sensor usage”. https://patents.google.com/patent/US9443350
9. US 2003/0202691, “Calibration of multiple cameras for a turntable-based 3D scanner”. https://patents.justia.com/patent/20030202691
10. Q.-Y. Zhou, J. Park, V. Koltun, “Open3D: A modern library for 3D data processing”, 2018. https://www.open3d.org
11. E. Rublee et al., “ORB: an efficient alternative to SIFT or SURF”, ICCV 2011; S. Garrido-Jurado et al., “Automatic generation and detection of highly reliable fiducial markers under occlusion” (ArUco), Pattern Recognition 2014.
12. L. Tölgyessy et al., "Evaluation of the Azure Kinect and its comparison to Kinect V1 and Kinect V2", Sensors 2021. https://pmc.ncbi.nlm.nih.gov/articles/PMC7827245/
13. H. Sarbolandi, D. Lefloch, A. Kolb, "Kinect range sensing: structured-light versus time-of-flight Kinect", 2015. https://arxiv.org/abs/1505.05459
14. K. Khoshelham, S. O. Elberink, "Accuracy and resolution of Kinect depth data for indoor mapping applications", Sensors 2012. https://pmc.ncbi.nlm.nih.gov/articles/PMC3304120/
15. Intel RealSense SR30x product datasheet. https://www.mouser.com/datasheet/2/612/RealSense_SR30x_Product_Datasheet_Rev_002-1665917.pdf
16. Intel RealSense D400 series datasheet. https://www.intel.com/content/dam/support/us/en/documents/emerging-technologies/intel-realsense-technology/Intel-RealSense-D40-Series-Datasheet.pdf
17. A. Laurentini, "The visual hull concept for silhouette-based image understanding", IEEE TPAMI 1994; lecture notes: https://www.sci.utah.edu/~gerig/CS6320-S2013/Materials/CS6320-S2013-Shape-from-Silhouttes-I.pdf
18. K. N. Kutulakos, S. M. Seitz, "A theory of shape by space carving", IJCV 2000. https://www.cs.toronto.edu/~kyros/pubs/00.ijcv.carve.pdf
19. J. L. Landabaso, M. Pardàs, J. R. Casas, "Reconstruction of 3D shapes considering inconsistent 2D silhouettes", 2006. https://imatge.upc.edu/web/sites/default/files/pub/cLandabaso06a.pdf
20. P. Merrell et al., "Real-time visibility-based fusion of depth maps", ICCV 2007. https://paulmerrell.org/wp-content/uploads/2021/06/Merrell_DepthMapFusion07.pdf
21. Microsoft, Kinect Fusion (Kinect for Windows SDK 1.8 documentation). https://learn.microsoft.com/en-us/previous-versions/windows/kinect-1.8/dn188670(v=ieb.10)
22. US 7,660,463, "Foreground extraction using iterated graph cuts" (GrabCut), status on Google Patents. https://patents.google.com/patent/US7660463
23. M. Camplani et al., "Modelling depth for nonparametric foreground segmentation using RGBD devices", 2016. https://arxiv.org/abs/1609.09240
24. B. Zuo et al., "Interactive visual hull refinement for specular and transparent object surface reconstruction", ICCV 2015. https://openaccess.thecvf.com/content_iccv_2015/papers/Zuo_Interactive_Visual_Hull_ICCV_2015_paper.pdf
25. Q.-Y. Zhou, V. Koltun, "Color map optimization for 3D reconstruction with consumer depth cameras", SIGGRAPH 2014; Open3D tutorial: https://www.open3d.org/docs/latest/tutorial/pipelines/color_map_optimization.html

## How to cite

Armstrong, M. (2026). _Icy Ewe: 3D scanning on the cheap. A hobbyist’s field guide and a defensive publication._ Version 1.2, 17 December 2026 (first published as “Depth Perception”, 2 November 2026). https://github.com/The-Dorkknight/icy-ewe

**Software:** Scantastic, https://github.com/The-Dorkknight/scantastic (PolyForm Noncommercial 1.0.0; source-available).

**Licence:** this paper’s text and figures are CC BY-SA 4.0. The methods in section 10 are dedicated to the public.

## Files in this repository

| Path | What it is |
|---|---|
| [`README.md`](README.md) | The whole paper (this file) |
| [`icy-ewe-v1.2.pdf`](icy-ewe-v1.2.pdf) | The same paper as a PDF, built from this file; the last pages and the PDF attachments carry the repo source |
| [`docs/images/`](docs/images/) | The paper’s pictures, compressed |
| [`archive/kinect-addon-notes/`](archive/kinect-addon-notes/) | Research notes, results and logs from the Scantastic Kinect add-on (section 9) |
| [`archive/pipeline-sim/`](archive/pipeline-sim/) | Multipass pipeline simulation results and the simulator code (section 9.6) |
| [`archive/appearance-sim/`](archive/appearance-sim/) | Colour-versus-depth simulation results (section 9.7) |
| [`CHANGELOG.md`](CHANGELOG.md) | What changed between versions |
| [`CITATION.cff`](CITATION.cff) | Citation metadata |
| [`LICENSE.md`](LICENSE.md) | Licences: text and figures CC BY-SA 4.0; code in `archive/` PolyForm Noncommercial 1.0.0 |

## Licence

The text and figures of this paper are licensed under CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0/). The code in `archive/` is licensed under PolyForm Noncommercial 1.0.0 (https://polyformproject.org/licenses/noncommercial/1.0.0/). The methods described in section 10 are dedicated to the public. See [`LICENSE.md`](LICENSE.md).

Required Notice: Copyright Matthew Armstrong (https://github.com/The-Dorkknight)
