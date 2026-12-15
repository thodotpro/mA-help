package com.maihelp.app;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import androidx.core.content.ContextCompat;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;

/** Starts and stops the background watcher and reports taps on its notifications to the app. */
@CapacitorPlugin(name = "QuestWatcher")
public class QuestWatcherPlugin extends Plugin {

    @Override
    public void load() {
        announceTap(getActivity().getIntent());
    }

    @PluginMethod
    public void start(PluginCall call) {
        String baseUrl = call.getString("baseUrl");
        String token = call.getString("token");
        if (baseUrl == null || token == null) {
            call.reject("baseUrl and token are required");
            return;
        }
        SharedPreferences.Editor prefs = getContext().getSharedPreferences(QuestWatcherService.PREFS, Context.MODE_PRIVATE).edit();
        prefs.putString("baseUrl", baseUrl).putString("token", token).putBoolean("admin", Boolean.TRUE.equals(call.getBoolean("admin", false))).apply();
        ContextCompat.startForegroundService(getContext(), new Intent(getContext(), QuestWatcherService.class));
        call.resolve();
    }

    @PluginMethod
    public void stop(PluginCall call) {
        getContext().getSharedPreferences(QuestWatcherService.PREFS, Context.MODE_PRIVATE).edit().clear().apply();
        getContext().stopService(new Intent(getContext(), QuestWatcherService.class));
        call.resolve();
    }

    @Override
    protected void handleOnResume() {
        QuestWatcherService.appVisible = true;
    }

    @Override
    protected void handleOnPause() {
        QuestWatcherService.appVisible = false;
    }

    @Override
    protected void handleOnNewIntent(Intent intent) {
        announceTap(intent);
    }

    private void announceTap(Intent intent) {
        if (intent == null) return;
        String questId = intent.getStringExtra(QuestWatcherService.EXTRA_QUEST_ID);
        if (questId == null) return;
        intent.removeExtra(QuestWatcherService.EXTRA_QUEST_ID);
        JSObject data = new JSObject();
        data.put("questId", questId);
        notifyListeners("notificationTapped", data, true);
    }
}
