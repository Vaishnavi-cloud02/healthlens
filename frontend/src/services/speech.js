import { Capacitor, registerPlugin } from "@capacitor/core";

const MealSpeech = registerPlugin("MealSpeech");

function nativeSpeech() {
  return Capacitor.isNativePlatform() && Capacitor.getPlatform() === "android";
}

export function speechSupport() {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  return {
    recognition: nativeSpeech() || Boolean(Recognition),
    microphone: nativeSpeech() || Boolean(navigator.mediaDevices?.getUserMedia),
  };
}

function listenNative({ lang, onPartial, onLevel, onError, onEnd }) {
  let stopped = false;
  let ended = false;
  const handles = [];

  function finish() {
    if (ended) return;
    ended = true;
    onEnd?.();
  }

  async function removeListeners() {
    await Promise.all(handles.splice(0).map((handle) => handle.remove()));
  }

  (async () => {
    try {
      const availability = await MealSpeech.available();
      if (stopped) return;
      if (!availability?.available) {
        onError?.("unsupported");
        finish();
        return;
      }
      handles.push(await MealSpeech.addListener("partial", (event) => onPartial?.(event.text || "")));
      handles.push(await MealSpeech.addListener("level", (event) => onLevel?.(Number(event.level) || 0)));
      handles.push(await MealSpeech.addListener("error", (event) => onError?.(event.code || "recognition")));
      handles.push(await MealSpeech.addListener("end", () => {
        if (stopped) return;
        stopped = true;
        removeListeners();
        finish();
      }));
      if (stopped) {
        await removeListeners();
        return;
      }
      await MealSpeech.start({ language: lang || "en-IN" });
    } catch (error) {
      const message = String(error?.message || error || "");
      onError?.(message.includes("denied") ? "denied" : "microphone");
      finish();
    }
  })();

  return {
    stop() {
      if (stopped) return;
      stopped = true;
      MealSpeech.stop().finally(() => {
        removeListeners();
        finish();
      });
    },
    cancel() {
      if (stopped) return;
      stopped = true;
      MealSpeech.cancel().finally(() => {
        removeListeners();
        finish();
      });
    },
  };
}

export function listen({ lang, onPartial, onLevel, onError, onEnd }) {
  if (nativeSpeech()) return listenNative({ lang, onPartial, onLevel, onError, onEnd });
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!Recognition || !navigator.mediaDevices?.getUserMedia) {
    onError?.("unsupported");
    return { stop() {}, cancel() {} };
  }
  let recognition = null;
  let stream = null;
  let audio = null;
  let timer = null;
  let stopped = false;
  let ended = false;

  function finish() {
    if (ended) return;
    ended = true;
    onEnd?.();
  }

  function cleanup(abort) {
    if (stopped) return;
    stopped = true;
    window.clearInterval(timer);
    if (recognition) {
      recognition.onresult = null;
      recognition.onend = null;
      if (abort) recognition.abort();
      else recognition.stop();
    }
    stream?.getTracks().forEach((track) => track.stop());
    audio?.close().catch(() => {});
    finish();
  }

  function onHide() {
    if (document.visibilityState === "hidden") cleanup(false);
  }
  document.addEventListener("visibilitychange", onHide);

  navigator.mediaDevices.getUserMedia({ audio: true }).then((nextStream) => {
    if (stopped) {
      nextStream.getTracks().forEach((track) => track.stop());
      return;
    }
    stream = nextStream;
    const context = new AudioContext();
    audio = context;
    const source = context.createMediaStreamSource(stream);
    const analyser = context.createAnalyser();
    analyser.fftSize = 256;
    source.connect(analyser);
    const data = new Uint8Array(analyser.fftSize);
    timer = window.setInterval(() => {
      analyser.getByteTimeDomainData(data);
      let sum = 0;
      for (const value of data) {
        const centered = (value - 128) / 128;
        sum += centered * centered;
      }
      onLevel?.(Math.min(1, Math.sqrt(sum / data.length) * 4));
    }, 90);
    recognition = new Recognition();
    recognition.lang = lang || "en-IN";
    recognition.interimResults = true;
    recognition.continuous = true;
    recognition.onresult = (event) => {
      let text = "";
      for (let index = 0; index < event.results.length; index += 1) {
        text += `${event.results[index][0].transcript} `;
      }
      onPartial?.(text.trim());
    };
    recognition.onerror = (event) => {
      if (event.error === "not-allowed" || event.error === "service-not-allowed") onError?.("denied");
      else if (event.error !== "aborted" && event.error !== "no-speech") onError?.("recognition");
    };
    recognition.onend = () => {
      if (!stopped) cleanup(false);
    };
    recognition.start();
  }).catch((error) => {
    document.removeEventListener("visibilitychange", onHide);
    const denied = error?.name === "NotAllowedError" || error?.name === "PermissionDeniedError";
    onError?.(denied ? "denied" : "microphone");
    finish();
  });

  return {
    stop() {
      document.removeEventListener("visibilitychange", onHide);
      cleanup(false);
    },
    cancel() {
      document.removeEventListener("visibilitychange", onHide);
      cleanup(true);
    },
  };
}
