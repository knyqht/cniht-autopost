package app.cniht;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.net.Uri;
import android.os.Environment;
import android.provider.MediaStore;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;
import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

/** Brings a finished reel to the gallery: fetches its zip, and saves the video or the pictures. No permission is needed for an app's own files. */
final class Reel {
    private static final int MOST = 120_000_000;

    private Reel() { }

    /** {uri, type, files, caption} of the piece with that name in the feed. The page can give a name only, never an address. */
    static JSONObject save(Context context, String name) throws IOException, JSONException {
        JSONArray reels = new Store(context).object("feed.json").getJSONArray("reels");
        String zip = "";
        for (int i = 0; i < reels.length(); i++) if (reels.getJSONObject(i).getString("name").equals(name)) zip = reels.getJSONObject(i).optString("zip");
        if (zip.isEmpty()) throw new IOException("no such reel");
        Net.Answer a = Net.get(zip, "", 0, MOST);
        if (a.code != 200) throw new IOException("answer " + a.code);
        JSONObject out = new JSONObject().put("caption", "");
        int files = 0;
        try (ZipInputStream in = new ZipInputStream(new ByteArrayInputStream(a.body))) {
            for (ZipEntry e; (e = in.getNextEntry()) != null && files < 20; ) {
                String n = e.getName().toLowerCase(Locale.ROOT), type = n.endsWith(".mp4") ? "video/mp4" : n.endsWith(".jpg") || n.endsWith(".jpeg") ? "image/jpeg" : n.endsWith(".png") ? "image/png" : "";
                if (n.endsWith("caption.txt")) out.put("caption", new String(Net.all(in, 20_000), StandardCharsets.UTF_8).trim());
                if (type.isEmpty()) continue;
                files++; // the name inside the zip is not used: it could lead out of the folder
                Uri uri = keep(context, "cniht-" + name.replaceAll("[^\\w-]", "") + (files > 1 ? "-" + files : ""), type, Net.all(in, MOST));
                if (!out.has("uri")) out.put("uri", uri.toString()).put("type", type);
            }
        }
        if (files == 0) throw new IOException("nothing to save");
        return out.put("files", files);
    }

    private static Uri keep(Context context, String name, String type, byte[] what) throws IOException {
        boolean video = type.startsWith("video");
        ContentResolver r = context.getContentResolver();
        ContentValues v = new ContentValues();
        v.put(MediaStore.MediaColumns.DISPLAY_NAME, name);
        v.put(MediaStore.MediaColumns.MIME_TYPE, type);
        v.put(MediaStore.MediaColumns.RELATIVE_PATH, (video ? Environment.DIRECTORY_MOVIES : Environment.DIRECTORY_PICTURES) + "/Cniht");
        v.put(MediaStore.MediaColumns.IS_PENDING, 1);
        Uri uri = r.insert((video ? MediaStore.Video.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY) : MediaStore.Images.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY)), v);
        if (uri == null) throw new IOException("the gallery refused");
        try (OutputStream out = r.openOutputStream(uri)) {
            if (out == null) throw new IOException("the gallery refused");
            out.write(what);
        } catch (IOException e) {
            r.delete(uri, null, null);
            throw e;
        }
        v.clear();
        v.put(MediaStore.MediaColumns.IS_PENDING, 0);
        r.update(uri, v, null, null);
        return uri;
    }
}
