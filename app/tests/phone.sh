#!/usr/bin/env bash
# Starts an emulator with the given version of Android and runs phone.py on it: app/tests/phone.sh API cniht.apk OUT_FOLDER
set -euo pipefail
cd "$(dirname "$0")/../.."
image="system-images;android-$1;google_apis;x86_64" bin=$ANDROID_HOME/cmdline-tools/latest/bin
export ANDROID_AVD_HOME=$HOME/.android/avd # the two tools below look in different places by themselves
mkdir -p "$ANDROID_AVD_HOME"
yes | "$bin/sdkmanager" --install "$image" emulator platform-tools >/dev/null || true # `yes` ends with an error when it is no longer asked
echo no | "$bin/avdmanager" create avd --force --name cniht --package "$image" --device pixel_6 >/dev/null
"$ANDROID_HOME/emulator/emulator" -avd cniht -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -memory 4096 >/tmp/emulator.log 2>&1 &
pid=$!; trap 'kill $pid 2>/dev/null || true' EXIT
export PATH=$ANDROID_HOME/platform-tools:$PATH
for ((i = 0; i < 150; i++)); do
    [ "$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r')" = 1 ] && break
    kill -0 $pid 2>/dev/null && [ $i -lt 149 ] || { tail -30 /tmp/emulator.log; echo "the emulator did not start"; exit 1; }
    sleep 2
done
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell settings put global hide_error_dialogs 1 # the emulator's own home screen can freeze at the start; phone.py finds ours in the log
adb shell input keyevent 82
python3 app/tests/phone.py "$2" "$3"
