package app.cniht;

import android.content.Context;
import android.util.AtomicFile;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Small files in the app's own folder, which no other app can read. A file that is missing or broken counts as empty. */
final class Store {
    private static Rules.Places places;
    private final Context context;

    Store(Context context) {
        this.context = context.getApplicationContext();
    }

    private AtomicFile file(String name) {
        return new AtomicFile(new File(context.getFilesDir(), name));
    }

    String text(String name) {
        try {
            return new String(file(name).readFully(), StandardCharsets.UTF_8);
        } catch (IOException e) {
            return "";
        }
    }

    JSONObject object(String name) {
        try {
            return new JSONObject(text(name));
        } catch (JSONException e) {
            return new JSONObject();
        }
    }

    JSONArray list(String name) {
        try {
            return new JSONArray(text(name));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    void save(String name, Object what) throws IOException {
        AtomicFile f = file(name);
        FileOutputStream out = f.startWrite();
        try {
            out.write(what.toString().getBytes(StandardCharsets.UTF_8));
            f.finishWrite(out);
        } catch (IOException e) {
            f.failWrite(out);
            throw e;
        }
    }

    String asset(String name) throws IOException {
        try (InputStream in = context.getAssets().open(name)) {
            return new String(Net.all(in, 4_000_000), StandardCharsets.UTF_8);
        }
    }

    Rules.Places places() throws IOException, JSONException {
        synchronized (Store.class) {
            if (places == null) places = new Rules.Places(asset("world.js"));
            return places;
        }
    }

    JSONObject settings() throws IOException, JSONException {
        return Rules.settings(places(), object("settings.json"));
    }
}
