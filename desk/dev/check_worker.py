"""Tries the real worker.js for ways in. Start serve.py and open /_bridge first (load it again before a second try): python desk/dev/check_worker.py"""
import base64
import json
import secrets

import requests

URL, bad = "http://127.0.0.1:8787/api/", []
OWNER, ROBOT = {}, {"x-robot-key": "test-robot"}


def ask(want, what, method, path, who=OWNER, **k):
    got = requests.request(method, URL + path, headers=who | k.pop("headers", {}), timeout=30, **k)
    if got.status_code != want:
        bad.append(what)
    print("ok  " if got.status_code == want else "BAD ", got.status_code, what)
    return got


new = lambda: secrets.token_hex(16)
order = lambda state="reserve", kind="", key=None: {"json": {"key": key or base64.b64encode(secrets.token_bytes(32)).decode(), "state": state, "kind": kind}}
for name, who in {"no sign-in": {"x-test-as": "nobody"}, "an address not on the list": {"x-test-as": "stranger@example.test"}, "a sign-in without an address": {"x-test-as": ""},
                  "a wrong robot key": {"x-robot-key": "guess"}, "an empty robot key": {"x-robot-key": ""}, "a robot key without the sign-in": ROBOT | {"x-test-as": "nobody"}}.items():
    ask(401, f"{name} is refused", "GET", "items", who)
r, j, j2 = new(), new(), new()
wakes = lambda: requests.get(URL.replace("/api/", "/_wake"), timeout=30).json()["n"]
refuse = lambda yes: requests.put(URL.replace("/api/", "/_wake"), data=b"refuse" if yes else b"", timeout=30)
refuse(False)
ask(403, "another website cannot act", "POST", f"items/{r}", headers={"sec-fetch-site": "cross-site"}, **order())
ask(400, "a file without an end date is refused", "PUT", f"items/{r}/in/0/0", data=b"x")
ask(400, "a made-up end date is refused", "PUT", f"items/{r}/in/0/0?keep=forever", data=b"x")
ask(413, "a part that is too large is refused", "PUT", f"items/{r}/in/0/0?keep=job", data=b"x" * (18 << 20))
ask(403, "the page cannot write finished pieces", "PUT", f"items/{r}/out/0/0?keep=job", data=b"x")
ask(200, "a file goes in", "PUT", f"items/{r}/in/0/0?keep=reserve", data=b"reserve")
key = base64.b64encode(secrets.token_bytes(32)).decode()
ask(400, "a short key is refused", "POST", f"items/{r}", **order(key="AAAA"))
ask(200, "a reserve is saved", "POST", f"items/{r}", **order(key=key))
if ask(200, "its key comes back", "GET", f"items/{r}").json().get("key") != key:
    bad.append("the key changed")
ask(409, "it cannot be overwritten", "POST", f"items/{r}", **order())
ask(403, "its files cannot be changed", "PUT", f"items/{r}/in/0/0?keep=reserve", data=b"again")
ask(400, "an end date by a trick name is refused", "PUT", f"items/{new()}/in/0/0?keep=constructor", data=b"x")
ask(200, "what it shows may be added later", "PUT", f"items/{r}/see/0/0?keep=reserve", data=b"seen")
if "ends" in next(m for m in ask(200, "the page lists it", "GET", "items").json() if m["id"] == r):
    bad.append("the reserve has an end date")
ask(200, "taking off an old end date does no harm", "POST", f"items/{r}/keep")
if ask(200, "its file is still whole", "GET", f"items/{r}/in/0/0").content != b"reserve":
    bad.append("the reserve's file changed")
ask(404, "the robot cannot use the finder", "POST", "find", ROBOT, json={"idea": "x", "reserve": []})
ask(404, "the robot cannot have pictures looked at", "POST", "look", ROBOT, json={"image": "AAAA"})
ask(401, "a stranger cannot use the finder", "POST", "find", {"x-test-as": "stranger@example.test"}, json={"idea": "x", "reserve": []})
ask(403, "another website cannot use the finder", "POST", "find", headers={"sec-fetch-site": "cross-site"}, json={"idea": "x", "reserve": []})
ask(400, "an address in place of a picture is refused", "POST", "look", json={"image": "https://example.test/x.jpg"})
ask(413, "a reserve that is too long to read is refused", "POST", "find", json={"idea": "x", "reserve": ["x" * 400000]})
if ask(200, "the finder answers with real numbers only", "POST", "find", json={"idea": "tired lawyer", "reserve": [{"n": 1, "notes": "a boat"}, {"n": 2, "notes": "lawyer asleep"}]}).json() != {"picks": [2]}:
    bad.append("the finder's answer is wrong")
for method, path in (("GET", f"items/{r}"), ("GET", f"items/{r}/see/0/0"), ("PUT", f"items/{r}/see/0/0"), ("POST", f"items/{r}/keep"), ("GET", f"items/{r}/in/0/0"), ("DELETE", f"items/{r}"), ("POST", f"items/{r}/done")):
    ask(404, f"the robot cannot touch a reserve: {method} {path.replace(r, 'ID')}", method, path, ROBOT, json={"state": "ready"} if method == "POST" else None)
if any(m["id"] == r for m in ask(200, "the robot sees only jobs", "GET", "items", ROBOT).json()):
    bad.append("the robot sees a reserve")
ask(200, "a job's file goes in", "PUT", f"items/{j}/in/0/0?keep=job", data=b"job")
if wakes():
    bad.append("something other than a job woke the robot")
if ask(200, "a job is saved", "POST", f"items/{j}", **order("job", "post")).json().get("woken") is not True or wakes() != 1:
    bad.append("the job did not wake the robot once")
refuse(True)
if ask(200, "a job is saved even when the robot cannot be woken", "POST", f"items/{j2}", **order("job", "post")).json().get("woken") is not False:
    bad.append("the page was not told that the robot sleeps")
refuse(False)
ask(200, "wiping works", "DELETE", f"items/{j2}")
ask(403, "a job gets no notes for the finder", "PUT", f"items/{j}/see/0/0?keep=reserve", data=b"x")
ask(404, "a job's end date cannot be taken off", "POST", f"items/{j}/keep")
ask(403, "the robot cannot delete", "DELETE", f"items/{j}", ROBOT)
ask(403, "the robot cannot change the original files", "PUT", f"items/{j}/in/0/0?keep=job", ROBOT, data=b"x")
ask(200, "the robot reads its job", "GET", f"items/{j}/in/0/0", ROBOT)
ask(200, "the robot gets words for its job", "POST", f"items/{j}/think", ROBOT, json={"messages": []})
ask(404, "it gets none for a reserve", "POST", f"items/{r}/think", ROBOT, json={"messages": []})
ask(405, "the page cannot use the writer", "POST", f"items/{j}/think", json={"messages": []})
ask(413, "a text that is too long is refused", "POST", f"items/{j}/think", ROBOT, json={"messages": ["x" * 60000]})
ask(200, "the robot returns a piece", "PUT", f"items/{j}/out/0/0", ROBOT, data=b"piece")
ask(200, "the job is done", "POST", f"items/{j}/done", ROBOT, json={"state": "ready", "note": ""})
ask(200, "the originals stay for changes", "GET", f"items/{j}/in/0/0")
ask(403, "they cannot be replaced", "PUT", f"items/{j}/in/0/0?keep=job", data=b"x")
ask(404, "the robot cannot reach it again", "GET", f"items/{j}", ROBOT)
ask(404, "the writer has ended with the job", "POST", f"items/{j}/think", ROBOT, json={"messages": []})
again = lambda n, who=OWNER: ("POST", f"items/{j}/again", who)
listed = lambda: next(m for m in requests.get(URL + "items", timeout=30).json() if m["id"] == j)
ask(403, "a wish out of turn is refused", "PUT", f"items/{j}/edit/2/0?keep=job", data=b"x")
ask(403, "a reserve takes no wish", "PUT", f"items/{r}/edit/1/0?keep=job", data=b"x")
ask(200, "a wish goes in", "PUT", f"items/{j}/edit/1/0?keep=job", data=b"wish")
ask(404, "the robot cannot ask for a change", *again(1, ROBOT), json={"change": 1})
ask(403, "another website cannot ask for a change", *again(1), json={"change": 1}, headers={"sec-fetch-site": "cross-site"})
ask(409, "a change out of turn is refused", *again(2), json={"change": 2})
ask(409, "a reserve cannot be changed this way", "POST", f"items/{r}/again", json={"change": 1})
if ask(200, "a change is asked for", *again(1), json={"change": 1}).json().get("woken") is not True or listed()["state"] != "job":
    bad.append("the change did not start")
ask(409, "not twice", *again(1), json={"change": 1})
ask(200, "the robot reads the wish", "GET", f"items/{j}/edit/1/0", ROBOT)
ask(413, "pictures come only with an edit", "POST", f"items/{j}/think", ROBOT, json={"messages": ["x" * 60000]})
ask(200, "the changed piece goes beside the old one", "PUT", f"items/{j}/out/20/0", ROBOT, data=b"piece 2")
ask(200, "the change is done", "POST", f"items/{j}/done", ROBOT, json={"state": "ready", "note": "", "kept": False})
if listed()["shown"] != 1:
    bad.append("the changed piece is not the one shown")
ask(200, "the changed piece is there", "GET", f"items/{j}/out/20/0")
ask(404, "the old one is gone", "GET", f"items/{j}/out/0/0")
ask(404, "so is the wish", "GET", f"items/{j}/edit/1/0")
ask(200, "a second wish goes in", "PUT", f"items/{j}/edit/2/0?keep=job", data=b"wish")
ask(200, "a second change is asked for", *again(2), json={"change": 2})
ask(200, "it does not work", "POST", f"items/{j}/done", ROBOT, json={"state": "ready", "note": "no", "kept": True})
if (listed()["shown"], listed()["change"]) != (1, 2):
    bad.append("a failed change did not keep the piece")
ask(200, "the piece from before is still there", "GET", f"items/{j}/out/20/0")
for i, f in ((r, "in"), (j, "out")):
    ask(200, "wiping works", "DELETE", f"items/{i}")
    ask(404, "the key is gone", "GET", f"items/{i}")
    ask(404, "the files are gone", "GET", f"items/{i}/{f}/0/0")
weigh = lambda want, what, last="x", who=ROBOT, **k: ask(want, what, "POST", "assess", who, json={"messages": [{"role": "user", "content": last}]} | k)
weigh(404, "the page cannot ask for an assessment", who=OWNER)
weigh(401, "a stranger cannot ask for one", who={"x-test-as": "stranger@example.test"})
weigh(413, "evidence that is too long is refused", "x" * 60000)
for last, model in (("x", "gpt-oss"), ("object", "gpt-oss"), ("silent", "gemma")):
    if model not in json.loads(weigh(200, f"the robot gets an assessment: {last}", last).json()["text"])["judgement"]:
        bad.append(f"the wrong model answered: {last}")
weigh(400, "a made-up step is refused", step="constructor")
if json.loads(weigh(200, "the robot gets one checked", check=True).json()["text"]) != {"bad": []}:
    bad.append("the check has the wrong shape")
if (n := sum(requests.post(URL + "assess", headers=ROBOT, json={"messages": []}, timeout=30).ok for _ in range(14))) != 12:
    bad.append(f"the daily limit is wrong: {n + 4}")
got = ask(200, "the page gets the dashboard", "GET", "robot").json()
if not all(got[k] for k in ("signals", "state", "watch", "forecasts", "runs")) or got["calls"] != 16 or "never passed on" in json.dumps(got):
    bad.append("the dashboard is incomplete")
ask(404, "the robot has no dashboard", "GET", "robot", ROBOT)
ask(404, "the robot has no situation room", "GET", "situation/summary", ROBOT)
ask(401, "a stranger has none either", "GET", "situation/summary", {"x-test-as": "stranger@example.test"})
ask(401, "a stranger cannot see the dashboard", "GET", "robot", {"x-test-as": "stranger@example.test"})
weigh(429, "no more than sixteen a day")
ask(404, "odd addresses lead nowhere", "GET", "items/../../m:x")
print("all good" if not bad else f"FAILED: {bad}")
raise SystemExit(bool(bad))
