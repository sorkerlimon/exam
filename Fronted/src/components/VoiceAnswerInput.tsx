"use client";

import { useEffect, useRef, useState } from "react";

type SpeechRec = {
  lang: string;
  continuous: boolean;
  interimResults: boolean;
  maxAlternatives: number;
  start: () => void;
  stop: () => void;
  abort: () => void;
  onresult: ((ev: SpeechRecEvent) => void) | null;
  onerror: ((ev: { error: string }) => void) | null;
  onend: (() => void) | null;
};

type SpeechRecEvent = {
  resultIndex: number;
  results: ArrayLike<{
    isFinal: boolean;
    0: { transcript: string };
  }>;
};

type SpeechRecCtor = new () => SpeechRec;

function getSpeechRecognition(): SpeechRecCtor | null {
  if (typeof window === "undefined") return null;
  const w = window as Window & {
    SpeechRecognition?: SpeechRecCtor;
    webkitSpeechRecognition?: SpeechRecCtor;
  };
  return w.SpeechRecognition || w.webkitSpeechRecognition || null;
}

type VoiceAnswerInputProps = {
  id: string;
  value: string;
  disabled?: boolean;
  placeholder?: string;
  rows?: number;
  onChange: (value: string) => void;
};

export default function VoiceAnswerInput({
  id,
  value,
  disabled,
  placeholder,
  rows = 3,
  onChange,
}: VoiceAnswerInputProps) {
  const [listening, setListening] = useState(false);
  const [supported, setSupported] = useState(true);
  const [hint, setHint] = useState<string | null>(null);
  const recognitionRef = useRef<SpeechRec | null>(null);
  const baseTextRef = useRef(value);
  const interimRef = useRef("");

  useEffect(() => {
    setSupported(Boolean(getSpeechRecognition()));
  }, []);

  useEffect(() => {
    if (!listening) {
      baseTextRef.current = value;
    }
  }, [value, listening]);

  useEffect(() => {
    return () => {
      recognitionRef.current?.abort();
      recognitionRef.current = null;
    };
  }, []);

  function stopListening() {
    recognitionRef.current?.stop();
    setListening(false);
    interimRef.current = "";
  }

  function startListening() {
    const Ctor = getSpeechRecognition();
    if (!Ctor || disabled) return;

    recognitionRef.current?.abort();
    const rec = new Ctor();
    recognitionRef.current = rec;
    rec.lang = "bn-BD";
    rec.continuous = true;
    rec.interimResults = true;
    rec.maxAlternatives = 1;

    baseTextRef.current = value;
    interimRef.current = "";
    setHint(null);
    setListening(true);

    rec.onresult = (event) => {
      let finalChunk = "";
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i += 1) {
        const piece = event.results[i][0].transcript;
        if (event.results[i].isFinal) {
          finalChunk += piece;
        } else {
          interim += piece;
        }
      }
      if (finalChunk) {
        const prev = baseTextRef.current.trim();
        baseTextRef.current = prev
          ? `${prev} ${finalChunk.trim()}`
          : finalChunk.trim();
        interimRef.current = "";
        onChange(baseTextRef.current);
      } else {
        interimRef.current = interim;
        const preview = [baseTextRef.current, interim].filter(Boolean).join(" ");
        onChange(preview);
      }
    };

    rec.onerror = (ev) => {
      if (ev.error === "not-allowed") {
        setHint("মাইক্রোফোন অনুমতি দাও (browser permission)");
      } else if (ev.error === "no-speech") {
        setHint("কোনো কথা শোনা যায়নি — আবার চেষ্টা করো");
      } else if (ev.error !== "aborted") {
        setHint(`Voice error: ${ev.error}`);
      }
      setListening(false);
    };

    rec.onend = () => {
      setListening(false);
      interimRef.current = "";
      // commit base without leftover interim
      if (baseTextRef.current !== value) {
        onChange(baseTextRef.current);
      }
    };

    try {
      rec.start();
    } catch {
      setHint("Voice start failed — Chrome/Edge এ চেষ্টা করো");
      setListening(false);
    }
  }

  function toggleVoice() {
    if (listening) stopListening();
    else startListening();
  }

  return (
    <div className="relative mt-1.5">
      <textarea
        id={id}
        rows={rows}
        value={value}
        disabled={disabled}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className={`w-full resize-y rounded-xl border bg-white px-3 py-2.5 pr-12 text-sm leading-relaxed text-ink outline-none ring-accent/30 placeholder:text-ink-soft/60 focus:ring-2 disabled:bg-paper-deep ${
          listening ? "border-accent" : "border-line"
        }`}
      />
      <button
        type="button"
        onClick={toggleVoice}
        disabled={disabled || !supported}
        title={
          !supported
            ? "এই ব্রাউজারে voice সাপোর্ট নেই"
            : listening
              ? "থামো"
              : "ভয়েস দিয়ে উত্তর দাও"
        }
        aria-pressed={listening}
        aria-label={listening ? "Stop voice input" : "Start voice input"}
        className={`absolute right-2 top-2 flex h-9 w-9 items-center justify-center rounded-lg border transition ${
          listening
            ? "voice-pulse border-accent bg-accent text-white"
            : "border-line bg-white text-ink-soft hover:border-ink/40 hover:text-ink"
        } disabled:cursor-not-allowed disabled:opacity-40`}
      >
        {listening ? (
          <span className="h-2.5 w-2.5 rounded-sm bg-white" aria-hidden />
        ) : (
          <MicIcon />
        )}
      </button>
      {listening ? (
        <p className="mt-1.5 text-xs font-medium text-accent">
          শুনছি… বাংলায় বলো · থামাতে মাইক চাপো
        </p>
      ) : null}
      {!supported ? (
        <p className="mt-1.5 text-xs text-ink-soft">
          Voice Chrome বা Edge এ কাজ করে (bn-BD)
        </p>
      ) : null}
      {hint ? <p className="mt-1.5 text-xs text-red-700">{hint}</p> : null}
    </div>
  );
}

function MicIcon() {
  return (
    <svg
      width="16"
      height="16"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
    >
      <path d="M12 1a3 3 0 0 0-3 3v8a3 3 0 0 0 6 0V4a3 3 0 0 0-3-3z" />
      <path d="M19 10v2a7 7 0 0 1-14 0v-2" />
      <line x1="12" y1="19" x2="12" y2="23" />
      <line x1="8" y1="23" x2="16" y2="23" />
    </svg>
  );
}
