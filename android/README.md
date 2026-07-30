# pickblur for Android

A touch-native Android version of pickblur: pick photos from your device,
review auto-detected faces, tap to mark ones for blurring, and save the
results -- same underlying detection/blur logic as the desktop app, with
a UI redesigned for touch instead of mouse/keyboard.

## How this differs from the Windows .exe (read this first)

The `.exe` build worked because Windows can run pickblur's existing
Tkinter code as-is -- PyInstaller just bundled it into one file. Android
is a fundamentally different situation:

- **Tkinter doesn't exist on Android at all.** This folder contains a
  genuine UI rewrite using [Kivy](https://kivy.org/), the standard
  framework for shipping one Python codebase as a real Android app.
- **The build toolchain (Buildozer + the Android SDK/NDK) needs real
  internet access to Google's servers**, which wasn't available in the
  sandboxed environment this was built in. So unlike the `.exe`, **the
  actual APK has not been built or run on a device/emulator** -- only
  the underlying logic has been verified (see below).

## What's actually been verified vs. what hasn't

**Verified**, using a real (software-rendered) Kivy window and a real
test photo:
- The app imports cleanly with no syntax/name errors.
- `FaceDetector` / blur logic (vendored from pickblur's own tested code)
  correctly detects and blurs a real face.
- Touch-to-image coordinate mapping is correct: simulated a tap at the
  mathematically exact screen position of a known face box, and confirmed
  it selects that box (and a tap outside it doesn't).
- Drag-to-draw (the "Add Missed Face" equivalent) correctly creates a new
  box at the right image coordinates, defaulting to selected/manual.
- Remove-mode tap-to-delete correctly removes a box.

**NOT verified** (couldn't be, in this environment):
- Whether `buildozer android debug` actually completes successfully --
  the OpenCV-for-Android recipe in particular is a known source of build
  fragility in the Kivy/Buildozer community (version mismatches, NDK
  compatibility, etc.). Budget time to debug this on your first run.
- The native Android photo picker (`plyer.filechooser`) and
  `androidstorage4kivy`'s content-URI resolution, on a real device --
  this is the single most likely thing to need a fix once you can
  actually test it, since Android's storage permission model varies
  meaningfully across versions (10, 11, 13+ all behave differently).
- Actual rendering/layout/touch feel on a real screen or emulator --
  software-rendered Xvfb confirms the *math* is right, not that it
  *looks* right.
- Runtime permission prompts (Android will ask the user to grant photo
  access at runtime; the code assumes this is granted, with no explicit
  permission-request/denial handling yet).

In short: the hard logic is solid; the Android-specific plumbing around
it (build toolchain, storage access, permissions) is a first attempt
that's likely to need at least one debugging pass, which is normal for a
first Kivy/Android build and not a sign anything is fundamentally wrong.

## Building the APK

Good news: unlike the `.exe`, **this can be built from your existing WSL
Ubuntu environment** -- Buildozer is Linux-native, no native Windows
needed.

```bash
cd path/to/pickblur/android
./build_apk.sh
```

This installs Buildozer and the system packages it needs, then runs the
actual build. First run: expect 30-60+ minutes (downloading the Android
SDK/NDK, compiling OpenCV for Android from source). The resulting `.apk`
lands in `bin/`.

To install it on a connected device or emulator:
```bash
adb install -r bin/*.apk
```
(Requires `adb` -- part of `android-sdk-platform-tools`, or installed
automatically as part of what Buildozer sets up.)

## If the build fails

- **OpenCV recipe fails to compile**: this is the most common failure
  point. Try `buildozer android clean` then rebuild; check the
  [python-for-android OpenCV recipe issues](https://github.com/kivy/python-for-android/issues)
  for known version-specific fixes if it persists.
- **NDK/SDK download failures**: usually a network/firewall issue on
  your end reaching Google's servers -- check connectivity, retry.
- **Out of disk space**: the Android SDK + NDK + build cache easily uses
  10-15+ GB. Make sure you have room.

## Project structure

```
android/
├── main.py                  -- the Kivy app (screens, touch handling, save logic)
├── pickblur_core/
│   ├── detector.py            -- vendored FaceDetector (adapted cascade lookup)
│   ├── blur_utils.py           -- vendored blur functions (unchanged from desktop)
│   └── data/
│       └── haarcascade_frontalface_default.xml
├── buildozer.spec            -- Android build configuration (permissions, deps, SDK/NDK versions)
├── build_apk.sh               -- installs Buildozer + builds the APK
└── README.md                   -- this file
```

`pickblur_core/` is a **vendored copy**, not an import of the `pickblur`
package -- because `pickblur`'s own dependency on desktop `opencv-python`
would break an Android build (Android needs OpenCV built via Buildozer's
own recipe system instead). The actual detection/blur code is otherwise
identical.

## Possible next steps once you have it building

- Add explicit runtime permission request/handling (currently assumes
  photo access is granted).
- Add a "Share" button using `androidstorage4kivy`'s sharing helpers, so
  blurred photos can go straight to Google Photos/Messages/etc. instead
  of sitting in app-private storage.
- Test on a real range of Android versions -- storage/permission
  behavior genuinely differs between API levels.
