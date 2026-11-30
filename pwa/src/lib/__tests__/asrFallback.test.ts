import { describe, expect, it } from "vitest";
import { recoverFromAsrTimeout, resolveCaptureMode, WER_THRESHOLD } from "../asrFallback";

describe("PWA ASR WER > 15% Gate & Timeout Recovery", () => {
  it("selects voice mode when WER <= 0.15 and speech is supported", () => {
    expect(WER_THRESHOLD).toBe(0.15);
    const res = resolveCaptureMode({
      wer: 0.12,
      forceTypedFallback: false,
      isOffline: false,
      speechSupported: true,
    });
    expect(res.mode).toBe("voice");
  });

  it("switches to typed_fallback when WER > 0.15 or demo override is enabled", () => {
    const highWer = resolveCaptureMode({
      wer: 0.18,
      forceTypedFallback: false,
      isOffline: false,
      speechSupported: true,
    });
    expect(highWer.mode).toBe("typed_fallback");

    const forced = resolveCaptureMode({
      wer: 0.05,
      forceTypedFallback: true,
      isOffline: false,
      speechSupported: true,
    });
    expect(forced.mode).toBe("typed_fallback");
  });

  it("recoverFromAsrTimeout switches to typed_fallback while preserving in-progress fields", () => {
    const inProgress = { weight: "2.8", feeding_difficulty: "absent" };
    const recovered = recoverFromAsrTimeout(inProgress);
    expect(recovered.mode).toBe("typed_fallback");
    expect(recovered.preservedFields).toEqual(inProgress);
    expect(recovered.notice).toMatch(/preserved/i);
  });
});
