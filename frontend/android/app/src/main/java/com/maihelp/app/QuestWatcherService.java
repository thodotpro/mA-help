package com.maihelp.app;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import androidx.core.app.NotificationCompat;
import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashSet;
import java.util.Set;
import org.json.JSONArray;
import org.json.JSONObject;

/**
 * Keeps asking the backend for new quests while the app is in the background, because Android
 * freezes the web view there. Runs as a foreground service (with a small permanent notification)
 * and shows a notification for every new quest. For production this is replaced by push (FCM/APNs).
 */
public class QuestWatcherService extends Service {
    static final String PREFS = "quest_watcher";
    static final String CHANNEL_WATCH = "watcher";
    static final String CHANNEL_QUESTS = "quests";
    static final String EXTRA_QUEST_ID = "questId";
    private static final int WATCH_ID = 1;
    private static final long POLL_MS = 3000;

    /** Set by the plugin: no system notification while the app is on screen (it shows its own banner). */
    static volatile boolean appVisible = true;

    private Thread worker;
    private volatile boolean running;

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        createChannels();
        Notification watching = new NotificationCompat.Builder(this, CHANNEL_WATCH)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle("mAIhelp")
            .setContentText("Watching for new quests")
            .setOngoing(true)
            .setPriority(NotificationCompat.PRIORITY_MIN)
            .build();
        if (Build.VERSION.SDK_INT >= 29) {
            startForeground(WATCH_ID, watching, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC);
        } else {
            startForeground(WATCH_ID, watching);
        }
        if (worker == null || !worker.isAlive()) {
            running = true;
            worker = new Thread(this::loop, "quest-watcher");
            worker.start();
        }
        return START_STICKY;
    }

    private void loop() {
        Set<String> known = null; // null until the first answer: nothing old is announced
        while (running) {
            SharedPreferences prefs = getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String base = prefs.getString("baseUrl", null);
            String token = prefs.getString("token", null);
            boolean admin = prefs.getBoolean("admin", false);
            if (base == null || token == null) {
                stopSelf();
                return;
            }
            try {
                HttpURLConnection connection = (HttpURLConnection) new URL(base + "/v1/quests").openConnection();
                connection.setConnectTimeout(4000);
                connection.setReadTimeout(8000);
                connection.setRequestProperty("Authorization", "Bearer " + token);
                int status = connection.getResponseCode();
                if (status == 401) { // the sign-in ended
                    prefs.edit().clear().apply();
                    stopSelf();
                    return;
                }
                if (status == 200) {
                    JSONArray quests = read(connection).getJSONArray("quests");
                    Set<String> now = new HashSet<>();
                    for (int i = 0; i < quests.length(); i++) {
                        JSONObject quest = quests.getJSONObject(i);
                        String id = quest.getString("id");
                        now.add(id);
                        boolean isNew = known != null && !known.contains(id);
                        boolean relevant = !admin || "ESCALATED".equals(quest.optString("status"));
                        if (isNew && relevant && !appVisible) announce(quest, admin);
                    }
                    known = now;
                }
                connection.disconnect();
            } catch (Exception ignored) {
                // Offline or the backend restarts: try again at the next round.
            }
            try {
                Thread.sleep(POLL_MS);
            } catch (InterruptedException e) {
                return;
            }
        }
    }

    private JSONObject read(HttpURLConnection connection) throws Exception {
        StringBuilder text = new StringBuilder();
        try (BufferedReader reader = new BufferedReader(new InputStreamReader(connection.getInputStream()))) {
            String line;
            while ((line = reader.readLine()) != null) text.append(line);
        }
        return new JSONObject(text.toString());
    }

    private void announce(JSONObject quest, boolean admin) {
        String id = quest.optString("id");
        String title = quest.isNull("quest_title") ? quest.optString("raw_error") : quest.optString("quest_title");
        String place = quest.isNull("location_hint") ? "" : " · " + quest.optString("location_hint");
        Intent open = new Intent(this, MainActivity.class)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP | Intent.FLAG_ACTIVITY_CLEAR_TOP)
            .putExtra(EXTRA_QUEST_ID, id);
        int notificationId = id.hashCode() & 0x7fffffff;
        PendingIntent pending = PendingIntent.getActivity(
            this, notificationId, open, PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        Notification notification = new NotificationCompat.Builder(this, CHANNEL_QUESTS)
            .setSmallIcon(android.R.drawable.ic_dialog_info)
            .setContentTitle(admin ? "A quest needs your decision" : "New quest for you")
            .setContentText(title + place)
            .setStyle(new NotificationCompat.BigTextStyle().bigText(title + place))
            .setAutoCancel(true)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setContentIntent(pending)
            .build();
        NotificationManager manager = getSystemService(NotificationManager.class);
        try {
            manager.notify(notificationId, notification);
        } catch (SecurityException ignored) {
            // Notification permission not granted.
        }
    }

    private void createChannels() {
        if (Build.VERSION.SDK_INT < 26) return;
        NotificationManager manager = getSystemService(NotificationManager.class);
        manager.createNotificationChannel(new NotificationChannel(CHANNEL_WATCH, "Background check", NotificationManager.IMPORTANCE_MIN));
        manager.createNotificationChannel(new NotificationChannel(CHANNEL_QUESTS, "New quests", NotificationManager.IMPORTANCE_HIGH));
    }

    @Override
    public void onDestroy() {
        running = false;
        if (worker != null) worker.interrupt();
        super.onDestroy();
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }
}
