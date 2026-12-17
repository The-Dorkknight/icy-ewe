# Does colour add anything to depth? (greyscale first pass, colour last)

*Scantastic add-on 0.7.0-wip research note, 17 Dec 2026. Text CC BY-SA 4.0. Research and write-up: Opus; simulation: a Sonnet agent, checked by Opus.*

**Made-up pictures only** (ray-cast room with textures, shading, shadows, auto-exposure drift; Kinect-v2-style IR and projector-pattern IR). No real camera, ink, lighting or auto-exposure. Small samples (3-5 objects a case). Full tables: `appearance-results.md`. Rendering check: `fig1_example_frames.png`.

## Verdicts (and what I predicted on 17 Dec, corrected)
| Question | Result | My prediction |
|---|---|---|
| Does appearance improve alignment over depth ICP? | **Mostly no.** Room in: depth 0.044 deg, grey 0.052, RGB 0.092, at 3-4x the time. Object-only: depth 0.15, grey/RGB 0.46. Colour only helped with a bad tracker (0.8 deg + 8 mm a frame), room in | Expected some gain on patterned plain shapes: **not confirmed** |
| Is grey enough? | **Yes**: grey = RGB wherever alignment was stable | Confirmed |
| Kinect v2 IR better than grey? | **No** on ordinary objects (0.094 vs 0.052 room-in; 1.54 vs 0.47 object-only). It only won where grey suffered exposure drift | **Refuted** |
| Projector-pattern IR hurts? | Partly: worst frames of 19 deg on piles; emitter-off frames behave like weak grey | Partly confirmed |
| Plain round objects (can, ball) | **Nothing rescues them** (1-5 deg, worst frames 14-35 deg) | Confirmed |
| Outlines (picture cube) | Depth outlines: cleanest hull but miss the base and miss flat things (coin, card) entirely. Grey/colour edges include the shadow. **Colour + Pasta Inspector chroma shadow test: best all-round** (recall 1.00, precision 0.84). Fails when the object is a darker version of the table's own colour | Confirmed, with that new failure case |
| Exposure matching (Pasta Inspector `pair_diff`) | Worth it if colour is used: worst frame 4.5 -> 1.1 deg | Confirmed |
| Colour pose-refinement at the end | Did not improve texture; made poses worse | Not expected |
| Per-frame label map (shadow/highlight/exposure codes) | Cheap (25-38 ms a frame, 5 kB). Shadow labels find shadows but over-mark (precision 0.13-0.31); highlight labels miss. Small texture gain (-4 %), no alignment gain, and harmful if used to edit outlines. Labelling before JPEG is somewhat better (5-22 points) | Weaker than hoped |

## Where colour goes in the pipeline
1. **Alignment: depth only** (with a robust kernel, see below). Keep coloured ICP as an option for a shaky tracker, using grey plus exposure matching.
2. **Picture cube outlines: colour + chroma shadow test**, with depth as the cross-check; hull = their agreement. This is the one place colour clearly pays, and only on 5 pictures.
3. **Texture: colour at the end**, averaged without shadow-labelled pixels; skip the pose refinement.
4. **Label maps**: optional, texture only. Not worth storing for alignment.

## A real bug found in the app (worth fixing now)
`scantastic._colored_icp` uses Open3D coloured ICP **without a robust kernel**. In the simulation that alone made it 6-8x worse (0.16-0.22 deg vs 0.013 with a Tukey kernel; one scene, one draw). Fix: pass `TransformationEstimationForColoredICP(kernel=o3d.pipelines.registration.TukeyLoss(k))` with k about the fine correspondence distance. Needs the 0.11.0 source to apply safely, and a real-scan check.

## Disk (measured on simulated frames)
Colour JPEG q90 at depth resolution 28 kB, depth PNG 127 kB, label PNG 5 kB; 1080p JPEG about 290 kB (synthetic, real photos will be bigger). Grey is not worth storing (102 kB, 1-2 ms to recompute). About 0.45 MB a frame with 1080p colour, so 20 GB holds roughly 40,000 frames (over 20 minutes at 30 fps).

## Cannot say
Real IR reflectance of inks, real auto-exposure, motion blur, real colour-to-depth registration error on Kinect v2, how faint a pattern still helps (the sweep was noise), and anything below a factor of 2 on symmetric objects.
