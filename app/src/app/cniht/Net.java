package app.cniht;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.regex.Pattern;

/** Reads from two places only: the robot's public page, and the finished reels on GitHub. It sends nothing but the request itself. */
final class Net {
    static final String HOME = "https://knyqht.github.io/cniht-autopost/";
    private static final Pattern REELS = Pattern.compile("https://(github\\.com/knyqht/cniht-autopost/releases/download/|[a-z0-9-]+\\.githubusercontent\\.com/).*");

    static final class Answer {
        final int code;
        final byte[] body;
        final String tag;

        Answer(int code, byte[] body, String tag) {
            this.code = code;
            this.body = body;
            this.tag = tag;
        }
    }

    private Net() { }

    /** tag: of the copy we have, so that an unchanged file costs nothing (304). tail: only that many bytes from the end, or 0. most: the largest answer we take. */
    static Answer get(String address, String tag, int tail, int most) throws IOException {
        for (int hop = 0; hop < 4; hop++) {
            if (!address.startsWith(HOME) && !REELS.matcher(address).matches()) throw new IOException("not one of our places");
            HttpURLConnection c = (HttpURLConnection) new URL(address).openConnection();
            try {
                c.setInstanceFollowRedirects(false);
                c.setConnectTimeout(15_000);
                c.setReadTimeout(25_000);
                c.setUseCaches(false);
                c.setRequestProperty("User-Agent", "cniht-app");
                if (!tag.isEmpty()) c.setRequestProperty("If-None-Match", tag);
                if (tail > 0) {
                    c.setRequestProperty("Range", "bytes=-" + tail);
                    c.setRequestProperty("Accept-Encoding", "identity");
                }
                int code = c.getResponseCode();
                if (code == 416 && tail > 0) { // the file is shorter than the piece we asked for: take all of it
                    tail = 0;
                    continue;
                }
                if (code >= 301 && code <= 308 && code != 304) {
                    address = new URL(new URL(address), String.valueOf(c.getHeaderField("Location"))).toString();
                    continue;
                }
                if (code != 200 && code != 206) return new Answer(code, new byte[0], "");
                try (InputStream in = c.getInputStream()) {
                    return new Answer(code, all(in, most), c.getHeaderField("ETag") == null ? "" : c.getHeaderField("ETag"));
                }
            } finally {
                c.disconnect();
            }
        }
        throw new IOException("too many detours");
    }

    static byte[] all(InputStream in, int most) throws IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] piece = new byte[16_384];
        for (int n; (n = in.read(piece)) > 0; ) {
            if (out.size() + n > most) throw new IOException("larger than expected");
            out.write(piece, 0, n);
        }
        return out.toByteArray();
    }
}
