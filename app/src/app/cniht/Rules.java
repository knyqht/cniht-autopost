package app.cniht;

import java.time.LocalDate;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Iterator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * Turns the robot's public files into what the app shows: cards with a level, the countries, the forecasts and the reels.
 * Fixed rules only. No language model is asked, here or anywhere else in the app. Every card says what kind of thing it rests on and why it has its level.
 * News titles are claims: they tell what somebody says, and they alone never make more than the words "news sites say".
 * It uses nothing of Android but org.json, so app/tests/RulesTest.java runs on any computer.
 */
final class Rules {
    static final long MINUTE = 60_000L, HOUR = 60 * MINUTE, DAY = 24 * HOUR;
    static final int LOW = 1, MEDIUM = 2, HIGH = 3;
    static final int FEW = 3, SOME = 4, MANY = 10; // news sites
    static final long KEPT = 3 * DAY, STORY = 6 * HOUR, OFFICIAL = 3 * DAY, LEARNED = time("2027-01-15");
    static final String NEWS = "news", LIST = "list", MEASURED = "measured", ESTIMATE = "estimate";
    static final Map<String, String> KINDS = Map.of(NEWS, "News claim", LIST, "Official list", MEASURED, "Measured", ESTIMATE, "Estimate");

    /** As intel/blocked.py: the robot makes nothing about these states and the region around them. tests/test_app.py compares both. */
    static final Set<String> BLOCKED = new HashSet<>(List.of("IND", "PAK"));
    static final String BLOCKED_REGION = "South Asia";
    static final Pattern NAMES = Pattern.compile("\\b(india|indians?|pakistan|pakistanis?|kashmir|kashmiris?|jammu|srinagar|ladakh|kargil|siachen|gilgit|baltistan|muzaffarabad|pahalgam|pulwama|baramulla|kupwara|anantnag|kulgam|shopian|sopore|"
        + "gulmarg|poonch|rajouri|udhampur|line of control|(new )?delhi|mumbai|islamabad|rawalpindi|lahore|karachi|peshawar|quetta|balochistan|punjab)\\b", Pattern.CASE_INSENSITIVE);

    /** Pieces that turned out to be wrong: shown as such, never to download. */
    static final Set<String> WRONG = new HashSet<>(List.of("alert-strike-israel-2027-01-02", "outlook-back-israel-2027-01-02-7"));
    /** Until then the robot read "strikes with Israel against Iran" as a strike on Israel. */
    static final long MISREAD = time("2027-01-02T04:35+00:00");

    /** How a text names the states the robot watches, as STATES in intel/leads.py. Any other country goes by its own name. */
    static final Map<String, String> PEOPLE = new HashMap<>();
    /** Names in the robot's files that differ from those on the map. */
    static final Map<String, String> ALSO = new HashMap<>();
    /** The last number (in percent) that a word for a chance still covers, as WORDS in intel/forecast.py. */
    static final Object[][] CHANCES = {{5, "almost no chance"}, {20, "very unlikely"}, {45, "unlikely"}, {55, "roughly even"}, {80, "likely"}, {95, "very likely"}, {99, "almost certain"}};

    static {
        String[][] people = {{"CUB", "cuban?s?"}, {"VEN", "venezuelan?s?"}, {"IRN", "iran(ian)?s?"}, {"YEM", "yemen|houthis?"}, {"PSE", "gaza|hamas"}, {"ISR", "israelis?|israel"}, {"SYR", "syrian?s?"}, {"IRQ", "iraqi?s?"}, {"LBN", "lebanon|hezbollah"},
            {"UKR", "ukrain(e|ian)s?"}, {"RUS", "russian?s?"}, {"TWN", "taiwan(ese)?"}, {"PRK", "north korean?s?|dprk"}, {"CHN", "china|chinese"}, {"SDN", "sudan(ese)?"}, {"ETH", "ethiopian?s?"}, {"SOM", "somali(a|as|s)?"}, {"SAU", "saudis?|saudi arabian?"},
            {"BGD", "bangladeshi?s?"}, {"AFG", "afghan(istan)?s?|taliban"}, {"FIN", "finland|finnish"}, {"POL", "poland|polish"}, {"COL", "colombian?s?"}, {"HTI", "haitian?s?"}, {"KOR", "south korean?s?"}, {"JPN", "japan(ese)?"}, {"PHL", "philippines?|filipino"}};
        for (String[] p : people) PEOPLE.put(p[0], p[1]);
        String[][] also = {{"burma", "MMR"}, {"democratic-republic-of-the-congo", "COD"}, {"republic-of-the-congo", "COG"}, {"gaza", "PSE"}, {"gaza-strip", "PSE"}, {"west-bank", "PSE"}, {"the-west-bank", "PSE"}, {"russian-federation", "RUS"}, {"czech-republic", "CZE"},
            {"cote-d-ivoire", "CIV"}, {"turkiye", "TUR"}, {"the-gambia", "GMB"}, {"the-bahamas", "BHS"}, {"macedonia", "MKD"}, {"swaziland", "SWZ"}, {"us", "USA"}, {"israel-the-west-bank-and-gaza", "ISR"}};
        for (String[] a : also) ALSO.put(a[0], a[1]);
    }

    private Rules() { }

    // ---- small helpers

    static long time(String s) {
        try {
            return (s.length() == 10 ? LocalDate.parse(s).atStartOfDay(ZoneOffset.UTC).toInstant() : OffsetDateTime.parse(s).toInstant()).toEpochMilli();
        } catch (RuntimeException e) {
            return 0;
        }
    }

    /** A text, or "" when it is missing or null. Android writes a null as the word "null". */
    static String text(JSONObject o, String key) {
        return o == null || o.isNull(key) ? "" : o.optString(key, "");
    }

    static List<String> keys(JSONObject o) {
        List<String> out = new ArrayList<>();
        if (o != null) for (Iterator<String> i = o.keys(); i.hasNext(); ) out.add(i.next());
        return out;
    }

    static String slug(String name) {
        return name.toLowerCase(Locale.ROOT).replaceAll("[^a-z0-9]+", "-").replaceAll("^-|-$", "");
    }

    static String title(String slug) {
        StringBuilder out = new StringBuilder();
        for (String w : slug.split("-")) if (!w.isEmpty()) out.append(out.length() > 0 ? " " : "").append(Character.toUpperCase(w.charAt(0))).append(w.substring(1));
        return out.toString();
    }

    static String day(String iso) {
        long t = time(iso);
        return t == 0 ? iso : DateTimeFormatter.ofPattern("d MMMM yyyy", Locale.ENGLISH).withZone(ZoneOffset.UTC).format(java.time.Instant.ofEpochMilli(t));
    }

    /** A name as it stands inside a sentence. */
    static String the(String name) {
        return name.startsWith("The ") ? "the " + name.substring(4) : name.matches("(United|Central African|Dominican|Solomon|Marshall) .*|Netherlands|Philippines|Bahamas|Maldives|Gambia|Comoros|Seychelles") ? "the " + name : name;
    }

    static String sites(int n) {
        return n + (n == 1 ? " news site" : " news sites");
    }

    static String host(String url) {
        Matcher m = Pattern.compile("^https?://(?:www\\.)?([^/?#:]+)").matcher(url);
        return m.find() ? m.group(1) : "";
    }

    static boolean barred(String text) {
        return NAMES.matcher(text.replaceAll("(?i)\\bindian ocean\\b|\\b(american|west) indians?\\b", " ").replaceAll("[-_/]", " ")).find();
    }

    /** Without names of ships and call signs of aircraft, as `clean` in desk/situation.js. */
    static String clean(String s) {
        return s.replaceAll("\\b(?:USS|USNS|USCGC|HMS|HMCS|HMAS|RFA|INS|ROKS|MV|M/V)\\s+(?:[A-Z][\\w.'\u2019-]*\\s?){1,4}", "[ship withheld] ").replaceAll("\\b(?:RCH|REACH|CNV|SPAR|FORTE|LAGR|JAKE|HOMER)\\s?\\d{2,4}\\b", "[call sign withheld]").trim();
    }

    /** The middle value, or -1 when there are fewer than six: then nothing is known about what is usual. */
    static double middle(List<Integer> values) {
        if (values.size() < 6) return -1;
        List<Integer> l = new ArrayList<>(values);
        Collections.sort(l);
        int h = l.size() / 2;
        return l.size() % 2 == 1 ? l.get(h) : (l.get(h - 1) + l.get(h)) / 2.0;
    }

    static String chance(double p) {
        for (Object[] c : CHANCES) if (p * 100 <= (Integer) c[0]) return (String) c[1];
        return (String) CHANCES[CHANCES.length - 1][1];
    }

    // ---- the countries of the map, from web/world.js

    static final class Places {
        final Map<String, String> names = new LinkedHashMap<>(), codes = new HashMap<>();
        final Map<String, Pattern> spoken = new LinkedHashMap<>();

        Places(String world) throws JSONException {
            Matcher m = Pattern.compile("COUNTRIES = (\\[.*?\\]);\\n").matcher(world);
            if (!m.find()) throw new JSONException("no countries in world.js");
            JSONArray all = new JSONArray(m.group(1));
            for (int i = 0; i < all.length(); i++) {
                String code = all.getJSONArray(i).getString(0), name = all.getJSONArray(i).getString(1);
                names.put(code, name);
                codes.put(slug(name), code);
                if (!BLOCKED.contains(code)) spoken.put(code, Pattern.compile("\\b(" + (PEOPLE.containsKey(code) ? PEOPLE.get(code) : Pattern.quote(name)) + ")\\b", Pattern.CASE_INSENSITIVE));
            }
            codes.putAll(ALSO);
        }

        /** The code of a country, or "" for a sea or a region. */
        String code(String name) {
            String c = codes.get(slug(name));
            return c == null ? "" : c;
        }

        /** The countries a news title names. South Sudan is not Sudan. */
        List<String> in(String title) {
            List<String> out = new ArrayList<>();
            for (Map.Entry<String, Pattern> e : spoken.entrySet())
                if (e.getValue().matcher(e.getKey().equals("SDN") ? title.replaceAll("(?i)\\bsouth sudan\\w*", " ") : title).find()) out.add(e.getKey());
            return out;
        }
    }

    // ---- what the phone remembers of the hourly readings

    /** Adds the lines of data/signals/YYYY-MM.jsonl to what is known, in order of time, three days of it. A line that cannot be read is left out. */
    static JSONArray remember(JSONArray known, String lines, long now) throws JSONException {
        Map<Long, JSONObject> by = new java.util.TreeMap<>();
        for (int i = 0; i < known.length(); i++) by.put(known.getJSONObject(i).getLong("at"), known.getJSONObject(i));
        for (String line : lines.split("\n")) {
            try {
                JSONObject run = new JSONObject(line), s = run.getJSONObject("signals");
                long at = time(run.getString("at"));
                if (at > 0 && at <= now + HOUR) by.put(at, small(at, s));
            } catch (JSONException e) {
                continue; // torn at the start, or not a reading
            }
        }
        JSONArray out = new JSONArray();
        for (Map.Entry<Long, JSONObject> e : by.entrySet()) if (now - e.getKey() < KEPT) out.put(e.getValue());
        return out;
    }

    private static JSONObject data(JSONObject signals, String kind) {
        JSONObject s = signals.optJSONObject(kind);
        return s != null && "ok".equals(text(s, "status")) ? s.optJSONObject("data") : null;
    }

    private static JSONObject small(long at, JSONObject s) throws JSONException {
        JSONObject out = new JSONObject().put("at", at), force = data(s, "force"), leads = data(s, "leads"), air = data(s, "aircraft");
        if (force != null) {
            JSONObject n = new JSONObject(), links = new JSONObject(), all = force.optJSONObject("countries");
            for (String c : keys(all)) {
                n.put(c, all.getJSONObject(c).optInt("n"));
                if (all.getJSONObject(c).optJSONArray("links") != null) links.put(c, all.getJSONObject(c).getJSONArray("links"));
            }
            out.put("force", n).put("links", links);
        }
        if (leads != null) {
            JSONArray heads = new JSONArray(), all = leads.optJSONArray("stories");
            for (int i = 0; all != null && i < all.length(); i++) {
                JSONObject h = all.getJSONObject(i);
                heads.put(new JSONObject().put("t", text(h, "t")).put("u", text(h, "u")).put("s", text(h, "s")));
            }
            out.put("heads", heads).put("deeds", leads.optJSONObject("deeds") == null ? new JSONObject() : leads.getJSONObject("deeds"));
        }
        if (air != null) {
            JSONObject n = new JSONObject(), all = air.optJSONObject("regions");
            for (String r : keys(all)) if (!r.equals(BLOCKED_REGION)) n.put(r, all.getJSONObject(r).optInt("all"));
            out.put("air", n).put("world", air.optInt("worldwide"));
        }
        return out;
    }

    // ---- everything the app shows

    static JSONObject feed(Places places, JSONArray runs, JSONObject watch, JSONObject forecasts, JSONObject state, JSONObject digest, long now) throws JSONException {
        List<JSONObject> cards = new ArrayList<>();
        Map<String, JSONObject> lands = new LinkedHashMap<>();
        long at = runs.length() == 0 ? 0 : runs.getJSONObject(runs.length() - 1).getLong("at");
        said(places, runs, cards, now);
        force(places, runs, cards, lands);
        headlines(places, runs, lands, now);
        travel(places, watch, cards, lands, now);
        flights(places, watch, cards, lands, now);
        linked(digest, cards, digest == null || time(text(digest, "at")) == 0 ? at : time(text(digest, "at")));
        stoodOut(places, state, cards, now);
        JSONObject guesses = forecasts(places, forecasts, cards, now);
        cards.sort((a, b) -> {
            int l = b.optInt("level") - a.optInt("level"), t = Long.compare(b.optLong("at"), a.optLong("at"));
            return l != 0 ? l : t != 0 ? t : b.optInt("n") - a.optInt("n");
        });
        JSONArray times = new JSONArray();
        for (int i = 0; i < runs.length(); i++) if (runs.getJSONObject(i).optJSONObject("force") != null) times.put(runs.getJSONObject(i).getLong("at"));
        JSONObject countries = new JSONObject();
        for (Map.Entry<String, JSONObject> e : lands.entrySet()) countries.put(e.getKey(), e.getValue());
        JSONObject feed = new JSONObject().put("at", at).put("made", now).put("learning", now < LEARNED).put("hidden", new JSONArray(new java.util.TreeSet<>(BLOCKED))).put("times", times).put("cards", new JSONArray(cards)).put("countries", countries).put("forecasts", guesses)
            .put("reels", reels(state)).put("air", air(runs)).put("fleet", fleet(watch));
        return feed.put("brief", brief(feed));
    }

    private static JSONObject card(String id, String code, String name, int level, String kind, String title, String text, String why, long at) throws JSONException {
        return new JSONObject().put("id", id).put("code", code).put("name", name).put("level", level).put("kind", kind).put("title", title).put("text", text).put("why", why).put("at", at);
    }

    private static JSONObject land(Places places, Map<String, JSONObject> lands, String code) throws JSONException {
        JSONObject l = lands.get(code);
        if (l == null) lands.put(code, l = new JSONObject().put("name", places.names.get(code)));
        return l;
    }

    private static void add(JSONObject o, String key, Object what) throws JSONException {
        if (o.optJSONArray(key) == null) o.put(key, new JSONArray());
        o.getJSONArray(key).put(what);
    }

    /** News sites that say in a title that the US struck a state, or that a state hit US forces. */
    private static void said(Places places, JSONArray runs, List<JSONObject> cards, long now) throws JSONException {
        Map<String, int[]> seen = new LinkedHashMap<>(); // newest count, highest, readings with many
        Map<String, Long> last = new HashMap<>();
        for (int i = runs.length() - 1; i >= 0; i--) {
            JSONObject run = runs.getJSONObject(i), deeds = run.optJSONObject("deeds");
            long at = run.getLong("at");
            if (now - at > STORY) break;
            for (String k : keys(deeds)) {
                int n = deeds.optInt(k);
                if (n < FEW || k.equals("us>israel") && at < MISREAD) continue;
                int[] x = seen.get(k);
                if (x == null) {
                    seen.put(k, x = new int[] {n, 0, 0});
                    last.put(k, at);
                }
                x[1] = Math.max(x[1], n);
                if (n >= MANY) x[2]++;
            }
        }
        for (Map.Entry<String, int[]> e : seen.entrySet()) {
            String k = e.getKey();
            boolean ours = k.startsWith("us>");
            String other = ours ? k.substring(3) : k.replaceAll(">.*$", ""), name = title(other), code = places.code(other);
            int[] x = e.getValue();
            if (BLOCKED.contains(code) || barred(name)) continue;
            boolean high = x[2] >= 2;
            cards.add(card("said-" + k, code, name, high ? HIGH : MEDIUM, NEWS, sites(x[0]) + (x[0] == 1 ? " says " : " say ") + (ours ? "the US struck " + the(name) : name + " hit US forces"),
                "Counted from news titles. The most in one reading of the last 6 hours: " + x[1] + "." + (high ? "" : " Some may write about an earlier strike.") + " Cniht has not seen it itself.",
                high ? "High: 10 or more news sites say so, in at least two readings." : "Medium: at least 3 news sites say so.", last.get(k)).put("n", x[0]));
        }
    }

    /** How many news sites report armed force in each country within an hour. */
    private static void force(Places places, JSONArray runs, List<JSONObject> cards, Map<String, JSONObject> lands) throws JSONException {
        List<JSONObject> read = new ArrayList<>();
        for (int i = 0; i < runs.length(); i++) if (runs.getJSONObject(i).optJSONObject("force") != null) read.add(runs.getJSONObject(i));
        if (read.isEmpty()) return;
        Set<String> all = new java.util.TreeSet<>();
        for (JSONObject r : read) for (String c : keys(r.getJSONObject("force"))) if (!places.code(c).isEmpty() && !BLOCKED.contains(places.code(c))) all.add(places.code(c));
        JSONObject newest = read.get(read.size() - 1);
        for (String code : all) {
            List<Integer> n = new ArrayList<>();
            JSONArray line = new JSONArray(); // one number for each of the times in feed.times
            for (JSONObject r : read) {
                int most = 0; // Gaza and the West Bank are one place here: the higher count, because the sites may be the same
                for (String c : keys(r.getJSONObject("force"))) if (places.code(c).equals(code)) most = Math.max(most, r.getJSONObject("force").optInt(c));
                n.add(most);
                line.put(most);
            }
            int now = n.get(n.size() - 1), before = n.size() > 1 ? n.get(n.size() - 2) : 0;
            double usual = middle(n.subList(0, n.size() - 1));
            JSONObject l = land(places, lands, code).put("now", now).put("line", line);
            if (usual >= 0) l.put("usual", usual);
            JSONArray links = new JSONArray();
            for (String c : keys(newest.optJSONObject("links"))) {
                JSONArray from = newest.getJSONObject("links").getJSONArray(c);
                for (int i = 0; places.code(c).equals(code) && i < from.length(); i++)
                    if (from.optString(i).startsWith("http") && !barred(from.optString(i).replaceFirst("^https?://[^/]+", ""))) links.put(new JSONObject().put("site", host(from.optString(i))).put("url", from.optString(i)));
            }
            l.put("links", links);
            if (now < SOME || code.equals("USA")) continue; // the US is named in most stories as the one acting, not as the place
            boolean many = now >= MANY && before >= MANY, jump = usual >= 0 && now >= 8 && before >= 8 && Math.min(now, before) >= 3 * Math.max(usual, 1);
            String name = places.names.get(code);
            cards.add(card("force-" + code, code, name, many || jump ? MEDIUM : LOW, NEWS, sites(now) + (now == 1 ? " reports" : " report") + " armed force in " + the(name),
                "Counted over one hour of world news." + (usual < 0 ? "" : " The usual number in the last days is " + (usual == Math.rint(usual) ? String.valueOf((long) usual) : String.valueOf(usual)) + "."),
                jump ? "Medium: three times the usual number or more, in two readings in a row." : many ? "Medium: 10 or more news sites in two readings in a row." : "Low: 4 or more news sites in the newest reading.", newest.getLong("at")).put("n", now).put("links", links));
        }
    }

    /** Titles of the last day that name a country, newest first. */
    private static void headlines(Places places, JSONArray runs, Map<String, JSONObject> lands, long now) throws JSONException {
        Set<String> seen = new HashSet<>();
        for (int i = runs.length() - 1; i >= 0; i--) {
            JSONObject run = runs.getJSONObject(i);
            JSONArray heads = run.optJSONArray("heads");
            if (now - run.getLong("at") > DAY) break;
            for (int j = 0; heads != null && j < heads.length(); j++) {
                JSONObject h = heads.getJSONObject(j);
                String t = clean(text(h, "t"));
                if (t.isEmpty() || !text(h, "u").startsWith("http") || barred(t) || !seen.add(t.toLowerCase(Locale.ROOT))) continue;
                for (String code : places.in(t)) {
                    JSONObject l = land(places, lands, code);
                    if (l.optJSONArray("heads") == null || l.getJSONArray("heads").length() < 8) add(l, "heads", new JSONObject().put("title", t).put("site", text(h, "s")).put("url", text(h, "u")).put("at", run.getLong("at")));
                }
            }
        }
    }

    /** The US travel warnings at level 3 and 4. A change counts from the moment the robot saw it. */
    private static void travel(Places places, JSONObject watch, List<JSONObject> cards, Map<String, JSONObject> lands, long now) throws JSONException {
        JSONObject all = watch == null ? null : watch.optJSONObject("travel");
        for (String key : keys(all)) {
            JSONArray rows = all.optJSONArray(key);
            if (rows == null || rows.length() == 0) continue;
            JSONObject x = rows.getJSONObject(rows.length() - 1), old = rows.length() > 1 ? rows.getJSONObject(rows.length() - 2) : null;
            String name = text(x, "name"), code = places.code(key), staff = text(x, "staff");
            if (BLOCKED.contains(code) || barred(name)) continue;
            int level = x.optInt("level"), was = old == null ? 0 : old.optInt("level");
            if (!code.isEmpty()) add(land(places, lands, code), "travel", new JSONObject().put("name", name).put("level", level).put("day", text(x, "day")).put("staff", staff));
            long seen = time(text(x, "seen"));
            if (seen == 0 || now - seen > OFFICIAL) continue;
            boolean leave = !staff.isEmpty() && (old == null || text(old, "staff").isEmpty()), stale = seen - time(text(x, "day")) > 10 * DAY; // an old warning under a new name is no change
            if (!leave && level == was) continue;
            int grade = stale || level < was ? LOW : leave || level == 4 ? HIGH : MEDIUM;
            String s = staff.toLowerCase(Locale.ROOT), act = s.contains("suspend") ? "suspends its embassy work in " : s.contains("closed") ? "closes its embassy in " : s.contains("order") ? "orders embassy staff to leave " : "allows embassy staff to leave ";
            cards.add(card("travel-" + key + "-" + seen, code, name, grade, LIST, leave ? "The US " + act + the(name) : "The US " + (level < was ? "lowers" : "raises") + " its travel warning for " + the(name),
                (level == 4 ? "Level 4 of 4: do not travel." : "Level " + level + " of 4: reconsider travel.") + (was > 0 && was != level ? " It was level " + was + "." : "") + " Such warnings can also follow crime, unrest or illness.",
                grade == HIGH ? leave ? "High: an order or leave for embassy staff is on the official list." : "High: it reached the highest level." : grade == MEDIUM ? "Medium: it rose, but not to the highest level." : stale ? "Low: the warning itself is older than 10 days." : "Low: the warning became milder.", seen).put("group", leave || level < was ? "" : "travel-" + level));
        }
    }

    /** US flight bans and warnings of the aviation regulator FAA. */
    private static void flights(Places places, JSONObject watch, List<JSONObject> cards, Map<String, JSONObject> lands, long now) throws JSONException {
        JSONObject all = watch == null ? null : watch.optJSONObject("flights");
        for (String key : keys(all)) {
            JSONObject notices = all.getJSONObject(key).optJSONObject("notices");
            String name = text(all.getJSONObject(key), "name"), code = places.code(key);
            if (BLOCKED.contains(code) || barred(name)) continue;
            for (String no : keys(notices)) {
                JSONObject r = notices.getJSONObject(no);
                boolean gone = !text(r, "gone").isEmpty(), ban = text(r, "kind").equals("ban"), whole = text(r, "area").equals("all");
                if (gone) continue;
                String until = text(r, "until"), where = (whole ? "the airspace of " : "part of the airspace of ") + the(name);
                if (!until.isEmpty() && time(until) < now) continue; // it ran out and the robot has not read the list since
                if (!code.isEmpty()) add(land(places, lands, code), "flights", new JSONObject().put("no", no).put("ban", ban).put("whole", whole).put("until", until).put("why", text(r, "why")));
                long seen = time(text(r, "seen"));
                if (seen == 0 || now - seen > OFFICIAL || r.optBoolean("rule")) continue;
                boolean before = false, wider = whole;
                for (String o : keys(notices)) {
                    JSONObject y = notices.getJSONObject(o);
                    if (o.equals(no) || !text(y, "gone").isEmpty() && seen - time(text(y, "gone")) > 60 * DAY) continue;
                    before = true;
                    if (text(y, "area").equals("all")) wider = false;
                }
                boolean fresh = !before || wider;
                int grade = !fresh ? LOW : ban && whole ? HIGH : MEDIUM;
                cards.add(card("flights-" + key + "-" + no, code, name, grade, LIST, (fresh ? "The US " + (ban ? "bans its airlines from " : "warns its airlines about ") : "The US renews its flight " + (ban ? "ban for " : "warning for ")) + where,
                    "Notice " + no + "." + (text(r, "why").isEmpty() ? "" : " The reason it gives: " + text(r, "why") + ".") + (until.isEmpty() ? "" : " It runs until " + day(until) + "."),
                    grade == HIGH ? "High: a new ban for the whole airspace." : grade == MEDIUM ? "Medium: a new " + (ban ? "ban for part of the airspace." : "warning.") : "Low: it follows an earlier notice.", seen));
            }
        }
    }

    /** Regions where the robot linked unusual readings of different kinds (data/osint/digest/last.json). It can do so from about 15 January 2027 on. */
    private static void linked(JSONObject digest, List<JSONObject> cards, long at) throws JSONException {
        JSONObject grades = digest == null ? null : digest.optJSONObject("grades");
        Map<String, String> words = Map.of("alert", "two kinds", "probable", "three kinds", "confirmed", "four kinds");
        for (String region : keys(grades)) {
            String kinds = words.get(text(grades, region));
            if (kinds == null || region.equals(BLOCKED_REGION) || barred(region)) continue;
            boolean high = !kinds.startsWith("two");
            cards.add(card("linked-" + slug(region), "", region, high ? HIGH : MEDIUM, MEASURED, "Unusual readings around " + the(region), "Readings of " + kinds + " were far from normal there within the same 12 hours. That does not show that they belong together.",
                (high ? "High: " : "Medium: ") + kinds + " of evidence point to the same place.", at));
        }
    }

    /** What the robot itself made an alert about and no other file shows: explosions near nuclear test sites, and refuelling planes that gather. */
    private static void stoodOut(Places places, JSONObject state, List<JSONObject> cards, long now) throws JSONException {
        JSONObject posted = state == null ? null : state.optJSONObject("posted");
        for (String name : keys(posted)) {
            boolean blast = name.startsWith("alert-explosion-"), fuel = name.startsWith("alert-tankers-");
            JSONObject p = posted.optJSONObject(name);
            if (!blast && !fuel || p == null || now - time(text(p, "at")) > DAY || text(p, "first").isEmpty() || barred(text(p, "first")) || name.contains(slug(BLOCKED_REGION))) continue;
            cards.add(card(name, "", blast ? "Nuclear test site" : title(name.replaceAll("^alert-tankers-|-\\d{4}-\\d\\d-\\d\\d$", "")), blast ? HIGH : MEDIUM, MEASURED, text(p, "first"), blast ? "From the earthquake list of the US Geological Survey. Automatic listings are sometimes corrected." : "Only aircraft that send a public signal are counted.",
                blast ? "High: the list calls it an explosion, close to a nuclear test site." : "Medium: far above normal in two readings in a row.", time(text(p, "at"))));
        }
    }

    private static JSONObject forecasts(Places places, JSONObject book, List<JSONObject> cards, long now) throws JSONException {
        List<JSONObject> open = new ArrayList<>(), done = new ArrayList<>();
        int right = 0, scored = 0;
        for (String id : keys(book)) {
            JSONObject f = book.optJSONObject(id);
            if (f == null || Double.isNaN(f.optDouble("p")) || barred(text(f, "text")) || BLOCKED.contains(places.code(text(f, "country")))) continue;
            double p = f.optDouble("p");
            boolean empty = !f.isNull("void") && f.has("void"), settled = !f.isNull("outcome") && f.has("outcome") && !empty;
            JSONObject x = new JSONObject().put("id", id).put("code", places.code(text(f, "country"))).put("name", title(text(f, "country"))).put("text", text(f, "text")).put("p", p).put("chance", chance(p)).put("by", time(text(f, "by"))).put("asked", time(text(f, "asked")))
                .put("basis", f.has("of") && !f.isNull("of") ? f.optInt("yes") + " of " + f.optInt("of") + " past cases" : "Cniht's reading of the evidence");
            if (settled || empty) {
                x.put("settled", time(text(f, "settled"))).put("how", text(f, empty ? "void" : "how"));
                if (settled) {
                    boolean yes = f.optBoolean("outcome"), good = p >= .5 == yes;
                    x.put("happened", yes).put("right", good);
                    scored++;
                    if (good) right++;
                }
                done.add(x);
                if (settled && now - x.getLong("settled") < 2 * DAY) cards.add(card("settled-" + id, x.getString("code"), x.getString("name"), LOW, ESTIMATE, (x.getBoolean("happened") ? "It happened: " : "It did not happen: ") + text(f, "text"),
                    "Cniht had called it " + chance(p) + " (" + Math.round(p * 100) + "%).", "Low: a forecast was scored.", x.getLong("settled")));
            } else {
                open.add(x);
                if (now - x.getLong("asked") < 2 * DAY && x.getLong("by") > now) cards.add(card("asked-" + id, x.getString("code"), x.getString("name"), LOW, ESTIMATE, "New forecast: " + chance(p), text(f, "text") + ". Chance: " + Math.round(p * 100) + "%, from " + x.getString("basis") + ".",
                    "Low: an estimate, not an event.", x.getLong("asked")));
            }
        }
        open.sort((a, b) -> Long.compare(a.optLong("by"), b.optLong("by")));
        done.sort((a, b) -> Long.compare(b.optLong("settled"), a.optLong("settled")));
        return new JSONObject().put("open", new JSONArray(open)).put("done", new JSONArray(done)).put("right", right).put("scored", scored);
    }

    private static JSONArray reels(JSONObject state) throws JSONException {
        JSONObject posted = state == null ? null : state.optJSONObject("posted");
        List<JSONObject> out = new ArrayList<>();
        for (String name : keys(posted)) {
            JSONObject p = posted.optJSONObject(name);
            String zip = text(p, "zip"), first = text(p, "first");
            if (p == null || barred(first) || barred(name) || !zip.matches("https://github\\.com/[\\w./-]+\\.zip")) continue;
            boolean wrong = WRONG.contains(name);
            JSONObject x = new JSONObject().put("name", name).put("title", first.isEmpty() ? title(name.replaceAll("^\\d+-|-\\d{4}-\\d\\d-\\d\\d$", "")) : first).put("at", time(text(p, "at"))).put("kind", text(p, "kind").isEmpty() ? "piece" : text(p, "kind")).put("posted", !text(p, "id").isEmpty()).put("wrong", wrong);
            if (!wrong) x.put("zip", zip);
            out.add(x);
        }
        out.sort((a, b) -> Long.compare(b.optLong("at"), a.optLong("at")));
        return new JSONArray(out.subList(0, Math.min(30, out.size())));
    }

    private static JSONObject air(JSONArray runs) throws JSONException {
        List<JSONObject> read = new ArrayList<>();
        for (int i = 0; i < runs.length(); i++) if (runs.getJSONObject(i).optJSONObject("air") != null) read.add(runs.getJSONObject(i));
        if (read.isEmpty()) return new JSONObject();
        JSONObject newest = read.get(read.size() - 1);
        List<JSONObject> rows = new ArrayList<>();
        for (String r : keys(newest.getJSONObject("air"))) {
            List<Integer> old = new ArrayList<>();
            for (JSONObject x : read.subList(0, read.size() - 1)) if (x.getJSONObject("air").has(r)) old.add(x.getJSONObject("air").getInt(r));
            JSONObject row = new JSONObject().put("name", r).put("now", newest.getJSONObject("air").getInt(r));
            if (middle(old) >= 0) row.put("usual", middle(old));
            rows.add(row);
        }
        rows.sort((a, b) -> b.optInt("now") - a.optInt("now"));
        return new JSONObject().put("at", newest.getLong("at")).put("world", newest.optInt("world")).put("regions", new JSONArray(rows));
    }

    private static JSONObject fleet(JSONObject watch) throws JSONException {
        JSONObject all = watch == null ? null : watch.optJSONObject("fleet");
        List<String> days = keys(all);
        Collections.sort(days);
        if (days.isEmpty()) return new JSONObject();
        JSONObject seas = all.getJSONObject(days.get(days.size() - 1));
        List<JSONObject> rows = new ArrayList<>();
        for (String sea : keys(seas)) if (seas.getJSONArray(sea).optInt(0) > 0) rows.add(new JSONObject().put("sea", sea).put("n", seas.getJSONArray(sea).optInt(0)));
        rows.sort((a, b) -> b.optInt("n") - a.optInt("n"));
        return new JSONObject().put("day", days.get(days.size() - 1)).put("seas", new JSONArray(rows));
    }

    // ---- what the phone rings for

    /** The choices of the owner of the phone, with every value in its range: {"all": least level from any country or 0, "watch": {"IRN": least level or 0 for silent}, "reels": true, "brief": hour or -1}. */
    static JSONObject settings(Places places, JSONObject raw) throws JSONException {
        JSONObject watch = new JSONObject(), old = raw.optJSONObject("watch");
        for (String code : keys(old)) if (places.names.containsKey(code) && !BLOCKED.contains(code)) watch.put(code, Math.max(0, Math.min(HIGH, old.optInt(code, MEDIUM))));
        int brief = raw.optInt("brief", 8);
        return new JSONObject().put("all", Math.max(0, Math.min(HIGH, raw.optInt("all", HIGH)))).put("watch", watch).put("reels", raw.optBoolean("reels", true)).put("brief", brief < 0 || brief > 23 ? -1 : brief);
    }

    /**
     * What is new since the last look and what the owner wants to hear of: [{id, channel, title, text, code}], the most important first.
     * `told` is changed: it holds everything that was seen, with its highest level, and forgets a thing a day after it is gone. So nothing rings twice, and a country that joins the watchlist does not ring for what was there before.
     * The very first look (told is empty) rings for nothing.
     */
    static List<JSONObject> ring(JSONObject feed, JSONObject settings, JSONObject told, long now, ZoneOffset zone) throws JSONException {
        boolean first = told.length() == 0;
        List<JSONObject> out = new ArrayList<>();
        JSONArray cards = feed.getJSONArray("cards"), reels = feed.getJSONArray("reels");
        JSONObject watch = settings.getJSONObject("watch");
        Map<String, List<JSONObject>> groups = new HashMap<>();
        String[] channel = {"", "low", "medium", "high"};
        for (int i = 0; i < cards.length(); i++) {
            JSONObject c = cards.getJSONObject(i), old = told.optJSONObject(c.getString("id"));
            int level = c.getInt("level"), was = old == null ? 0 : old.optInt("l"), all = settings.getInt("all"), own = watch.optInt(c.getString("code"), 0);
            if (!first && level > was && (all > 0 && level >= all || own > 0 && level >= own)) {
                JSONObject n = new JSONObject().put("id", c.getString("id")).put("channel", channel[level]).put("title", c.getString("title")).put("text", KINDS.get(c.getString("kind")) + ". " + c.getString("why")).put("code", c.getString("code")).put("name", c.getString("name"));
                out.add(n);
                if (!text(c, "group").isEmpty()) groups.computeIfAbsent(c.getString("group"), k -> new ArrayList<>()).add(n);
            }
            told.put(c.getString("id"), new JSONObject().put("l", Math.max(level, was)).put("t", now));
        }
        for (Map.Entry<String, List<JSONObject>> e : groups.entrySet()) { // three or more travel warnings that change at once ring once
            List<JSONObject> g = e.getValue();
            if (g.size() < 3) continue;
            List<String> names = new ArrayList<>();
            for (JSONObject n : g) names.add(n.getString("name"));
            g.get(0).put("id", e.getKey()).put("title", "The US raises its travel warning for " + g.size() + " countries").put("text", "Now at level " + e.getKey().replaceAll("\\D", "") + " of 4: " + String.join(", ", names) + ".").put("code", "");
            out.removeAll(g.subList(1, g.size()));
        }
        for (int i = 0; i < reels.length(); i++) {
            JSONObject r = reels.getJSONObject(i);
            String id = "reel-" + r.getString("name");
            if (!first && !told.has(id) && settings.getBoolean("reels") && !r.getBoolean("wrong")) out.add(new JSONObject().put("id", id).put("channel", "reels").put("title", "A new reel is ready").put("text", r.getString("title")).put("code", "reels"));
            told.put(id, new JSONObject().put("t", now));
        }
        OffsetDateTime here = java.time.Instant.ofEpochMilli(now).atOffset(zone);
        int late = here.getHour() - settings.getInt("brief"); // a phone that was off in the morning gets it up to five hours later
        String id = "brief-" + here.toLocalDate();
        if (settings.getInt("brief") >= 0 && late >= 0 && late < 6 && !told.has(id)) {
            if (!first) out.add(new JSONObject().put("id", "brief").put("channel", "brief").put("title", "The last 24 hours").put("text", brief(feed)).put("code", ""));
            told.put(id, new JSONObject().put("t", now));
        }
        for (String k : keys(told)) if (now - told.getJSONObject(k).optLong("t") > DAY) told.remove(k);
        if (first) told.put("start", new JSONObject().put("t", Long.MAX_VALUE / 2));
        return out;
    }

    /** One line on the last day, for the morning notification and the top of the first screen. */
    static String brief(JSONObject feed) throws JSONException {
        int[] n = new int[4];
        List<String> top = new ArrayList<>();
        JSONArray cards = feed.getJSONArray("cards");
        for (int i = 0; i < cards.length(); i++) {
            JSONObject c = cards.getJSONObject(i);
            if (feed.getLong("made") - c.getLong("at") > DAY) continue;
            n[c.getInt("level")]++;
            if (c.getInt("level") == HIGH && !top.contains(c.getString("name"))) top.add(c.getString("name"));
        }
        if (n[HIGH] + n[MEDIUM] + n[LOW] == 0) return "Nothing stood out.";
        return n[HIGH] + " high, " + n[MEDIUM] + " medium and " + n[LOW] + " low." + (top.isEmpty() ? "" : " High: " + String.join(", ", top.subList(0, Math.min(4, top.size()))) + (top.size() > 4 ? " and " + (top.size() - 4) + " more" : "") + ".");
    }
}
