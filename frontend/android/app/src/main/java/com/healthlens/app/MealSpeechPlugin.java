package com.healthlens.app;

import android.Manifest;
import android.content.Intent;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.speech.RecognitionListener;
import android.speech.RecognizerIntent;
import android.speech.SpeechRecognizer;
import com.getcapacitor.JSObject;
import com.getcapacitor.PermissionState;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import com.getcapacitor.annotation.Permission;
import com.getcapacitor.annotation.PermissionCallback;
import java.util.ArrayList;

@CapacitorPlugin(
    name = "MealSpeech",
    permissions = { @Permission(strings = { Manifest.permission.RECORD_AUDIO }, alias = "microphone") }
)
public class MealSpeechPlugin extends Plugin implements RecognitionListener {

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final StringBuilder committed = new StringBuilder();
    private SpeechRecognizer recognizer;
    private Intent listenIntent;
    private boolean listening = false;
    private boolean stopping = false;
    private int session = 0;
    private String latest = "";

    @PluginMethod
    public void available(PluginCall call) {
        JSObject result = new JSObject();
        result.put("available", SpeechRecognizer.isRecognitionAvailable(getContext()));
        call.resolve(result);
    }

    @PluginMethod
    public void start(PluginCall call) {
        if (getPermissionState("microphone") != PermissionState.GRANTED) {
            requestPermissionForAlias("microphone", call, "startAfterPermission");
            return;
        }
        begin(call);
    }

    @PermissionCallback
    private void startAfterPermission(PluginCall call) {
        if (getPermissionState("microphone") != PermissionState.GRANTED) {
            call.reject("denied");
            return;
        }
        begin(call);
    }

    @PluginMethod
    public void stop(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            stopping = true;
            listening = false;
            session += 1;
            if (recognizer != null) {
                recognizer.stopListening();
            }
            emit("end");
            call.resolve();
        });
    }

    @PluginMethod
    public void cancel(PluginCall call) {
        getActivity().runOnUiThread(() -> {
            stopping = true;
            listening = false;
            session += 1;
            committed.setLength(0);
            latest = "";
            if (recognizer != null) {
                recognizer.cancel();
            }
            call.resolve();
        });
    }

    @Override
    protected void handleOnDestroy() {
        stopping = true;
        listening = false;
        session += 1;
        if (recognizer != null) {
            recognizer.destroy();
            recognizer = null;
        }
    }

    private void begin(PluginCall call) {
        String language = call.getString("language", "en-IN");
        getActivity().runOnUiThread(() -> {
            if (!SpeechRecognizer.isRecognitionAvailable(getContext())) {
                call.reject("unsupported");
                return;
            }
            stopping = false;
            listening = true;
            session += 1;
            committed.setLength(0);
            latest = "";
            if (recognizer == null) {
                recognizer = SpeechRecognizer.createSpeechRecognizer(getContext());
                recognizer.setRecognitionListener(this);
            }
            listenIntent = new Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH);
            listenIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM);
            listenIntent.putExtra(RecognizerIntent.EXTRA_LANGUAGE, language);
            listenIntent.putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true);
            listenIntent.putExtra(RecognizerIntent.EXTRA_MAX_RESULTS, 1);
            try {
                recognizer.startListening(listenIntent);
                call.resolve();
            } catch (Exception exception) {
                listening = false;
                call.reject("recognition");
            }
        });
    }

    private void scheduleRestart() {
        int token = session;
        handler.postDelayed(() -> {
            if (token != session || !listening || stopping || recognizer == null || listenIntent == null) {
                return;
            }
            try {
                recognizer.startListening(listenIntent);
            } catch (Exception exception) {
                listening = false;
                notifyError("recognition");
            }
        }, 250);
    }

    private String transcript() {
        String prefix = committed.toString().trim();
        String partial = latest == null ? "" : latest.trim();
        if (prefix.isEmpty()) return partial;
        if (partial.isEmpty()) return prefix;
        return prefix + " " + partial;
    }

    private void emit(String event) {
        JSObject data = new JSObject();
        data.put("text", transcript());
        notifyListeners(event, data);
    }

    private void notifyError(String code) {
        JSObject data = new JSObject();
        data.put("code", code);
        notifyListeners("error", data);
    }

    @Override
    public void onReadyForSpeech(Bundle bundle) {}

    @Override
    public void onBeginningOfSpeech() {}

    @Override
    public void onRmsChanged(float rms) {
        JSObject data = new JSObject();
        data.put("level", Math.max(0d, Math.min(1d, (rms + 2d) / 12d)));
        notifyListeners("level", data);
    }

    @Override
    public void onBufferReceived(byte[] bytes) {}

    @Override
    public void onEndOfSpeech() {}

    @Override
    public void onError(int error) {
        if (stopping || !listening) {
            return;
        }
        if (error == SpeechRecognizer.ERROR_NO_MATCH || error == SpeechRecognizer.ERROR_SPEECH_TIMEOUT) {
            scheduleRestart();
            return;
        }
        if (error == SpeechRecognizer.ERROR_RECOGNIZER_BUSY || error == SpeechRecognizer.ERROR_CLIENT) {
            scheduleRestart();
            return;
        }
        listening = false;
        if (error == SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS) {
            notifyError("denied");
            return;
        }
        notifyError("recognition");
    }

    @Override
    public void onResults(Bundle bundle) {
        ArrayList<String> matches = bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        if (matches != null && !matches.isEmpty() && matches.get(0) != null && !matches.get(0).trim().isEmpty()) {
            if (committed.length() > 0) committed.append(' ');
            committed.append(matches.get(0).trim());
            latest = "";
            emit("partial");
        }
        if (listening && !stopping) {
            scheduleRestart();
        }
    }

    @Override
    public void onPartialResults(Bundle bundle) {
        ArrayList<String> matches = bundle.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION);
        if (matches == null || matches.isEmpty() || matches.get(0) == null) return;
        latest = matches.get(0);
        emit("partial");
    }

    @Override
    public void onEvent(int eventType, Bundle bundle) {}
}
