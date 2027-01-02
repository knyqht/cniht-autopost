#!/usr/bin/env bash
# Builds the app with Android's own tools, without Gradle and without any library: app/build.sh OUT_FOLDER
# Needs ANDROID_HOME with platform 35 and build-tools 35, and Java 17 or later.
#
# An Android app must be signed. This repository is public and holds no key, so the key made here lives for one build only.
# The phone therefore takes such a build for a different app: it must be removed before another build can be installed, and its watchlist goes with it.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p "$1"; out=$(cd "$1" && pwd)
platform=$ANDROID_HOME/platforms/android-35/android.jar tools=$(ls -d "$ANDROID_HOME"/build-tools/35.* | sort -V | tail -1)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
mkdir -p "$work"/{assets/fonts,classes,java}

cp app/web/* "$work/assets/"
cp intel/fonts/* "$work/assets/fonts/"
"$tools/aapt2" compile --dir app/res -o "$work/res.zip"
"$tools/aapt2" link -I "$platform" --manifest app/AndroidManifest.xml --min-sdk-version 30 --target-sdk-version 35 --version-name "$(cat app/VERSION)" --version-code "${GITHUB_RUN_NUMBER:-1}" --java "$work/java" -A "$work/assets" -o "$work/cniht.zip" "$work/res.zip"
javac --release 17 -Xlint:all,-path,-options,-classfile,-serial -Werror -cp "$platform" -d "$work/classes" app/src/app/cniht/*.java "$work"/java/app/cniht/*.java
"$tools/d8" --release --min-api 30 --lib "$platform" --output "$work" "$work"/classes/app/cniht/*.class
(cd "$work" && zip -q cniht.zip classes.dex)
"$tools/zipalign" -f 4 "$work/cniht.zip" "$work/cniht.apk"
pass=$(head -c 24 /dev/urandom | base64)
keytool -genkeypair -keystore "$work/key" -storepass "$pass" -alias cniht -keyalg RSA -keysize 3072 -validity 10000 -dname "CN=Cniht" 2>/dev/null
"$tools/apksigner" sign --ks "$work/key" --ks-pass "pass:$pass" --out "$out/cniht.apk" "$work/cniht.apk"
"$tools/apksigner" verify --min-sdk-version 30 "$out/cniht.apk"
rm -f "$out/cniht.apk.idsig"
"$tools/aapt2" dump badging "$out/cniht.apk" | grep -E "^(package|uses-permission|sdkVersion|targetSdk|application:)"
ls -l "$out/cniht.apk"
