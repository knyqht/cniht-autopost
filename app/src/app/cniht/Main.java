package app.cniht;

import android.Manifest;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Intent;
import android.graphics.Insets;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.provider.Settings;
import android.view.View;
import android.view.WindowInsets;
import android.webkit.JavascriptInterface;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.util.Map;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONException;
import org.json.JSONObject;

/**
 * The one window. It shows the pages in app/web, which are inside the app; the page itself can load nothing from the internet, and every other address opens in the phone's browser.
 */
public final class Main extends Activity {
    private static final String HOST = "cniht.invalid", START = "https://" + HOST + "/index.html"; // a name that can never exist (RFC 2606)
    private static final int DARK = 0xff0c0d10;
    private static final Map<String, String> TYPES = Map.of("html", "text/html", "js", "text/javascript", "css", "text/css", "ttf", "font/ttf", "txt", "text/plain");
    private final ExecutorService work = Executors.newSingleThreadExecutor();
    private WebView web;
    private boolean ready;
    private volatile boolean visible;
    private String wanted = "";
    /** When the internet comes back while somebody looks, the app goes on by itself. */
    private final ConnectivityManager.NetworkCallback internet = new ConnectivityManager.NetworkCallback() {
        private boolean good;

        @Override
        public void onCapabilitiesChanged(Network n, NetworkCapabilities c) {
            boolean now = c.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
            if (now && !good) refresh(5 * Rules.MINUTE);
            good = now;
        }

        @Override
        public void onLost(Network n) {
            good = false;
        }
    };

    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        Bell.channels(this);
        Check.plan(this);
        wanted = wanted(getIntent());
        show();
    }

    private void show() {
        ready = false;
        web = new WebView(this);
        web.setBackgroundColor(DARK);
        web.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setGeolocationEnabled(false);
        web.setWebViewClient(new Pages());
        web.addJavascriptInterface(new Phone(), "phone");
        android.widget.FrameLayout frame = new android.widget.FrameLayout(this);
        frame.setBackgroundColor(DARK);
        frame.addView(web);
        frame.setOnApplyWindowInsetsListener((v, i) -> { // from Android 15 on, the window lies under the bars
            Insets b = i.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            v.setPadding(b.left, b.top, b.right, b.bottom);
            return i;
        });
        setContentView(frame);
        web.loadUrl(START);
    }

    private static String wanted(Intent i) {
        String code = i == null ? null : i.getStringExtra("code");
        return code != null && code.matches("[A-Z]{3}|reels") ? code : "";
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        wanted = wanted(i);
        if (ready) tell("go", wanted);
    }

    @Override
    protected void onResume() {
        super.onResume();
        visible = true;
        web.onResume();
        if (ready) tell("fresh", "");
        refresh(5 * Rules.MINUTE);
        getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(internet);
    }

    @Override
    protected void onPause() {
        visible = false;
        getSystemService(ConnectivityManager.class).unregisterNetworkCallback(internet);
        web.onPause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        work.shutdown();
        web.destroy();
        super.onDestroy();
    }

    @Override
    @SuppressWarnings("deprecation") // it still works for apps that target Android 15, and on all versions
    public void onBackPressed() {
        web.evaluateJavascript("window.back ? back() : false", r -> {
            if (!"true".equals(r)) moveTaskToBack(true);
        });
    }

    @Override
    public void onRequestPermissionsResult(int id, String[] names, int[] results) {
        if (ready) tell("fresh", "");
    }

    /** Looks at the robot's files unless the last good look is younger than `age`. */
    private void refresh(long age) {
        if (work.isShutdown()) return;
        work.execute(() -> {
            JSONObject meta = new Store(this).object("meta.json");
            long since = System.currentTimeMillis() - meta.optLong("ok");
            if (since >= 0 && since < age && meta.optString("error").isEmpty()) return;
            Sync.look(this, !visible);
            runOnUiThread(() -> tell("fresh", ""));
        });
    }

    /** Calls a function of the page with one text. */
    private void tell(String function, String text) {
        if (!isDestroyed()) web.evaluateJavascript("window." + function + " && " + function + "(" + JSONObject.quote(text).replace("\u2028", " ").replace("\u2029", " ") + ")", null);
    }

    private void open(Intent i) {
        try {
            startActivity(i);
        } catch (ActivityNotFoundException e) {
            tell("say", "No app on this phone can open that.");
        }
    }

    private final class Pages extends WebViewClient {
        @Override
        public WebResourceResponse shouldInterceptRequest(WebView v, WebResourceRequest q) {
            Uri u = q.getUrl();
            String path = u.getPath() == null ? "" : u.getPath().replaceFirst("^/", "");
            if ("https".equals(u.getScheme()) && HOST.equals(u.getHost()) && path.matches("(fonts/)?[\\w-]+\\.(html|js|css|ttf|txt)")) {
                try {
                    InputStream in = getAssets().open(path);
                    return new WebResourceResponse(TYPES.get(path.substring(path.lastIndexOf('.') + 1)), "utf-8", 200, "OK", Map.of("Cache-Control", "no-store", "X-Content-Type-Options", "nosniff"), in);
                } catch (IOException e) {
                    // not in the app: refused below
                }
            }
            return new WebResourceResponse("text/plain", "utf-8", 403, "Forbidden", Map.of(), new ByteArrayInputStream(new byte[0]));
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest q) {
            Uri u = q.getUrl();
            if (q.hasGesture() && !HOST.equals(u.getHost()) && ("https".equals(u.getScheme()) || "http".equals(u.getScheme()))) open(new Intent(Intent.ACTION_VIEW, u).addCategory(Intent.CATEGORY_BROWSABLE));
            return true; // the page never leaves the app's own files
        }

        @Override
        public void onPageFinished(WebView v, String url) {
            ready = true;
            if (!wanted.isEmpty()) tell("go", wanted);
        }

        @Override
        public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) {
            v.destroy(); // Android took the memory: build the page again instead of crashing
            show();
            return true;
        }
    }

    /** What the page may ask of the phone. Android calls these outside the main thread. */
    private final class Phone {
        @JavascriptInterface
        public String read() throws IOException, JSONException {
            Store s = new Store(Main.this);
            JSONObject meta = s.object("meta.json");
            return new JSONObject().put("feed", s.object("feed.json")).put("settings", s.settings()).put("ok", meta.optLong("ok")).put("error", meta.optString("error")).put("bell", Bell.allowed(Main.this)).put("version", version()).toString();
        }

        @JavascriptInterface
        public void save(String settings) throws IOException, JSONException {
            Store s = new Store(Main.this);
            s.save("settings.json", Rules.settings(s.places(), new JSONObject(settings)));
        }

        @JavascriptInterface
        public void refresh() {
            Main.this.refresh(0);
        }

        /** Asks for the right to notify; if Android no longer asks, its settings page opens. */
        @JavascriptInterface
        public void bell() {
            runOnUiThread(() -> {
                boolean asked = getPreferences(MODE_PRIVATE).getBoolean("asked", false);
                if (Build.VERSION.SDK_INT >= 33 && !Bell.allowed(Main.this) && (!asked || shouldShowRequestPermissionRationale(Manifest.permission.POST_NOTIFICATIONS))) {
                    getPreferences(MODE_PRIVATE).edit().putBoolean("asked", true).apply();
                    requestPermissions(new String[] {Manifest.permission.POST_NOTIFICATIONS}, 1);
                } else open(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS).putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
            });
        }

        @JavascriptInterface
        public void battery() {
            runOnUiThread(() -> open(new Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", getPackageName(), null))));
        }

        @JavascriptInterface
        public void reel(String name) {
            work.execute(() -> {
                JSONObject out = new JSONObject();
                try {
                    try {
                        out = Reel.save(Main.this, name);
                    } catch (IOException e) {
                        out.put("error", true);
                    }
                    String text = out.put("name", name).toString();
                    runOnUiThread(() -> tell("saved", text));
                } catch (JSONException e) {
                    throw new IllegalStateException(e);
                }
            });
        }

        /** Opens a saved reel, or offers it to other apps. Only files of this app can be read through the grant. */
        @JavascriptInterface
        public void use(String uri, String type, boolean share) {
            Uri u = Uri.parse(uri);
            if (!"content".equals(u.getScheme()) || !"media".equals(u.getAuthority()) || !type.matches("(video|image)/\\w+")) return;
            Intent i = share ? new Intent(Intent.ACTION_SEND).setType(type).putExtra(Intent.EXTRA_STREAM, u) : new Intent(Intent.ACTION_VIEW).setDataAndType(u, type);
            i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            runOnUiThread(() -> open(share ? Intent.createChooser(i, null) : i));
        }

        @JavascriptInterface
        public void copy(String text) {
            runOnUiThread(() -> getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Cniht", text)));
        }
    }

    private String version() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (android.content.pm.PackageManager.NameNotFoundException e) {
            return "";
        }
    }
}
