#!/usr/bin/env bash
# Runs the tests of the app's rules on any computer with Java 17 or later: app/tests/rules.sh [json.jar]
# Android has org.json built in; outside Android the same library comes from Maven Central.
set -euo pipefail
cd "$(dirname "$0")/../.."
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
jar=${1:-$work/json.jar}
[ -f "$jar" ] || curl -sSf --retry 5 --retry-all-errors -o "$jar" https://repo1.maven.org/maven2/org/json/json/20240303/json-20240303.jar
echo "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed  $jar" | sha256sum -c --quiet
javac --release 17 -cp "$jar" -d "$work" app/src/app/cniht/Rules.java app/tests/RulesTest.java
java -cp "$work:$jar" app.cniht.RulesTest app/web/world.js
