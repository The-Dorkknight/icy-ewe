# Kinect v2 on Linux: why it was not recognised, and what the installer does

Written 13 December 2026 for the Kinect add-on 0.1.0-wip. All measurements are from a test
machine with **no Kinect attached**; nothing here was tried with real hardware.

## The report

"On Linux at least Kinect 2 wasn't recognised, no download prompt was brought up."

## What was wrong

1. **Nothing ever offered to install the driver.** By design (KINECT.md, 0.3.0) the Kinect drivers
   were "installed by you". The only hint was a line in the status bar, and only after Camera type
   had been switched to Kinect by hand.
2. **Plugging a Kinect in did nothing while Camera type said RealSense.** The plug-in watcher only
   looks for the camera type that is selected.
3. **With Kinect selected, a missing driver failed quietly.** The watcher started the camera, the
   driver was missing, and the result was one line of status text ("A camera is plugged in but would
   not start...").
4. **The manual instructions would not have worked either.** `pip install pylibfreenect2` was tried
   on Python 3.13 and 3.12 and found three separate problems (below).

## The three problems in the manual route

| Step | Problem | Fix used |
|---|---|---|
| Build `pylibfreenect2` 0.1.4 (the newest on PyPI) | Its Cython code needs Cython 0.29; with Cython 3 or with numpy 2 headers the build stops ("NumPy Cython headers require Cython 3" / "'ndarray' is not a type identifier") | Build with `numpy<2`, `Cython<3`, `--no-build-isolation`. The app already pins numpy below 2. |
| Import `pylibfreenect2` | It imports `pkg_resources`, which setuptools 81 and later no longer ship | `setuptools<81` in the scanner's environment |
| Import `pylibfreenect2` | It cannot find `libfreenect2.so` when that is installed in `~/freenect2/lib` (not on the loader's path) | Build with `LDFLAGS=-Wl,-rpath,~/freenect2/lib`; `kinect_camera.import_driver` also pre-loads the library from the usual places |
| Python 3.13 | Not tried further: the build fails on 3.13 in this combination, and the app's own Python is 3.12 or older | The installer says so |

## The fix

- `kinect_setup.py` watches the USB list in /sys every 4 seconds (cheap) once the window exists. A
  Kinect (USB 045e: 02c4, 02d8 or 02d9 for v2; 02ae or 02bf for v1) that has no driver or no USB
  rule gets one question, **"Install the Kinect driver?"**. A Kinect plugged in while Camera type says
  RealSense also gets "Switch Camera type to Kinect?" (only if no RealSense is plugged in). A Kinect v2
  on a USB 2 socket gets a note (it needs USB 3).
- **Yes** starts `Kinect-Setup-Linux.sh` in a terminal window; the app shows minutes so far, the current
  step and the seconds since the log last changed. If the log is silent for 15 minutes the app says the
  install seems to have stopped.
- **No** is remembered; the **Install Kinect driver...** button stays in the Camera panel.
- The window no longer imports a Kinect driver into its own process just to see whether it exists
  (`driver_status_light`).

## What the script was tested with

Run from a clean state (no libfreenect2, no pylibfreenect2) on Ubuntu 24.04, Python 3.12.3, 4 cores:

- apt packages installed; libfreenect2 v0.2.1 cloned and built; installed to a private prefix;
- the USB rule copied (`90-kinect2.rules`: mode 0666 for 045e:02c4, 02d8 and 02d9, so no log-out is needed
  once the Kinect is replugged);
- `pylibfreenect2` 0.1.4 built and installed into a fresh virtual environment;
- `import pylibfreenect2; Freenect2().enumerateDevices()` returned **0** (no Kinect attached).

Packet pipelines exposed by that build: `CpuPacketPipeline` and `OpenGLPacketPipeline` (no CUDA or
OpenCL). `kinect_camera` already tries the graphics ones first and falls back to the processor; on a
PC with no graphics card the processor pipeline is used, which is slow for a Kinect v2 (it has to
decode 30 depth frames a second) and is the first thing to look at on a 7th-gen i3.

## Not tested

- A real Kinect v1 or v2, on any system, including whether the colours line up with the depth, whether
  the picture is mirrored (`KINECT_V2_UNMIRROR`), and the speed of the processor pipeline.
- Linux Mint (apt is the same as Ubuntu's; the package names were checked on Ubuntu only).
- The Kinect v1 route in the script (`v1`): written to the upstream instructions, not run.
- Wayland-only systems with no terminal program from the list the script tries.
- Python 3.13 or newer for the driver.
