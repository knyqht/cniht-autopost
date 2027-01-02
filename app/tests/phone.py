"""Uses the finished app as a person would, on Android's emulator, with the robot's real files: python3 app/tests/phone.py cniht.apk OUT_FOLDER

It looks at what the phone shows (the texts a screen reader gets), at the gallery, at the notifications and at the log. Pictures of the screens go to OUT_FOLDER. Standard library only."""
import json
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

APP, OUT = "app.cniht", Path(sys.argv[2])
FILES = f"/data/data/{APP}/files"


def adb(*a, binary=False):
    r = subprocess.run(["adb", *a], capture_output=True, timeout=120)
    return r.stdout if binary else r.stdout.decode("utf8", "replace")


def sh(line):
    return adb("shell", line)


def shot(name):
    (OUT / f"{name}.png").write_bytes(adb("exec-out", "screencap", "-p", binary=True))


def texts():
    """What is on the screen: [(text, x, y)], x and y in the middle of it."""
    sh("uiautomator dump /sdcard/ui.xml")
    try:
        nodes = ET.fromstring(sh("cat /sdcard/ui.xml")).iter("node")
    except ET.ParseError:
        return []
    out = []
    for n in nodes:
        x0, y0, x1, y1 = map(int, re.findall(r"-?\d+", n.get("bounds")))
        for t in (n.get("text"), n.get("content-desc"), "a field to type in" if n.get("class", "").endswith("EditText") else ""):
            if t and x1 > x0 and y1 > y0:
                out.append((t.strip(), (x0 + x1) // 2, (y0 + y1) // 2))
    return out


def find(what, wait=40):
    """The first text that matches, as soon as it is there."""
    end = time.time() + wait
    while True:
        seen = texts()
        hit = next((t for t in seen if re.search(what, t[0])), None)
        if hit:
            return hit
        if time.time() > end:
            shot("failed")
            raise SystemExit(f"FAILED: no {what!r} on the screen. It shows: {[t[0] for t in seen][:60]}")
        time.sleep(1)


def tap(what, wait=40):
    _, x, y = find(what, wait)
    sh(f"input tap {x} {y}")
    time.sleep(1.5)


def tab(name):
    """One of the five tabs, by its place: an old WebView tells a screen reader of the bar, but not of the buttons in it."""
    _, x, y = find("^Screens$")
    sh(f"input tap {2 * x * (2 * ['Now', 'Watchlist', 'Forecasts', 'Reels', 'Settings'].index(name) + 1) // 10} {y}")
    time.sleep(1.5)


def check(ok, what):
    print("ok  " if ok else "FAILED", what, flush=True)
    if not ok:
        shot("failed")
        raise SystemExit(1)


def until(ask, what, wait=60):
    end = time.time() + wait
    while not (got := ask()) and time.time() < end:
        time.sleep(2)
    check(got, what)
    return got


def stored(name):
    return json.loads(sh(f"cat {FILES}/{name}") or "{}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    level = int(sh("getprop ro.build.version.sdk"))
    adb("root")
    adb("wait-for-device")
    time.sleep(3)
    check("Success" in adb("install", "-r", sys.argv[1]), f"installs on Android API {level}")
    sh("logcat -c")
    sh(f"am start -W -n {APP}/.Main")

    find("^Report: ", 120)
    time.sleep(2)
    shot("1-now")
    feed = stored("feed.json")
    check(time.time() * 1000 - feed["at"] < 2 * 86400e3 and len(feed["countries"]) > 20, f"read the robot's files: {len(feed['cards'])} cards, {len(feed['countries'])} countries")
    check(f"{APP}/.Check" in sh("dumpsys jobscheduler"), "the background check is planned")
    if level >= 33:
        tap("Turn on notifications")
        shot("2-question")
        tap("^Allow$")
    check("Turn on notifications" not in str(texts()), "notifications are on")

    tab("Watchlist")
    tap("a field to type in")
    sh("input text iran")
    tap("^Iran")
    tap("On my watchlist")
    find("Notify me from level")
    shot("3-country")
    until(lambda: "News sites that report armed force here" in str(texts()) or sh("input swipe 500 1500 500 700 300"), "its page scrolls down to the chart")
    shot("3-country-chart")
    check(stored("settings.json").get("watch") == {"IRN": 2}, "a country joins the watchlist")
    sh("input keyevent BACK")
    find("You watch")
    shot("4-watchlist")

    tab("Forecasts")
    find("These are estimates, not facts")
    shot("5-forecasts")
    tab("Settings")
    find("Morning briefing")
    shot("6-settings")
    tab("Reels")
    tap("^Save to gallery$")
    until(lambda: "Copy caption" in str(texts()), "a reel was fetched")
    shot("7-reels")
    saved = sh("content query --uri content://media/external/file --projection _display_name:_size:relative_path --where \"_display_name LIKE 'cniht-%'\"")
    check(re.search(r"cniht-[\w-]+\.(mp4|jpg|png), _size=\d{5,}, relative_path=\w+/Cniht/", saved), f"and is in the gallery: {saved.strip()[:160]}")

    # the app is closed, a reel is new, and the background check finds it
    sh("input keyevent HOME")
    time.sleep(2)
    told = stored("told.json")
    gone = next(k for k in told if k.startswith("reel-") and not any(r["wrong"] and k == f"reel-{r['name']}" for r in feed["reels"]))
    del told[gone]
    (OUT / "told.json").write_text(json.dumps(told))
    adb("push", str(OUT / "told.json"), "/data/local/tmp/told.json")
    (OUT / "told.json").unlink()
    sh(f"cat /data/local/tmp/told.json > {FILES}/told.json")
    sh(f"cmd jobscheduler run -f {APP} 1")
    until(lambda: "A new reel is ready" in sh("dumpsys notification --noredact"), "the background check rings for what is new")
    check(gone in stored("told.json"), "and remembers it")
    sh("cmd statusbar expand-notifications")
    time.sleep(2)
    shot("8-notification")
    tap("A new reel is ready")
    find("Watch each one in full")
    check(True, "a notification opens the right screen")

    # without the internet
    sh("svc wifi disable")
    sh("svc data disable")
    sh(f"am force-stop {APP}")
    time.sleep(3)
    sh(f"am start -W -n {APP}/.Main")
    find("^Report: ")
    tap("Look for news")
    find("No connection", 90)
    shot("9-offline")
    check(True, "without a connection it shows what it has, and says so")
    sh("svc wifi enable")
    sh("svc data enable")
    until(lambda: (t := str(texts())) and "Report: " in t and "No connection" not in t, "when the connection is back it goes on by itself", 120)

    # large letters, and the phone on its side
    sh("settings put system font_scale 1.5")
    sh("settings put system accelerometer_rotation 0")
    sh("settings put system user_rotation 1")
    time.sleep(4)
    find("^Report: ")
    shot("10-large-and-sideways")

    log = adb("logcat", "-d")
    bad = [x for x in log.splitlines() if re.search(r"FATAL EXCEPTION|ANR in app\.cniht|CONSOLE.*(Error|Refused|violat)", x) or "E AndroidRuntime" in x and APP in x]
    check(not bad, f"no error in the log {bad[:5]}")
    check(sh(f"pidof {APP}").strip(), "the app still runs")


main()
