package app.cniht;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import java.util.List;
import org.json.JSONObject;

/** The notifications. Android's own settings can make each kind silent. */
final class Bell {
    private static final int MOST = 5;

    private Bell() { }

    static void channels(Context context) {
        NotificationManager m = context.getSystemService(NotificationManager.class);
        String[][] all = {{"high", "High"}, {"medium", "Medium"}, {"low", "Low"}, {"reels", "New reels"}, {"brief", "Morning briefing"}};
        for (String[] c : all) m.createNotificationChannel(new NotificationChannel(c[0], c[1], c[0].equals("high") ? NotificationManager.IMPORTANCE_HIGH : c[0].equals("low") ? NotificationManager.IMPORTANCE_LOW : NotificationManager.IMPORTANCE_DEFAULT));
    }

    static boolean allowed(Context context) {
        return context.getSystemService(NotificationManager.class).areNotificationsEnabled();
    }

    static void ring(Context context, List<JSONObject> news) {
        if (!allowed(context)) return;
        channels(context);
        int shown = 0, left = 0;
        for (JSONObject n : news) {
            if (n.optString("channel").equals("brief") || shown < MOST) {
                show(context, n.optString("id"), n.optString("channel"), n.optString("title"), n.optString("text"), n.optString("code"));
                shown++;
            } else left++;
        }
        if (left > 0) show(context, "more", "low", left + (left == 1 ? " more change" : " more changes"), "Open Cniht to see them.", "");
    }

    private static void show(Context context, String id, String channel, String title, String text, String code) {
        Intent open = new Intent(context, Main.class).setAction("app.cniht.OPEN." + id).putExtra("code", code).setFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP);
        Notification n = new Notification.Builder(context, channel).setSmallIcon(R.drawable.mark).setColor(0xffda7756).setContentTitle(title).setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text))
            .setSubText(channel.equals("high") ? "High" : channel.equals("medium") ? "Medium" : channel.equals("low") ? "Low" : null).setAutoCancel(true).setShowWhen(true)
            .setContentIntent(PendingIntent.getActivity(context, 0, open, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT)).build();
        context.getSystemService(NotificationManager.class).notify(id, 1, n);
    }
}
