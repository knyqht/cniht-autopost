package app.cniht;

import android.content.Context;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.time.ZoneId;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Locale;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** One look at the robot's files: read what changed, work out the cards, remember them, and ring for what is new. The screen and the background check both use it. */
final class Sync {
    private static final String[][] FILES = {{"data/watch.json", "watch.json"}, {"data/forecasts.json", "forecasts.json"}, {"data/intel_state.json", "state.json"}, {"data/osint/digest/last.json", "digest.json"}};
    private static final int LINE = 12_000; // bytes of one hourly reading, a little more than they have

    private Sync() { }

    /** aloud: false while somebody looks at the screen, which shows the news anyway. */
    static synchronized void look(Context context, boolean aloud) {
        Store store = new Store(context);
        JSONObject meta = store.object("meta.json");
        long now = System.currentTimeMillis();
        try {
            meta.put("tried", now).put("error", "");
            read(store, meta, now);
            meta.put("ok", now);
            JSONObject feed = Rules.feed(store.places(), store.list("runs.json"), store.object("watch.json"), store.object("forecasts.json"), store.object("state.json"), store.object("digest.json"), now);
            store.save("feed.json", feed);
            JSONObject told = store.object("told.json");
            ZoneOffset zone = ZoneId.systemDefault().getRules().getOffset(Instant.ofEpochMilli(now));
            List<JSONObject> news = Rules.ring(feed, store.settings(), told, now, zone);
            store.save("told.json", told); // before it rings: after a crash we would rather miss one than ring every 15 minutes
            if (aloud) Bell.ring(context, news);
        } catch (IOException e) {
            put(meta, "offline");
        } catch (JSONException | RuntimeException e) { // a file that looks different from what we know must not stop the app
            put(meta, "unreadable");
        }
        try {
            store.save("meta.json", meta);
        } catch (IOException e) {
            // a full phone: the next look tries again
        }
    }

    private static void put(JSONObject meta, String error) {
        try {
            meta.put("error", error);
        } catch (JSONException e) {
            throw new IllegalStateException(e);
        }
    }

    private static void read(Store store, JSONObject meta, long now) throws IOException, JSONException {
        JSONObject tags = meta.optJSONObject("tags") == null ? new JSONObject() : meta.getJSONObject("tags");
        JSONArray runs = store.list("runs.json");
        long newest = runs.length() == 0 ? 0 : runs.getJSONObject(runs.length() - 1).getLong("at");
        ZonedDateTime today = Instant.ofEpochMilli(now).atZone(ZoneOffset.UTC), month = today.withDayOfMonth(1).toLocalDate().atStartOfDay(ZoneOffset.UTC);
        int hours = (int) Math.min(Rules.KEPT / Rules.HOUR, Math.max(0, (now - newest) / Rules.HOUR));
        boolean turn = newest < month.toInstant().toEpochMilli() && today.getDayOfMonth() <= 3;
        String path = path(month);
        if (!path.equals(meta.optString("month"))) tags.remove(path);
        Net.Answer a = Net.get(Net.HOME + path, runs.length() == 0 ? "" : tags.optString(path), (hours + 3) * LINE, 9_000_000);
        boolean same = a.code == 304;
        if (!same && a.code != 200 && a.code != 206 && a.code != 404) throw new IOException("answer " + a.code); // 404: the first hour of a month
        if (!same) {
            if (turn) {
                Net.Answer old = Net.get(Net.HOME + path(month.minusMonths(1)), "", (hours + 3) * LINE, 9_000_000);
                runs = Rules.remember(runs, new String(old.body, StandardCharsets.UTF_8), now);
            }
            runs = Rules.remember(runs, new String(a.body, StandardCharsets.UTF_8), now);
            store.save("runs.json", runs);
            tags.put(path, a.tag);
        }
        for (String[] f : FILES) {
            if (same && !f[1].equals("digest.json")) continue; // the robot writes the other files together with the readings
            Net.Answer b = Net.get(Net.HOME + f[0], store.text(f[1]).isEmpty() ? "" : tags.optString(f[0]), 0, 9_000_000);
            if (b.code == 200) {
                store.save(f[1], new JSONObject(new String(b.body, StandardCharsets.UTF_8)));
                tags.put(f[0], b.tag);
            } else if (b.code != 304 && b.code != 404) throw new IOException("answer " + b.code);
        }
        meta.put("tags", tags).put("month", path); // only now: if a file failed, all of them are read again
    }

    private static String path(ZonedDateTime month) {
        return "data/signals/" + DateTimeFormatter.ofPattern("yyyy-MM", Locale.ROOT).format(month) + ".jsonl";
    }
}
