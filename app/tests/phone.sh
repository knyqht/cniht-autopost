#!/usr/bin/env bash
# Starts an emulator with the given version of Android and runs phone.py on it: app/tests/phone.sh API cniht.apk OUT_FOLDER
set -euo pipefail
cd "$(dirname "$0")/../.."
image="system-images;android-$1;google_apis;x86_64" bin=$ANDROID_HOME/cmdline-tools/latest/bin
yes | "$bin/sdkmanager" --install "$image" emulator platform-tools >/dev/null || true # `yes` ends with an error when it is no longer asked
echo no | "$bin/avdmanager" create avd --force --name cniht --package "$image" --device pixel_6 >/dev/null
"$ANDROID_HOME/emulator/emulator" -avd cniht -no-window -no-audio -no-boot-anim -no-snapshot -gpu swiftshader_indirect -memory 4096 >/tmp/emulator.log 2>&1 &
pid=$!; trap 'kill $pid' EXIT
export PATH=$ANDROID_HOME/platform-tools:$PATH
timeout 240 bash -c 'adb wait-for-device; until [ "$(adb shell getprop sys.boot_completed | tr -d "\r")" = 1 ]; do sleep 2; done' || { tail -30 /tmp/emulator.log; exit 1; }
adb shell settings put global window_animation_scale 0
adb shell settings put global transition_animation_scale 0
adb shell input keyevent 82
python3 app/tests/phone.py "$2" "$3"
