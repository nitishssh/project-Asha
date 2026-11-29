export const WER_THRESHOLD = 0.15;

export interface AsrModeInput {
  wer: number;
  forceTypedFallback: boolean;
  isOffline: boolean;
  speechSupported: boolean;
}

export interface AsrModeResolution {
  mode: "voice" | "typed_fallback";
  reason: string;
}

export function resolveCaptureMode({
  wer,
  forceTypedFallback,
  isOffline,
  speechSupported,
}: AsrModeInput): AsrModeResolution {
  if (isOffline) {
    return {
      mode: "typed_fallback",
      reason: "Offline mode active — cloud ASR unavailable.",
    };
  }
  if (forceTypedFallback) {
    return {
      mode: "typed_fallback",
      reason: "Typed fallback triggered for demo (WER > 15% simulation).",
    };
  }
  if (wer > WER_THRESHOLD) {
    return {
      mode: "typed_fallback",
      reason: `Measured WER ${(wer * 100).toFixed(1)}% exceeds 15% gate.`,
    };
  }
  if (!speechSupported) {
    return {
      mode: "typed_fallback",
      reason: "Browser SpeechRecognition unsupported — using typed fallback.",
    };
  }
  return {
    mode: "voice",
    reason: `ASR WER ${(wer * 100).toFixed(1)}% within 15% gate.`,
  };
}

export interface TimeoutRecoveryResult<T extends Record<string, string>> {
  mode: "typed_fallback";
  preservedFields: T;
  notice: string;
}

export function recoverFromAsrTimeout<T extends Record<string, string>>(
  inProgressFields: T
): TimeoutRecoveryResult<T> {
  return {
    mode: "typed_fallback",
    preservedFields: { ...inProgressFields },
    notice:
      "ASR timed out (15s limit) — switched to typed fallback; in-progress visit fields preserved.",
  };
}
