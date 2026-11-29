import json
import os
from pathlib import Path

WER_THRESHOLD = 0.15
DEFAULT_BENCHMARK_PATH = Path(__file__).resolve().parents[1] / "fixtures" / "asr_wer_benchmark.json"


def compute_wer(reference: str, hypothesis: str) -> float:
    """Compute word-level Levenshtein Word Error Rate: (S + D + I) / N."""
    ref_words = reference.strip().lower().split()
    hyp_words = hypothesis.strip().lower().split()
    if not ref_words:
        return 0.0 if not hyp_words else 1.0

    rows = len(ref_words) + 1
    cols = len(hyp_words) + 1
    dp = [[0] * cols for _ in range(rows)]
    for i in range(rows):
        dp[i][0] = i
    for j in range(cols):
        dp[0][j] = j

    for i in range(1, rows):
        for j in range(1, cols):
            cost = 0 if ref_words[i - 1] == hyp_words[j - 1] else 1
            dp[i][j] = min(
                dp[i - 1][j] + 1,      # deletion
                dp[i][j - 1] + 1,      # insertion
                dp[i - 1][j - 1] + cost,  # substitution
            )

    return round(dp[-1][-1] / len(ref_words), 4)


def evaluate_asr_gate(
    samples: list[dict] | None = None,
    wer_override: float | None = None,
) -> dict:
    if samples is None:
        raw = json.loads(DEFAULT_BENCHMARK_PATH.read_text(encoding="utf-8"))
        samples = raw.get("utterances", [])

    category_counts: dict[str, int] = {}
    wers: list[float] = []
    for item in samples:
        cat = item.get("category", "unknown")
        category_counts[cat] = category_counts.get(cat, 0) + 1
        wers.append(compute_wer(item.get("reference", ""), item.get("sample_hypothesis", "")))

    measured_wer = round(sum(wers) / len(wers), 4) if wers else 0.0
    effective_wer = round(wer_override, 4) if wer_override is not None else measured_wer

    force_typed = os.getenv("ASHA_FORCE_TYPED_FALLBACK", "").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    if force_typed:
        mode = "typed_fallback"
        reason = "ASHA_FORCE_TYPED_FALLBACK is enabled (demo-triggered typed fallback)."
    elif effective_wer > WER_THRESHOLD:
        mode = "typed_fallback"
        reason = f"Measured WER {effective_wer:.2%} exceeds {WER_THRESHOLD:.0%} threshold."
    else:
        mode = "voice"
        reason = f"Measured WER {effective_wer:.2%} is within {WER_THRESHOLD:.0%} threshold."

    return {
        "wer": effective_wer,
        "threshold": WER_THRESHOLD,
        "sample_count": len(samples),
        "category_counts": category_counts,
        "force_typed_fallback": force_typed,
        "mode": mode,
        "reason": reason,
    }
