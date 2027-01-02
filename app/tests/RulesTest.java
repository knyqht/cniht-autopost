package app.cniht;

import java.nio.file.Files;
import java.nio.file.Path;
import java.time.ZoneOffset;
import java.util.List;
import java.util.stream.Collectors;
import org.json.JSONArray;
import org.json.JSONObject;

/** Tests of the fixed rules. Plain Java: no phone, no network, no test library. app/tests/rules.sh runs them. */
public final class RulesTest {
    static final long NOW = Rules.time("2027-01-10T12:00:00+00:00");
    static final ZoneOffset INDIA = ZoneOffset.ofHoursMinutes(5, 30);
    static Rules.Places places;
    static int checks;

    static void check(boolean ok, String what) {
        checks++;
        if (!ok) throw new AssertionError(what);
    }

    static void same(Object want, Object got, String what) {
        check(String.valueOf(want).equals(String.valueOf(got)), what + ": wanted " + want + ", got " + got);
    }

    /** One line of data/signals, `hours` ago. Single quotes stand for double ones. */
    static String line(double hours, String force, String deeds, String stories) {
        String at = java.time.Instant.ofEpochMilli(NOW - (long) (hours * Rules.HOUR)).atOffset(ZoneOffset.UTC).toString();
        return ("{'at': '" + at + "', 'signals': {'force': {'status': 'ok', 'data': {'countries': {" + force + "}}}, 'leads': {'status': 'ok', 'data': {'stories': [" + stories + "], 'deeds': {" + deeds + "}}},"
            + "'aircraft': {'status': 'ok', 'data': {'worldwide': 80, 'regions': {'Middle East': {'all': 4}, 'South Asia': {'all': 9}}}}}}").replace("'", "\"");
    }

    static JSONObject json(String s) {
        return new JSONObject(s.replace("'", "\""));
    }

    static JSONObject feed(String lines, String watch, String forecasts, String state, String digest, long now) {
        return Rules.feed(places, Rules.remember(new JSONArray(), lines, now), json(watch), json(forecasts), json(state), json(digest), now);
    }

    static JSONObject news(String... lines) {
        return feed(String.join("\n", lines), "{}", "{}", "{}", "{}", NOW);
    }

    static JSONObject lists(String watch) {
        return feed(line(0, "", "", ""), watch, "{}", "{}", "{}", NOW);
    }

    static JSONObject card(JSONObject feed, String id) {
        for (Object c : feed.getJSONArray("cards")) if (((JSONObject) c).getString("id").equals(id)) return (JSONObject) c;
        return null;
    }

    static int level(JSONObject feed, String id) {
        JSONObject c = card(feed, id);
        return c == null ? 0 : c.getInt("level");
    }

    public static void main(String[] a) throws Exception {
        places = new Rules.Places(Files.readString(Path.of(a[0])));
        strikes();
        force();
        memory();
        travel();
        flights();
        linked();
        forecasts();
        reels();
        headlines();
        blocked();
        ring();
        settings();
        odd();
        System.out.println(checks + " checks passed");
    }

    static void strikes() {
        same(3, level(news(line(2, "", "'us>iran': 12", ""), line(1, "", "'us>iran': 31", "")), "said-us>iran"), "many sites in two readings");
        same(2, level(news(line(1, "", "'us>iran': 31", "")), "said-us>iran"), "many sites in one reading only");
        same(2, level(news(line(1, "", "'us>iran': 3", "")), "said-us>iran"), "three sites");
        same(0, level(news(line(1, "", "'us>iran': 2", "")), "said-us>iran"), "two sites are too few");
        same(0, level(news(line(7, "", "'us>iran': 31", ""), line(6.500, "", "'us>iran': 31", "")), "said-us>iran"), "older than six hours");
        JSONObject back = card(news(line(1, "", "'iran>us': 4", "")), "said-iran>us");
        same("4 news sites say Iran hit US forces", back.getString("title"), "words for an answer");
        same("IRN", back.getString("code"), "country of an answer");
        long then = Rules.time("2027-01-02T04:30:00+00:00");
        String misread = "{\"at\": \"2027-01-02T02:32:02+00:00\", \"signals\": {\"leads\": {\"status\": \"ok\", \"data\": {\"stories\": [], \"deeds\": {\"us>israel\": 9, \"us>iran\": 28}}}}}";
        JSONObject f = feed(misread, "{}", "{}", "{}", "{}", then);
        same(0, level(f, "said-us>israel"), "the misreading of 2 January");
        same(2, level(f, "said-us>iran"), "what was right in the same reading");
        check(!news(line(2, "", "'us>iran': 12", ""), line(1, "", "'us>iran': 31", "")).toString().toLowerCase().contains("confirmed"), "the word confirmed is never used");
    }

    static void force() {
        String[] quiet = new String[8];
        for (int i = 0; i < 8; i++) quiet[i] = line(12 - i, "'Iran': {'n': 2}, 'Mali': {'n': 12}", "", "");
        JSONObject f = news(String.join("\n", quiet), line(1, "'Iran': {'n': 9}", "", ""), line(0, "'Iran': {'n': 8, 'links': ['https://www.site.com/a', 'https://site.com/delhi-talks', 'javascript:alert(1)']}, 'Mali': {'n': 12}, 'Chad': {'n': 4}, 'Peru': {'n': 3}, 'Atlantis': {'n': 50}, 'United States': {'n': 60}", "", ""));
        same(2, level(f, "force-IRN"), "three times the usual number, twice");
        same(1, level(f, "force-MLI"), "many, but not in the reading before");
        same(1, level(f, "force-TCD"), "four sites");
        same(0, level(f, "force-PER"), "three sites are no card");
        same(3, f.getJSONObject("countries").getJSONObject("PER").getInt("now"), "but they are on the page of the country");
        same(0, level(f, "force-USA"), "the US is named as the one acting");
        same(2, f.getJSONObject("countries").getJSONObject("IRN").getInt("usual"), "usual number");
        same(1, card(f, "force-IRN").getJSONArray("links").length(), "only web links, and none that names a place we leave out");
        same(10, f.getJSONArray("times").length(), "a time for each number");
        same(10, f.getJSONObject("countries").getJSONObject("TCD").getJSONArray("line").length(), "a number for each time");
        same(1, level(news(line(1, "'Iran': {'n': 9}", "", ""), line(0, "'Iran': {'n': 9}", "", "")), "force-IRN"), "without enough readings nothing is known about what is usual");
        same(2, level(news(line(1, "'Gaza Strip': {'n': 11}", "", ""), line(0, "'Gaza Strip': {'n': 11}, 'West Bank': {'n': 5}", "", "")), "force-PSE"), "Gaza and the West Bank are one place");
        same(11, card(news(line(0, "'Gaza Strip': {'n': 11}, 'West Bank': {'n': 5}", "", "")), "force-PSE").getInt("n"), "and are not added up");
    }

    static void memory() {
        JSONArray runs = Rules.remember(new JSONArray(), "orn from the middle of a line\"}\n" + line(80, "", "", "") + "\n" + line(2, "", "", "") + "\n" + line(1, "", "", "") + "\n{\"at\": \"2031-01-01T00:00:00+00:00\", \"signals\": {}}\n", NOW);
        same(2, runs.length(), "a torn line, an old one and one from the future are left out");
        runs = Rules.remember(runs, line(1, "'Iran': {'n': 7}", "", "") + "\n" + line(0, "", "", ""), NOW);
        same(3, runs.length(), "the same reading twice is one");
        check(runs.getJSONObject(0).getLong("at") < runs.getJSONObject(1).getLong("at"), "in order of time");
    }

    static String warn(String slug, String name, String rows) {
        return "{'travel': {'" + slug + "': [" + rows.replace("{", "{'name': '" + name + "', 'staff': '', ").replace("'staff': '', 'staff'", "'staff'") + "]}}";
    }

    static void travel() {
        String old = "{'level': 3, 'day': '2026-10-01'}";
        same(3, level(lists(warn("oman", "Oman", old + ", {'level': 4, 'day': '2027-01-09', 'seen': '2027-01-10T05:00:00+00:00'}")), "travel-oman-" + Rules.time("2027-01-10T05:00:00+00:00")), "raised to the highest level");
        same(0, lists(warn("oman", "Oman", old)).getJSONArray("cards").length(), "an old warning is no news");
        same(3, lists(warn("oman", "Oman", old)).getJSONObject("countries").getJSONObject("OMN").getJSONArray("travel").getJSONObject(0).getInt("level"), "but stands on the page of the country");
        same(0, lists(warn("oman", "Oman", old + ", {'level': 4, 'day': '2027-01-01', 'seen': '2027-01-06T05:00:00+00:00'}")).getJSONArray("cards").length(), "after three days it is no news any more");
        JSONObject less = lists(warn("oman", "Oman", "{'level': 4, 'day': '2026-10-01'}, {'level': 3, 'day': '2027-01-09', 'seen': '2027-01-10T05:00:00+00:00'}")).getJSONArray("cards").getJSONObject(0);
        same("The US lowers its travel warning for Oman", less.getString("title"), "lowered");
        same(1, less.getInt("level"), "lowered is low");
        JSONObject staff = lists("{'travel': {'chad': [{'name': 'Chad', 'level': 3, 'staff': '', 'day': '2026-10-01'}, {'name': 'Chad', 'level': 3, 'staff': 'Ordered departure of staff', 'day': '2027-01-09', 'seen': '2027-01-10T05:00:00+00:00'}]}}").getJSONArray("cards").getJSONObject(0);
        same("The US orders embassy staff to leave Chad", staff.getString("title"), "embassy staff");
        same(3, staff.getInt("level"), "embassy staff is high");
        same(1, lists(warn("oman", "Oman", "{'level': 4, 'day': '2026-10-01', 'seen': '2027-01-10T05:00:00+00:00'}")).getJSONArray("cards").getJSONObject(0).getInt("level"), "an old warning that the robot saw late");
        same("MMR", lists(warn("burma", "Burma", "{'level': 4, 'day': '2027-01-09', 'seen': '2027-01-10T05:00:00+00:00'}")).getJSONArray("cards").getJSONObject(0).getString("code"), "other names of a country");
    }

    static JSONObject ban(String notices) {
        return lists("{'flights': {'cuba': {'name': 'Cuba', 'notices': {" + notices + "}}}}");
    }

    static void flights() {
        String seen = "'seen': '2027-01-10T05:00:00+00:00'";
        same(3, level(ban("'A1': {'area': 'all', 'kind': 'ban', " + seen + "}"), "flights-cuba-A1"), "a first ban for the whole country");
        same(2, level(ban("'A1': {'area': 'part', 'kind': 'ban', " + seen + "}"), "flights-cuba-A1"), "a first ban for a part");
        same(2, level(ban("'A1': {'area': 'all', 'kind': 'warning', " + seen + "}"), "flights-cuba-A1"), "a warning");
        same(1, level(ban("'A0': {'area': 'part', 'kind': 'ban', 'gone': '2027-01-10T04:00:00+00:00'}, 'A1': {'area': 'part', 'kind': 'ban', " + seen + "}"), "flights-cuba-A1"), "a renewal");
        same(3, level(ban("'A0': {'area': 'part', 'kind': 'ban'}, 'A1': {'area': 'all', 'kind': 'ban', " + seen + "}"), "flights-cuba-A1"), "from a part to the whole country");
        same(0, ban("'A1': {'area': 'all', 'kind': 'ban', 'gone': '2027-01-10T06:00:00+00:00', " + seen + "}").getJSONArray("cards").length(), "a notice that is gone");
        same(0, ban("'A1': {'area': 'all', 'kind': 'ban', 'until': '2027-01-10T06:00:00+00:00', " + seen + "}").getJSONObject("countries").length(), "a notice that ran out");
        same(0, ban("'S1': {'area': 'all', 'kind': 'ban', 'rule': true, " + seen + "}").getJSONArray("cards").length(), "a standing rule is no news");
        same("", lists("{'flights': {'persian-gulf': {'name': 'the Persian Gulf', 'notices': {'A1': {'area': 'all', 'kind': 'warning', " + seen + "}}}}}").getJSONArray("cards").getJSONObject(0).getString("code"), "a sea has no country");
    }

    static void linked() {
        JSONObject f = feed(line(0, "", "", ""), "{}", "{}", "{}", "{'grades': {'Middle East': 'probable', 'Eastern Europe': 'alert', 'Northern Europe': 'watch', 'South Asia': 'confirmed'}}", NOW);
        same(3, level(f, "linked-middle-east"), "three kinds of evidence");
        same(2, level(f, "linked-eastern-europe"), "two kinds of evidence");
        same(2, f.getJSONArray("cards").length(), "nothing else");
    }

    static void forecasts() {
        JSONObject f = feed(line(0, "", "", ""), "{}", "{'a': {'kind': 'x', 'country': 'iran', 'p': 0.33, 'text': 'A', 'asked': '2026-12-31T05:00:00+00:00', 'by': '2027-01-14T05:00:00+00:00', 'outcome': true, 'settled': '2027-01-10T05:00:00+00:00', 'how': 'H'},"
            + "'b': {'country': 'cuba', 'p': 0.8, 'yes': 3, 'of': 3, 'text': 'B', 'asked': '2027-01-10T05:00:00+00:00', 'by': '2027-01-14T05:00:00+00:00', 'outcome': null, 'settled': null},"
            + "'c': {'country': 'cuba', 'p': 0.8, 'text': 'C', 'asked': '2027-01-01T05:00:00+00:00', 'by': '2027-01-04T05:00:00+00:00', 'outcome': null, 'void': 'The list was away', 'settled': '2027-01-04T05:00:00+00:00'}}", "{}", "{}", NOW).getJSONObject("forecasts");
        same("1 0 1 2", f.getInt("scored") + " " + f.getInt("right") + " " + f.getJSONArray("open").length() + " " + f.getJSONArray("done").length(), "one scored and wrong, one open, one void");
        same("3 of 3 past cases", f.getJSONArray("open").getJSONObject(0).getString("basis"), "what a forecast rests on");
        same("almost no chance, very unlikely, unlikely, roughly even, likely, very likely, almost certain", List.of(.05, .11, .33, .5, .8, .9, .99).stream().map(Rules::chance).collect(Collectors.joining(", ")), "words for chances");
    }

    static void reels() {
        String zip = "https://github.com/knyqht/cniht-autopost/releases/download/posts/";
        JSONArray r = feed(line(0, "", "", ""), "{}", "{}", "{'posted': {'a': {'at': '2027-01-10T05:00:00+00:00', 'zip': '" + zip + "a.zip', 'kind': 'reel', 'first': 'A reel'}, 'b': {'at': '2027-01-10T05:00:00+00:00', 'zip': 'https://evil.example/b.zip', 'first': 'B'},"
            + "'alert-strike-israel-2027-01-02': {'at': '2027-01-02T02:32:02+00:00', 'zip': '" + zip + "c.zip', 'kind': 'reel', 'first': 'The US has struck Israel, 9 news sites report.'}}}", "{}", NOW).getJSONArray("reels");
        same(2, r.length(), "a reel from anywhere else is left out");
        check(r.getJSONObject(0).getString("zip").endsWith("a.zip") && !r.getJSONObject(0).getBoolean("wrong"), "a good reel can be saved");
        check(r.getJSONObject(1).getBoolean("wrong") && !r.getJSONObject(1).has("zip"), "a wrong one cannot");
    }

    static String head(String title) {
        return "{'t': '" + title + "', 'u': 'https://a.com/x', 's': 'a.com'}";
    }

    static void headlines() {
        JSONObject c = news(line(1, "", "", head("South Sudan army moves") + "," + head("USS Gerald Ford sails past Iran") + "," + head("Iranian officials speak") + "," + head("iranian officials speak"))).getJSONObject("countries");
        check(c.has("SSD") && !c.has("SDN"), "South Sudan is not Sudan");
        same(2, c.getJSONObject("IRN").getJSONArray("heads").length(), "the same title twice is one");
        check(!c.toString().contains("Gerald") && c.toString().contains("[ship withheld]"), "no names of ships");
        same("A [call sign withheld] over Iran", Rules.clean("A FORTE11 over Iran"), "no call signs");
    }

    static void blocked() {
        String seen = "'seen': '2027-01-10T05:00:00+00:00'", zip = "https://github.com/knyqht/cniht-autopost/releases/download/posts/a.zip";
        JSONObject f = feed(line(1, "'India': {'n': 20}, 'Pakistan': {'n': 20}", "'us>pakistan': 20", "") + "\n" + line(0, "'India': {'n': 20}, 'Pakistan': {'n': 20}, 'China': {'n': 20}", "'us>pakistan': 20, 'pakistan>us': 20", head("China and India talk") + "," + head("Kashmir on edge, Iran says") + "," + head("Iran warns in the Indian Ocean")),
            "{'travel': {'india': [{'name': 'India', 'level': 4, 'staff': '', 'day': '2027-01-09', " + seen + "}]}, 'flights': {'pakistan': {'name': 'Pakistan', 'notices': {'A1': {'area': 'all', 'kind': 'ban', " + seen + "}}}}}",
            "{'a': {'country': 'pakistan', 'p': 0.5, 'text': 'X', 'asked': '2027-01-10T05:00:00+00:00', 'by': '2027-01-14T05:00:00+00:00'}, 'b': {'country': 'iran', 'p': 0.5, 'text': 'Iran visits Islamabad', 'asked': '2027-01-10T05:00:00+00:00', 'by': '2027-01-14T05:00:00+00:00'}}",
            "{'posted': {'alert-tankers-south-asia-2027-01-10': {'at': '2027-01-10T05:00:00+00:00', 'zip': '" + zip + "', 'first': 'Tankers'}, 'x': {'at': '2027-01-10T05:00:00+00:00', 'zip': '" + zip + "', 'first': 'Lahore'}}}", "{'grades': {'South Asia': 'probable'}}", NOW);
        same("[\"IND\",\"PAK\"]", f.remove("hidden"), "the app says what it leaves out");
        String all = f.toString().replace("Indian Ocean", "");
        check(!Rules.barred(all) && !all.contains("South Asia") && !all.contains("\"IND\"") && !all.contains("\"PAK\""), "nothing about India, Pakistan or Kashmir: " + all);
        check(all.contains("Iran warns in the"), "the ocean is not the country");
        check(f.getJSONObject("countries").has("CHN"), "China stays");
    }

    static List<String> ids(List<JSONObject> out) {
        return out.stream().map(x -> x.getString("id")).collect(Collectors.toList());
    }

    static void ring() {
        JSONObject set = Rules.settings(places, json("{'watch': {'MLI': 1}, 'brief': -1}")), told = new JSONObject();
        String zip = "https://github.com/knyqht/cniht-autopost/releases/download/posts/a.zip", a = line(3, "'Chad': {'n': 5}", "'us>iran': 12", ""), b = line(2, "'Chad': {'n': 5}, 'Mali': {'n': 5}", "'us>iran': 12, 'us>cuba': 4", "");
        same("[]", ids(Rules.ring(news(a, b), set, new JSONObject(), NOW, INDIA)), "the first look is silent, whatever there is");
        Rules.ring(news(a), set, told, NOW, INDIA);
        same("[said-us>iran, force-MLI]", ids(Rules.ring(news(a, b), set, told, NOW, INDIA)), "a level that rose to high, and the watched country; not medium from elsewhere");
        same("[]", ids(Rules.ring(news(a, b), set, told, NOW, INDIA)), "nothing rings twice");
        set.getJSONObject("watch").put("CUB", 1).put("TCD", 1);
        same("[]", ids(Rules.ring(news(a, b), set, told, NOW, INDIA)), "a new country on the list does not ring for what was there");
        JSONObject none = Rules.settings(places, json("{'all': 0, 'brief': -1}"));
        same("[]", ids(Rules.ring(news(line(2, "", "'us>syria': 12", ""), line(1, "", "'us>syria': 12", "")), none, told, NOW, INDIA)), "everything switched off");
        same("[said-us>iran]", ids(Rules.ring(news(a, b), Rules.settings(places, json("{'brief': -1}")), new JSONObject(told.toString()) {{ remove("said-us>iran"); }}, NOW, INDIA)), "high from anywhere is on at first");
        Rules.ring(news(line(0, "", "", "")), set, told, NOW + 25 * Rules.HOUR, INDIA);
        check(!told.has("said-us>iran") && told.has("start"), "a thing is forgotten a day after it is gone, but never that there was a first look");

        StringBuilder many = new StringBuilder("{'travel': {'chad': [{'name': 'Chad', 'level': 2, 'staff': '', 'day': '2026-10-01'}]");
        for (String c : List.of("Oman", "Qatar", "Jordan")) many.append(", '").append(c.toLowerCase()).append("': [{'name': '").append(c).append("', 'level': 3, 'staff': '', 'day': '2026-10-01'}, {'name': '").append(c).append("', 'level': 4, 'staff': '', 'day': '2027-01-09', 'seen': '2027-01-10T05:00:00+00:00'}]");
        List<JSONObject> one = Rules.ring(lists(many + "}}"), set, told, NOW, INDIA);
        same("[travel-4]", ids(one), "three travel warnings at once ring once");
        check(one.get(0).getString("title").equals("The US raises its travel warning for 3 countries") && one.get(0).getString("text").startsWith("Now at level 4 of 4: ") && one.get(0).getString("text").contains("Qatar"), "and name the countries: " + one);
        same("[]", ids(Rules.ring(lists(many + "}}"), set, told, NOW, INDIA)), "and not again");

        JSONObject reel = feed(line(0, "", "", ""), "{}", "{}", "{'posted': {'a': {'at': '2027-01-10T05:00:00+00:00', 'zip': '" + zip + "', 'first': 'A reel'}, 'outlook-back-israel-2027-01-02-7': {'at': '2027-01-10T05:00:00+00:00', 'zip': '" + zip + "', 'first': 'B'}}}", "{}", NOW);
        same("[reel-a]", ids(Rules.ring(reel, set, told, NOW, INDIA)), "a new reel, and not the wrong one");
        same("[]", ids(Rules.ring(reel, set, told, NOW, INDIA)), "a reel rings once");

        JSONObject day = Rules.settings(places, json("{'brief': 8}")), quiet = news(line(0, "", "", ""));
        long eight = Rules.time("2027-01-11T02:31:00+00:00"); // 8:01 in India
        same("[]", ids(Rules.ring(quiet, day, told, eight - 2 * Rules.MINUTE, INDIA)), "before eight");
        same("[brief]", ids(Rules.ring(quiet, day, told, eight, INDIA)), "the briefing at eight");
        same("[]", ids(Rules.ring(quiet, day, told, eight + Rules.HOUR, INDIA)), "once a day");
        same("[brief]", ids(Rules.ring(quiet, day, told, eight + Rules.DAY + 5 * Rules.HOUR, INDIA)), "a phone that was off gets it later");
        same("[]", ids(Rules.ring(quiet, day, told, eight + 2 * Rules.DAY + 7 * Rules.HOUR, INDIA)), "but not in the afternoon");
        same("Nothing stood out.", Rules.brief(quiet), "a quiet day");
        same("1 high, 0 medium and 0 low. High: Iran.", Rules.brief(news(line(2, "", "'us>iran': 12", ""), line(1, "", "'us>iran': 31", ""))), "a loud day");
    }

    static void settings() {
        JSONObject s = Rules.settings(places, json("{'all': 99, 'watch': {'IRN': 7, 'IND': 3, 'XXX': 1, 'CUB': -4}, 'brief': 77, 'more': 1}"));
        same("3 -1 true", s.getInt("all") + " " + s.getInt("brief") + " " + s.getBoolean("reels"), "values are brought into their range");
        same("3 0 2", s.getJSONObject("watch").getInt("IRN") + " " + s.getJSONObject("watch").getInt("CUB") + " " + s.getJSONObject("watch").length(), "only countries the app knows");
        same("3 8", Rules.settings(places, new JSONObject()).getInt("all") + " " + Rules.settings(places, new JSONObject()).getInt("brief"), "how it starts");
    }

    static void odd() {
        JSONObject f = Rules.feed(places, new JSONArray(), new JSONObject(), new JSONObject(), new JSONObject(), new JSONObject(), NOW);
        same(0, f.getJSONArray("cards").length(), "empty files");
        same(0, f.getLong("at"), "no reading yet");
        same(0, news("{\"at\": \"2027-01-10T11:00:00+00:00\", \"signals\": {\"force\": {\"status\": \"failed\", \"data\": null}, \"leads\": {\"status\": \"no key\"}}}").getJSONArray("cards").length(), "sources that failed");
        same("the United Kingdom, the West Bank, Iran", String.join(", ", Rules.the("United Kingdom"), Rules.the("The West Bank"), Rules.the("Iran")), "names in a sentence");
    }
}
