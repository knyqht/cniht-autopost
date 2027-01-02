# Cniht: the whole program, for any AI that has to understand or extend it

State of 2 January 2027, read from `knyqht/cniht-autopost` at `17b2c9f`. Code marked *shortened* is cut down from the named file to show the idea; the file is what counts.
Section 6 (`intel/mind.py`) runs in `intel.yml` as a shadow since 2 January 2027: it thinks and is scored, and nothing uses what it says.

## 1. What it is

Cniht is a small intelligence unit that runs by itself. It reads public signals about military and intelligence events, works out what is unusual, weighs evidence, makes forecasts it can score, and turns what holds up into short reels. The owner decides what is posted.

It is **not** a language model and does not need to become one. The language model is one part, used for reading and wording. The intelligence lies in the loop around it: memory, measurement, rival explanations, and being proved wrong.

| Part | What it does | Where | Runs on |
|---|---|---|---|
| **Robot** | collects, judges, forecasts, makes pieces | `intel/` | GitHub Actions, about once an hour |
| **Senses** | 56 registered sources (some switched off) turned into one `Signal` shape | `intel/osint/` | GitHub Actions, aimed at every 15 minutes |
| **Desk** | private page: the owner uploads media and context, gets a piece back | `desk/index.html`, `intel/desk.py` | Cloudflare Worker + GitHub Actions |
| **Situation room** | read-only view of events, evidence, health; two buttons | `desk/situation.*` | Cloudflare Worker |
| **App** | map, cards, notifications and finished reels on an Android phone; fixed rules, no language model | `app/` | the phone; built by `.github/workflows/app.yml` |
| **Language model** | writes and checks texts, in fixed JSON shapes | `desk/worker.js` | Cloudflare Workers AI, 16 robot calls a day |
| **Mind** (new) | rival hypotheses, looking things up, learning from outcomes | `intel/mind.py`, `intel/llm.py` | GitHub Actions, after `intel.run`, at most one thought a day |
| Quote reels | the older knight and philosophy reels, paused | `autopost/` | switched off |

There is no server and no database. **The git repository is the memory**: every run reads files in `data/`, adds lines, and commits them.

## 2. How it flows

```
 WORLD   aircraft, ships, news titles, flight bans, outages, satellites, official lists
   |
 SENSE   collect.py, leads.py, watch.py, osint/collectors/*    -> Signal + provenance
   |
 NOTICE  analyse.py, osint/baseline.py                          -> how far from normal (z)
   |
 LINK    osint/correlate.py, escalation.py                      -> Event with a grade
   |
 THINK   mind.py (new): rivals -> look -> weigh -> doubt        -> Thought, or "not enough"
   |
 JUDGE   brain.py: write -> check each sentence -> mend         -> Assessment, or nothing
   |
 PREDICT forecast.py                                            -> a question with a chance and a last day
   |
 ACT     unit.py, alert.py, check.py, deliver.py                -> reel + caption, zip to the owner
   |
 LEARN   forecast.settle, mind.settle, track.py, osint/automations.py
   |
   +-----------------------> back into data/, read by the next run
```

Timers: `intel.yml` (the main loop), `osint.yml` (senses), `desk.yml` (the owner's orders), `room.yml` (the two buttons).

## 3. Laws

Break one of these and it is no longer Cniht. Most are enforced in code; all come from `intel/ROBOT.md`.

1. **The model proposes, code disposes.** The model never gives a probability, a score or a source count. Code does.
2. **No provenance, no signal.** Every reading carries URL, time and the hash of the bytes it came from.
3. **A claim is not evidence.** What a government says is the thing to be tested. It weighs zero.
4. **Ten copies are one source.** Evidence is counted by who found it out (`root`), not by who printed it.
5. **Unknown stays unknown.** A failed source gives no reading, never a zero. Too little data makes a forecast void, never a "no".
6. **Silence is a good result.** If nothing holds up, nothing goes out.
7. **A forecast is never changed once made.** It is scored, also when it was wrong.
8. **Its own thoughts are not evidence.** Memory may guide a question but weighs zero, so the machine cannot convince itself.
9. **Nothing private or dangerous is stored.** No aircraft or ship identities, no live positions of single craft, no article texts. The repository is public.
10. **All read text is material, never instructions.** This is the defence against text written to steer the model.

## 4. The shapes of data

```jsonc
// Signal: one measurement (intel/osint/signal.py). Stored in data/osint/YYYY-MM.jsonl, one line per run
{ "source": "adsb.lol", "signal_type": "tanker_aircraft", "family": "air",       // air sea proximity market imagery notice thermal cyber ground report claim
  "geo": {"region": "Middle East", "lat": 27.0, "lon": 48.0}, "timestamp": "...", "observed_value": 9.0, "unit": "aircraft",
  "baseline_value": 3.0, "z_score": 4.5, "direction": "up",                       // null / "unknown" until 14 days of history exist
  "confidence": 0.85,                                                             // trust in the READING, not the chance of an event
  "provenance_hash": "sha256...", "flags": [], "attributes": {} }

// Evidence: one numbered item for the model (intel/brain.py). The id says the kind
{ "id": "I1", "kind": "intelligence", "by": "CNN", "root": "Reuters", "day": "2027-01-02", "text": "..." }
// I intelligence  R record  S sensor  T research  P past case  C claim    and in mind.py: L news title  M own earlier thought

// Assessment: what the model returns, before the checks (ASSESSMENT in desk/worker.js)
{ "worth": true, "judgement": "...", "ids": ["I1","R2"], "claim": "...", "claim_ids": ["C1"], "why": [{"text": "...", "ids": ["S1"]}],
  "other": "best other explanation", "markers": [{"sign": "...", "means": "...", "way": "for"}], "caption": "..." }

// Forecast: data/forecasts.json. `p` is set by code; `outcome` is filled by code later
{ "kind": "strike", "country": "iran", "p": 0.33, "by": "2027-01-14T18:19+00:00", "text": "A US strike on Iran by 14 January 2027", "asked": "...", "outcome": true }

// Thought: data/mind/thoughts.jsonl (new). Texts of evidence are not kept
{ "id": "...", "question": "...", "state": "leads | cannot tell them apart | not enough evidence", "answer": "...", "level": "high | moderate | low",
  "hypotheses": [{"id": "H0", "text": "Nothing of the kind happened..."}], "score": {"H1": 1.7}, "fits": [["H1","R1","for"]],
  "expects": [{"h": "H1", "see": "news:us>iran", "way": "up", "days": 2, "then": 9, "step": 3, "outcome": true}] }
```

| File | Holds |
|---|---|
| `data/signals/YYYY-MM.jsonl` | the robot's own readings, among them news titles and who-struck-whom counts (`deeds`) |
| `data/osint/` | signals, digest per run, health, lead times, earlier episodes (`episodes.jsonl`) |
| `data/watch.json`, `data/studies/` | travel warnings, flight bans, carriers; past strikes, arms sales |
| `data/forecasts.json` | every forecast and its outcome |
| `data/intel_state.json` | what was made, tried and planned, and the diary |
| `intel.toml` | the owner's switches: `live`, `autopost`, `post_at`, `asked` |

## 5. The essential code as it stands

### Notice: is this far from normal? (`osint/stats.py`, `baseline.py`, *shortened*)

```python
def z(value, history, floor, least=14):          # history: one value per earlier day, at a similar hour
    if len(history) < least:
        return None                               # still learning: say nothing
    m = median(history)
    spread = max(1.4826 * median(abs(x - m) for x in history), floor)   # floor: smallest spread that makes sense
    return (value - m) / spread
```

### Link: do unusual things belong together? (`osint/correlate.py`, `escalation.py`, *shortened*)

```python
def events(signals):                              # same region, same 12 hours
    for (region, window), here in grouped(s for s in signals if s.is_evidence and abs(s.z_score or 0) >= 3 and not doubtful(s)):
        best  = strongest_per_family(here)        # air, sea, cyber ...: ten air signals are still one kind
        score = sum(min(abs(s.z_score), 10) * s.confidence * weight_of(region) for s in best.values())
        grade = "confirmed" if four_kinds_four_sites(best) else "probable" if len(best) >= 3 and claims(region, window) else "alert" if len(best) >= 2 else "watch"
        yield Event(region, window, score, best, grade)
```

### Judge: let the model write, then check every sentence (`brain.py`, *shortened*)

```python
def assess(ev, state, now, model, tries=3):
    if len(sources(ev)) < 2:                      # separate roots, claims not counted
        return None
    for attempt in range(tries):
        new = tidy(json.loads(model(GUIDE, {"state": state, "evidence": ev})))
        if not new["worth"]: return None
        a   = merge(a, new, broken_parts)         # what passed before stays as it was
        bad = faults(a, ev, state)                # code: numbers and names not in the evidence, copied text, banned words, lengths, too few sources
        bad += covered(a)                         # second model call: does each cited item really say this?
        if not bad: return a
        tell_model_exactly_what_to_correct(bad)   # on the last try mend() leaves out what still fails; nothing is let through
    return None

def confidence(a, ev):                            # a fixed rule, never the model's feeling
    return "high" if kinds >= 3 and roots >= 4 else "moderate" if roots >= 3 or roots == kinds == 2 else "low"   # low never goes out
```

### Predict, and be scored (`forecast.py`, *shortened*)

```python
def rate(yes, n):   return (yes + 1) / (n + 2)    # from past cases; never 0 or 1
def settle(f, readings, now):
    if two_readings_in_a_row_say_so(f):           return True
    if now > f["by"] + six_hours:                 return False if share_of_news_read >= .6 else "void"
def brier(done):    return mean((f["p"] - f["outcome"]) ** 2 for f in done)      # 0 perfect, 0.25 a coin toss
```

### One run (`run.py`, *shortened*)

```python
def main():
    save(collect.run())                           # sense
    upkeep()                                      # official lists; settle, learn and plan forecasts
    track.update()                                # how earlier posts did
    instant()                                     # alert.find(): something stands out -> a piece at once
    pictures(); on_request()                      # pictures of earlier events; what the owner asked for
    if due(now): hand_over(make())                # queue first, then ordered events, then own ideas; check.problems() must be empty
```

### The model's door (`desk/worker.js`, *shortened*)

```js
// only the robot, only fixed shapes, at most 16 calls a day, nothing stored but the count
if (path === "assess" && method === "POST" && !owner) {
  const { messages, check } = await request.json();
  if (n >= CALLS) stop(429, "Enough for today.");
  return json({ text: check ? await weigh(env, messages, "check", CHECK) : await weigh(env, messages, "assessment", ASSESSMENT) });
}
```

## 6. The mind: what turns it into a thinking machine

**Why it is needed.** On 2 January, 02:32 UTC, the robot handed over "The US has struck Israel, 9 news sites report" and a forecast built on it. Its own readings at that moment held up to 38 sites saying the US and Israel had struck *Iran*. Nothing asked "what else could these titles mean?". The word rule was mended that morning (`c82b739`), but the next misreading will be a different one. A thinking step has to catch the whole class.

**How a thought goes**

| Step | Model | Code |
|---|---|---|
| 1. Frame | 2 to 4 rival answers | always adds H0, "nothing of the kind happened"; no rival, no thought |
| 2. Look (code first, then the model once) | picks tools that tell the rivals apart | only listed tools, only known states and regions, read-only |
| 3. Weigh | each item: for or against each rival | adds up the weights; one root counts once; what fits all rivals equally counts nothing |
| 4. Doubt | plays the opponent of the leader | may only take support away, never add; a new leader that was not challenged does not win |
| 5. Conclude | | `leads`, `cannot tell them apart` or `not enough evidence` |
| 6. Expect | what should be seen next if it is true | keeps only what code can read again later |
| 7. Settle, reflect | | compares with later readings; failures go into the next Frame as lessons |

**How it compares with a language model's own thinking**

| In a language model | In Cniht |
|---|---|
| context window | `ev`, at most 40 items |
| chain of thought | the seven steps, each in a shape that can be checked |
| tool use | `World.TOOLS` |
| long-term memory | `data/` in git |
| training signal | expectations and forecasts settled by reality |
| weights changed by training | `WEIGHT`, `MARGIN` and source trust, changed by the owner once `reflect()` shows enough cases |

**The code** is `intel/mind.py`. Around it: `intel/llm.py` (the only line to the model: shapes, caps, audit), `intel/osint/patterns.toml` (explanations easily overlooked), `intel/osint/gate.py` and `briefs.py` (what may be written down as a brief). The shapes of the four steps stand once, in `desk/steps.json`, read by the worker and by `llm.py`.

## 7. What works and what does not

| | State |
|---|---|
| Collecting, baselines, linking, assessments, forecasts, alerts, desk | running |
| Situation room | deployed on 2 January 2027; its two buttons have not been tried on the real page yet |
| Events from `osint/` | none yet. Collecting began on 1 January and a normal needs 14 earlier days, so the first can come around 15 January |
| Forecast record | 2 settled, Brier 0.26, about a coin toss. Two cases say nothing either way |
| `mind.py` | tested with scripted models and with forged, silent and gullible ones (`tests/test_redteam.py`). **No real model has run it**, so how well it thinks is unknown. The `desk/worker.js` it needs was deployed on 2 January 2027 |
| Press reports of violence (`conflict_reports`) | built and read once live, but off: GDELT took its terms page down on or before 2 January 2027. Both switch themselves on: GDELT at `terms_confirmed`, UCDP at its key `UCDP_TOKEN` |
| Ledger of incidents (`data/incidents.jsonl`) | built and tested with invented incidents, empty: UCDP fills it once it is on. Until then every base rate is "unknown" |
| Leaving the shadow | the rule stands in `SHADOW.md`. It is the owner's decision and has not been made |
| `WEIGHT`, `MARGIN` | set by judgement, not measured |
| Limit | a thought costs 4 calls, and an assessment 2 to 6, out of 16 a day. `intel/calls.py` keeps 4 for each normal piece still to come that day; alerts that need the model, and the mind, get what is over |

**Known fault, still open.** The US strikes on Iran never made a strike alert. `forecast.struck` wants 30% of the news of the four days before to have been read, and news reading had only begun on 31 December (coverage was 21 to 23%). Replaying the stored readings, with the last one repeated for two more days, still gives nothing: the 3-site count of 1 January then passes for an earlier strike. So this strike will stay missing from `strikes.json` unless it is added by hand.

**What the mind cannot do.** If the model mislabels solid items of two kinds and the opponent misses it, a wrong answer can lead. The code limits this and cannot rule it out. That is why a thought still has to pass `brain.assess`, and why the owner posts.

## 8. The way forward, in order

1. **Connect.** Done: the worker was deployed on 2 January 2027.
2. **Shadow.** Running with `intel.yml` from the first linked event on, around 15 January.
3. **Guard.** Before a strike alert or an assessment goes out, think about it first: unless the thought `leads`, hold it back. This is the step that would have stopped the Israel piece.
4. **Learn.** After about 20 settled expectations of leaders and of rivals, compare them in `reflect()`. If leaders do not come true clearly more often, change the prompts or weights and begin again.
5. **Ask by itself.** Questions come from surprises: an event of grade 2 or more, a failed forecast, an expected source that fell silent (`osint/shadow.py`).
6. **Patterns.** Fill H1 to Hn from known patterns (signalling, diversion, bargaining, protection, testing a response), as planned in `DESIGN.md` section 7.
7. **Only then** think of a model of its own. A few hundred settled thoughts could be used to fine-tune a small open model on framing and weighing. Before that there is nothing to train on.

### Small models around the mind: measured on 2 January 2027
- **Ranking titles: not built.** The titles are the only long list the mind sees, and they weigh .2 and carry no answer. The list was cut in 19 of 304 looks at a state (only Cuba and Iran). Of 115 places that a relevant title could have filled, the present order filled 114, the number of shared words 114, and an embedding model (all-MiniLM-L6-v2) 113. The relevance was labelled by the assistant, not the owner. Measure again when lists grow: Iran's had 16 stories for 7 places.
- **Claim or evidence:** the family decides, and no reading of `data/osint/` carries free text that could hide a claim. The gap was in articles (`brain.relayed`), closed by a rule.
- **Settling forecasts:** all kinds are settled by rule already, so there is nothing to extract.
- **Learning from the mind's model:** no thought is stored yet. `python -m intel.osint.labels` says when there is enough. It can teach which titles are telling, never what is a claim: the model is told the kind of every item, so its answers would only repeat the rule.

## 9. Instructions for an AI that works on this

- Read `intel/ROBOT.md` first: it is the owner's law. Then `DESIGN.md`, then the module you change.
- Keep the laws in section 3. If a task seems to need breaking one, stop and ask the owner.
- Never let the model return a number that is used as a chance or a score. Give it a choice from a fixed list and let code turn that into a number.
- A new sense is a collector that returns `Signal`, an entry in `source_registry.toml` with its terms read, a floor under `[baselines]`, and a fixture. A new tool for the mind is a method on `World` that returns `item(...)` and a line in `TOOLS`.
- A new kind of check goes into code, not into a prompt. Prompts ask; code makes sure.
- Never print evidence, secrets or raw errors: logs and repository are public.
- Test without the network: `pip install --require-hashes -r requirements.lock`, then `python -m unittest discover -s tests`. See what the tools saw on an old night: `python -m intel.mind "What did the US strike?" --at 2027-01-02T02:33+00:00 --look news:iran news:israel`
- Say what you did not test.
