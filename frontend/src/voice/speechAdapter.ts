/**
 * Speech recognition behind a replaceable adapter.
 *
 * Today the only implementation is the browser's Web Speech API, whose language
 * support depends on the phone/browser and is NOT guaranteed by a BCP-47 tag.
 * Another engine (on-device or a server) can replace it by implementing
 * `SpeechAdapter`. No raw audio is kept: Web Speech returns text only.
 */
import type { Lang } from "../i18n";

export interface SpeechHandlers {
  onText: (text: string) => void;
  onError: (kind: "denied" | "no-speech" | "unavailable" | "other") => void;
  onEnd: () => void;
}

export interface SpeechAdapter {
  readonly name: string;
  isAvailable(): boolean;
  start(lang: Lang, h: SpeechHandlers): void;
  stop(): void;
  abort(): void;
}

/** Map the UI language to a BCP-47 tag. A tag is a request, not proof of support. */
export function speechLang(lang: Lang): string {
  const map: Record<Lang, string> = {
    en: "en-IN", hi: "hi-IN", mr: "mr-IN", gu: "gu-IN", pa: "pa-IN", bn: "bn-IN", ta: "ta-IN", te: "te-IN", kn: "kn-IN",
  };
  return map[lang];
}

export class WebSpeechAdapter implements SpeechAdapter {
  readonly name = "web-speech";
  private rec: SpeechRecognitionLike | null = null;

  private ctor(): (new () => SpeechRecognitionLike) | undefined {
    return typeof window !== "undefined" ? (window.SpeechRecognition ?? window.webkitSpeechRecognition) : undefined;
  }

  isAvailable(): boolean {
    return !!this.ctor();
  }

  start(lang: Lang, h: SpeechHandlers): void {
    const SR = this.ctor();
    if (!SR) {
      h.onError("unavailable");
      return;
    }
    const rec = new SR();
    this.rec = rec;
    rec.lang = speechLang(lang);
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.continuous = false;
    rec.onresult = (e) => {
      const text = e.results?.[0]?.[0]?.transcript ?? "";
      if (text) h.onText(text);
      else h.onError("no-speech");
    };
    rec.onerror = (ev) => {
      const denied = ev.error === "not-allowed" || ev.error === "service-not-allowed";
      h.onError(denied ? "denied" : ev.error === "no-speech" ? "no-speech" : "other");
    };
    rec.onend = () => h.onEnd();
    try {
      rec.start();
    } catch {
      h.onError("denied");
    }
  }

  stop(): void {
    this.rec?.stop();
  }

  abort(): void {
    this.rec?.abort();
  }
}

export const defaultSpeechAdapter: SpeechAdapter = new WebSpeechAdapter();
