#!/usr/bin/env bash
# build_apk.sh
#
# Builds a debug Android APK for the pickblur app using Buildozer.
#
# Unlike the Windows .exe build, this DOES run under WSL/Ubuntu (Buildozer
# is Linux-native) -- you don't need native Windows for this one. Run it
# from inside this "android" folder.
#
# First build will take a long time (30-60+ minutes is normal) because it
# downloads the Android SDK, NDK, and compiles OpenCV for Android from
# source. Subsequent builds are much faster.
#
# Usage:
#     cd path/to/pickblur/android
#     ./build_apk.sh

set -e

echo "Installing build dependencies (buildozer + Cython)..."
python3 -m pip install --upgrade pip
python3 -m pip install --upgrade buildozer Cython==0.29.36

echo ""
echo "Installing system packages Buildozer/python-for-android need..."
echo "(you may be prompted for your sudo password)"
sudo apt-get update
sudo apt-get install -y \
    git zip unzip openjdk-17-jdk python3-pip autoconf libtool pkg-config \
    zlib1g-dev libncurses5-dev libncursesw5-dev libtinfo6 cmake \
    libffi-dev libssl-dev automake build-essential

echo ""
echo "Building the debug APK (this can take a long time on first run)..."
buildozer -v android debug

echo ""
echo "Done. Check the bin/ folder for the resulting .apk file."
echo ""
echo "To install it on a connected Android device/emulator via adb:"
echo "    adb install -r bin/*.apk"
