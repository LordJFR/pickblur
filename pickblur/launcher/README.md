# pickblur Windows launcher (.exe)

This folder contains a small graphical front-end (`pickblur_launcher.py`)
and a build script (`build_exe.bat`) that packages it into a standalone
`pickblur.exe` you can double-click on Windows -- no terminal required.

**You must build this on Windows.** PyInstaller (the tool that creates the
`.exe`) has to run on the same OS you're targeting -- it can't reliably
cross-compile a Windows executable from Linux/macOS. If you're reading
this from a build produced elsewhere, it won't run on Windows.

## What the launcher does

A tiny window with:
- a **Photo folder** field (type a path, or click Browse)
- an optional **Output folder** field (leave blank to auto-save to a
  `blurred_images` subfolder, same as the `pickblur` CLI's default)
- a **Blur strength** number field
- a **Start** button

Clicking Start closes the launcher and opens the exact same review
window you'd get from running `pickblur <folder>` in a terminal --
detected faces in green, click to mark for blurring, "Add Missed Face"
to draw boxes manually, right-click to delete a box, Finish & Save when
done.

## Building the .exe

1. Make sure you have pickblur itself installed and working first (see
   the main [README.md](../README.md) -- e.g. your existing
   `pickblur-env` conda environment).

2. Open a terminal **inside that same environment**:
   ```
   conda activate pickblur-env
   ```

3. Navigate to this folder and run the build script:
   ```
   cd path\to\pickblur\launcher
   build_exe.bat
   ```

4. Wait for it to finish (this can take a minute or two -- it's bundling
   OpenCV, Pillow, and Tkinter into one file). When done, your executable
   is at:
   ```
   launcher\dist\pickblur.exe
   ```

5. Copy `pickblur.exe` anywhere you like (Desktop, a USB stick, another
   Windows machine that doesn't have Python installed at all -- it's
   fully self-contained). Double-click to run it.

## Things worth knowing

- **File size**: expect roughly 100-150 MB. This is normal for a
  PyInstaller `--onefile` build that bundles OpenCV -- almost all of that
  size is OpenCV's own binaries, not pickblur's code.
- **First launch can be slow** (a few seconds) because a `--onefile` exe
  unpacks itself into a temporary folder every time it runs. This is
  expected PyInstaller behavior, not a bug.
- **Antivirus / Windows SmartScreen may flag it**, especially the first
  time you run it or if you share it with someone else. This is a very
  common false positive for PyInstaller-built executables in general
  (unsigned, self-extracting, unfamiliar to reputation-based scanners),
  not a sign anything is actually wrong. If it's blocked, you'll likely
  see a Windows Defender SmartScreen prompt -- choose "More info" ->
  "Run anyway". If you plan to distribute this .exe to other people
  (rather than just using it yourself), consider code-signing it with a
  code-signing certificate to avoid this entirely; that's a paid
  Microsoft-adjacent service, not something pickblur itself can do.
- **Rebuilding after code changes**: if you edit `pickblur`'s source or
  `pickblur_launcher.py`, just re-run `build_exe.bat` -- it cleans up
  after itself (`--clean`) each time.

## Troubleshooting the build

- **`'pyinstaller' is not recognized`**: make sure you activated
  `pickblur-env` (or whichever environment has pickblur installed)
  *before* running `build_exe.bat` -- it installs PyInstaller into
  whichever Python environment is currently active.
- **The .exe opens and immediately closes / crashes**: run it from a
  Command Prompt instead of double-clicking, so you can see the error:
  ```
  cd launcher\dist
  pickblur.exe
  ```
  Common cause: an antivirus quarantined part of the unpacked bundle. Try
  temporarily disabling real-time protection and rebuilding.
- **"No module named cv2" or similar at runtime**: this usually means
  the build was run from a different Python environment than the one
  pickblur is actually installed in. Re-activate the right environment
  and re-run `build_exe.bat`.
