# The Cniht app for Android

A monitoring screen for the phone. It reads the public files that the robot already publishes (`https://knyqht.github.io/cniht-autopost/`) and turns them into a map, cards, country pages, forecasts, reels and notifications. It needs Android 11 or later.

- **It uses no language model**, so the robot keeps all of its calls. Fixed rules decide everything (`src/app/cniht/Rules.java`), and every card says why it has its level.
- **It only reads.** It has no account, no key and no server, and it cannot start or change anything of the robot. The watchlist stays on the phone.
- **The laws of the robot hold here too** (`intel/ROBOT.md`): news is a claim and is called one, no names of ships or aircraft, and nothing about India, Pakistan or Kashmir. `tests/test_app.py` fails when the copies of these rules drift apart.

| Level | When |
|---|---|
| High | 10 or more news sites say a strike happened, in two readings of 6 hours. A US travel warning reaches level 4, or embassy staff leave. A first US flight ban for a whole country. Three or more kinds of evidence point to one region. An explosion is listed near a nuclear test site. |
| Medium | 3 or more sites say a strike happened. Armed force is reported by 10 or more sites, or by three times the usual number, twice in a row. A travel warning rises to level 3. A first flight ban for a part, or a flight warning. Two kinds of evidence. Refuelling planes gather. |
| Low | 4 or more sites report armed force. A notice is renewed or eased. A forecast is new or was checked. |

## The parts

| File | What it does |
|---|---|
| `Rules.java` | Files in, cards and notifications out. Nothing of Android in it, so it can be tested anywhere. |
| `Sync.java`, `Net.java`, `Store.java` | Fetch what changed (two addresses only), keep three days on the phone. |
| `Check.java`, `Bell.java` | Look every 15 minutes at most, when Android allows it, and ring for what is new. |
| `Reel.java` | Saves a finished reel to the gallery. |
| `Main.java`, `web/` | The window and its pages. The pages lie inside the app and can load nothing from the internet. |

## Build and test

GitHub does both on every change (`.github/workflows/app.yml`) and uses the app on Android 12 and 15. The app is under "Artifacts" on the page of the run.

    app/tests/rules.sh       # the rules, needs Java 17
    app/build.sh out         # out/cniht.apk, needs the Android SDK
    app/tests/phone.sh 35 out/cniht.apk screens

There is no fixed signing key yet: every build has its own, so the old app must be removed before a new one goes on, and the watchlist goes with it.
