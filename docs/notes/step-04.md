# Step 4 teaching note: the Android app, ARCore on the A56, and capture mode

*For Sumantha, Suchand, Srajan and Vishwas. Read this before a review so any of you can explain what runs on the phone today, what we measured on the Galaxy A56, and why two of those measurements changed the design.*

## 1. What Step 4 built, and why it matters
Step 4 put BeliefNav on the phone:
- **the app**: every screen from `UX.md` (onboarding, home, results, guidance in every state, arrival, settings, about) in light, dark and high-contrast themes, with spoken guidance, short sounds, vibration patterns and on-device voice input. A demo walk drives the *real* phone engine from Steps 1 and 2, so the full flow works without a map or a server;
- **an ARCore session** with a live pose display and a capability report of the phone;
- **the two capture paths** a localization query needs: a small routine image and an on-demand high-resolution image, each paired with the pose of its own frame;
- **capture mode**, which records mapping sessions for Step 6: poses, images or an MP4 recording, depth, IMU, Wi-Fi, clock samples, heat, and the operator's taps;
- **a study-mode stub** with consent, a random participant code and a locked condition;
- **device tests** T1 to T4 and T7 to T10 of docs/17. T2, T4 and T9 ran and passed. The walking tests wait for the next college visit (D-0072).

Why it matters: the phone's limits (camera streams, clocks, heat) decide how we map and how often we can send queries. We measured them before scanning the building.

## 2. How it works

**The app.** Screens are written in Jetpack Compose. Colours, sizes and type come from one file, `design/tokens.json`, turned into Kotlin by a script, so the three themes cannot drift apart. Every user-facing sentence is a string resource. A script of a simulated walk feeds the same `EngineSession` that the replay runner uses, so the guidance screen shows what the engine really decides.

**ARCore session.** A `GLSurfaceView` renders the camera picture with our own small shader. On the GL thread each frame we call `session.update()`, record the frame's pose and intrinsics in a ring buffer (3 seconds, no images), and update the pose display ten times a second.

**Two capture paths.**
- *Routine*: the 1920x1080 CPU image is copied and released at once. A worker box-averages it down to 640x360 and encodes a JPEG.
- *High resolution*: the camera texture is drawn into an off-screen image and read back through two pixel buffers. The read of frame N is collected in frame N+1, so the GL thread never waits for the GPU. The result is scaled to 1600x900.
- Either image is stamped with the **ARCore frame timestamp** and finds its pose in the ring buffer by that timestamp.

**Capture mode.** Recording starts on the first tracked frame. Every frame writes one line of `frames.jsonl`. Every sixth frame saves a JPEG (or the whole session is an ARCore MP4 with our pose track). Depth comes three frames later. The IMU goes to a CSV file, Wi-Fi scans as fast as Android allows, a clock sample every 60 s, and heat, battery and memory every 10 s. Every file follows a shared contract (`schemas/capture/v1`), so the Python mapping pipeline reads exactly what the phone writes.

**Key files to open.**
| Topic | File |
|---|---|
| Screens and themes | `apps/android/app/src/main/kotlin/org/beliefnav/app/ui/` |
| Demo walk on the real engine | `app/.../demo/DemoWalk.kt`, `decision/.../EngineSession.kt` |
| Speech, sounds, vibration | `app/.../feedback/` |
| ARCore session, renderer, report | `apps/android/ar/src/main/kotlin/org/beliefnav/ar/ArSession.kt`, `ArRenderer.kt`, `CapabilityReport.kt` |
| Ring buffer, routine and readback paths | `ar/.../FrameRing.kt`, `Yuv.kt`, `TextureReadback.kt`, `Jpeg.kt` |
| Device tests | `ar/.../CaptureTest.kt` (T2), `OcrTest.kt` (T3), `SoakTest.kt` (T1) |
| Capture mode | `apps/android/capture/src/main/kotlin/org/beliefnav/capture/CaptureRecorder.kt` |
| Capture contracts | `server/beliefnav_core/src/beliefnav_core/schemas/capture.py`, `core-contracts/.../capture/Capture.kt` |
| Clock conversion | `core-frames/.../clock/ClockMap.kt` |
| T4 and T9 analysis | `server/eval/src/beliefnav_eval/t4_clock.py`, `t9_recording.py` |

## 3. Worked example with real numbers
**The clock test (T4, E-04-03).** One of us walked around a room for 1 minute 44 seconds with capture mode on. The session has 3,066 tracked frames and 26,011 gyroscope samples.
- *Which clock?* The clock samples show ARCore frame times about 0.2 s behind `elapsedRealtimeNanos` (the boot clock), but 376,183 s (4.4 days) away from `System.nanoTime()`. The difference is the time the phone spent in deep sleep since it was switched on. So ARCore on the A56 uses the boot clock, the same clock as the IMU. Our specs had assumed the other one.
- *How well do they agree?* We computed how fast the phone turns from two independent sources: the gyroscope, and the change between consecutive ARCore poses. Shifting one curve against the other, the best match is at **0.17 ms**, with correlation 0.996. The limit is 5 ms.
- *What would have gone wrong?* The planned conversion would have moved every IMU event (stairs, lifts, gyro checks) by 4.4 days. Now `ClockConfig.arcore_clock = BOOTTIME` passes sensor times through unchanged (D-0071).

**The capture paths (T2, E-04-02).** Over 30 captures each, a routine image took p95 19.4 ms to convert and encode (limit 20). A high-resolution readback cost p95 14.0 ms of GL-thread time (limit 30). No frame was dropped in about 700 frames. A thumbnail of the readback matched the CPU image of the same frame with correlation 0.9999998, so the readback is upright.

## 4. Likely examiner questions
- **Why not just use the current pose for a query?** The pose changes while the image is encoded and sent. Pairing by the frame's own timestamp is exact. We even found that the CPU image's own timestamp is 2.9 ms off, so we use the frame's.
- **Why read the camera texture back instead of using a bigger CPU image?** The texture is always 1080p and the readback is asynchronous: it costs 14 ms of GL time and drops no frames. We read it only on demand (prompts, signs).
- **How do you know ARCore and the IMU agree in time?** T4 cross-correlates the two rotation speeds: 0.17 ms residual.
- **Does the phone overheat?** That is the open risk. A warm phone on charge reached SEVERE in 3 minutes of a guidance-like load. The real 30-minute walk (T1) runs at the next college visit. The fallback is the thermal-adaptive policy of docs/06 §6.4.
- **Is the app accessible?** Google's Accessibility Test Framework (the engine of Accessibility Scanner) passes on 9 screens in 3 themes at normal and 200% text. A control test shows the checks do fail on a bad button. TalkBack users get spoken instructions and live announcements; a TalkBack walk-through is still to do.
- **Do camera images leave the phone?** Not in this step. Capture mode keeps images in its session folder for mapping (operators only). Diagnostics and device tests store numbers and recognised text, never images. Voice input is recognised on the phone.

## 5. How to run and demonstrate it
```
cd apps/android && ./gradlew :app:assembleBenchmark      # release-speed build for device tests
adb install -r app/build/outputs/apk/benchmark/app-benchmark.apk
./gradlew :app:connectedDebugAndroidTest -Pandroid.injected.androidTest.leaveApksInstalledAfterRun=true   # accessibility checks on the phone
tools/pull-device-reports.sh                            # reports to ~/bn-data/device/
tools/pull-sessions.sh                                  # capture sessions to ~/bn-data/sessions/
cd server && uv run python -m beliefnav_eval.t4_clock --session ~/bn-data/sessions/session_<id>
```
For a review on the phone: open BeliefNav, tap **Try a demo walk** and watch the guidance states change. Switch themes in Settings. To open the developer menu, open Settings, then About, and tap the version 7 times; then Developer. There, **Diagnostics** shows tracking and pose live, and **Capture mode** records a short Test session and shows its summary.

## 6. Words to know
| Word | Meaning |
|---|---|
| CPU image | The camera picture ARCore hands to our code, here 1920x1080 |
| Camera texture | The picture on the GPU that is drawn on screen; read back for high-resolution queries |
| Ring buffer | The last 3 seconds of frame poses and intrinsics, looked up by timestamp |
| PBO readback | Copying a GPU image to memory without waiting, collected one frame later |
| Boot clock | `elapsedRealtimeNanos`: counts time including deep sleep; the clock of sensor timestamps |
| Capture session | A folder with everything one mapping walk recorded |
| Recording API | ARCore writing an MP4 of the camera plus sensor and custom data tracks |
| Thermal status | Android's heat level: 0 none, 1 light, 2 moderate, 3 severe and above |
| G1 | The device-capability gate: what the phone can do, decided before mapping |
| Benchmark build | A release-speed build signed for USB install, used for timing tests |
