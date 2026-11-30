#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
score_wispr.py — Interactive CLI scorer for Wispr Flow Android dictation evaluation.

Usage:
    # Live evaluation (dictate through Wispr Flow and paste transcription):
    python backend/evals/score_wispr.py

    # Dry-run (auto-scores using perfect expected transcriptions to verify fixture):
    python backend/evals/score_wispr.py --dry-run

    # Score a single utterance by ID:
    python backend/evals/score_wispr.py --id A1

    # Skip to a specific utterance (resume interrupted session):
    python backend/evals/score_wispr.py --start-from B4

Results are saved to: backend/evals/results/wispr_YYYYMMDD_HHMMSS.json
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import List, Optional

try:
    from backend.evals.text_norm import normalise, token_pattern
except ImportError:  # pragma: no cover - direct script execution
    from text_norm import normalise, token_pattern

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------
EVALS_DIR = Path(__file__).parent
UTTERANCES_FILE = EVALS_DIR / "utterances.json"
RESULTS_DIR = EVALS_DIR / "results"

# ---------------------------------------------------------------------------
# ANSI colours (graceful fallback on Windows without ANSI support)
# ---------------------------------------------------------------------------
_USE_COLOR = sys.stdout.isatty() and os.name != "nt" or os.environ.get("FORCE_COLOR")


def _c(code: str, text: str) -> str:
    if _USE_COLOR:
        return f"\033[{code}m{text}\033[0m"
    return text


GREEN  = lambda t: _c("92", t)
RED    = lambda t: _c("91", t)
YELLOW = lambda t: _c("93", t)
CYAN   = lambda t: _c("96", t)
BOLD   = lambda t: _c("1",  t)
DIM    = lambda t: _c("2",  t)

# ---------------------------------------------------------------------------
# Unicode / text normalisation (shared via backend/evals/text_norm.py)
# ---------------------------------------------------------------------------


def token_present(transcription_norm: str, tokens: List[str]) -> bool:
    """Return True if any token (after normalisation) appears in the transcription."""
    return any(re.search(token_pattern(token), transcription_norm) for token in tokens)


# ---------------------------------------------------------------------------
# Scoring logic
# ---------------------------------------------------------------------------

DIMENSIONS = ["weight", "bp_systolic", "bp_diastolic", "unit", "negation", "correction"]

SCORE_PASS    = "pass"
SCORE_PARTIAL = "partial"
SCORE_FAIL    = "fail"
SCORE_NA      = "n/a"


def score_utterance(utt: dict, transcription: str) -> dict:
    """
    Score one utterance across all six dimensions.
    Returns a dict: { dimension: score, ..., "overall": pass|partial|fail }
    """
    t = normalise(transcription)
    scores: dict[str, str] = {}

    exp = utt.get("expected", {})

    # --- WEIGHT -------------------------------------------------------
    weight_tokens  = utt.get("scoring_tokens", []) + utt.get("scoring_tokens_1", [])
    weight_tokens2 = utt.get("scoring_tokens_2", []) if exp.get("field_2") == "current_weight" else []

    if exp.get("field") == "weight" or exp.get("field_1") == "birth_weight":
        primary_ok = token_present(t, weight_tokens) if weight_tokens else None
        secondary_ok = token_present(t, weight_tokens2) if weight_tokens2 else None
        if primary_ok and (secondary_ok is None or secondary_ok):
            scores["weight"] = SCORE_PASS
        elif primary_ok or secondary_ok:
            scores["weight"] = SCORE_PARTIAL
        else:
            scores["weight"] = SCORE_FAIL
    else:
        scores["weight"] = SCORE_NA

    # --- BP_SYSTOLIC --------------------------------------------------
    sys_tokens = utt.get("scoring_tokens_systolic", [])
    if sys_tokens:
        scores["bp_systolic"] = SCORE_PASS if token_present(t, sys_tokens) else SCORE_FAIL
    else:
        scores["bp_systolic"] = SCORE_NA

    # --- BP_DIASTOLIC -------------------------------------------------
    dia_tokens = utt.get("scoring_tokens_diastolic", [])
    if dia_tokens:
        scores["bp_diastolic"] = SCORE_PASS if token_present(t, dia_tokens) else SCORE_FAIL
    else:
        scores["bp_diastolic"] = SCORE_NA

    if scores["bp_systolic"] == scores["bp_diastolic"] == SCORE_PASS:
        systolic = "|".join(token_pattern(token) for token in sys_tokens)
        diastolic = "|".join(token_pattern(token) for token in dia_tokens)
        if not re.search(rf"(?:{systolic}).*?(?:{diastolic})", t):
            scores["bp_systolic"] = scores["bp_diastolic"] = SCORE_FAIL

    # --- UNIT ---------------------------------------------------------
    unit_tokens = utt.get("unit_tokens", [])
    if unit_tokens:
        scores["unit"] = SCORE_PASS if token_present(t, unit_tokens) else SCORE_FAIL
    else:
        scores["unit"] = SCORE_NA

    # --- NEGATION -----------------------------------------------------
    neg_tokens = utt.get("negation_tokens", [])
    expected_negation = exp.get("negation")
    if expected_negation is not None and neg_tokens:
        groups = (
            [utt["scoring_tokens_1"], utt["scoring_tokens_2"]]
            if "scoring_tokens_1" in utt and "scoring_tokens_2" in utt
            else [neg_tokens]
        )
        scores["negation"] = SCORE_PASS if all(token_present(t, group) for group in groups) else SCORE_FAIL
    else:
        scores["negation"] = SCORE_NA

    # --- CORRECTION ---------------------------------------------------
    corr_triggers = utt.get("correction_trigger_tokens", [])
    expected_correction = exp.get("correction")
    if expected_correction is not None and corr_triggers:
        trigger_pattern = "|".join(token_pattern(token) for token in corr_triggers)
        triggers = list(re.finditer(trigger_pattern, t))
        corrected_tokens = utt.get("scoring_tokens", []) or utt.get("scoring_tokens_diastolic", [])
        corrected_found = token_present(t, corrected_tokens)
        if triggers and token_present(t[triggers[-1].end():], corrected_tokens):
            scores["correction"] = SCORE_PASS
        elif triggers or corrected_found:
            scores["correction"] = SCORE_PARTIAL
        else:
            scores["correction"] = SCORE_FAIL
    else:
        scores["correction"] = SCORE_NA

    # --- OVERALL ------------------------------------------------------
    active = [v for v in scores.values() if v != SCORE_NA]
    if not active:
        scores["overall"] = SCORE_NA
    elif all(s == SCORE_PASS for s in active):
        scores["overall"] = SCORE_PASS
    elif SCORE_FAIL in active:
        scores["overall"] = SCORE_FAIL
    else:
        scores["overall"] = SCORE_PARTIAL

    return scores


def compute_wer_summary(results: list[dict]) -> dict:
    """
    Compute the critical-field error rate across all six scoring dimensions.
    A partial match counts as half an error. The legacy wer_percent key is retained.
    """
    total_active = 0
    total_failed = 0
    total_partial = 0

    for r in results:
        s = r.get("scores", {})
        for dim in DIMENSIONS:
            v = s.get(dim, SCORE_NA)
            if v == SCORE_NA:
                continue
            total_active += 1
            if v == SCORE_FAIL:
                total_failed += 1
            elif v == SCORE_PARTIAL:
                total_partial += 1

    if total_active == 0:
        wer = 0.0
    else:
        # Count partial as half-error
        wer = ((total_failed + total_partial * 0.5) / total_active) * 100

    gate = 15.0  # from utterances.json meta
    recommendation = ("GO" if wer <= gate else "NO_GO") if total_active else "INCONCLUSIVE"

    return {
        "total_utterances": len(results),
        "total_active_checks": total_active,
        "failed": total_failed,
        "partial": total_partial,
        "wer_percent": round(wer, 1),
        "gate_percent": gate,
        "recommendation": recommendation,
    }


# ---------------------------------------------------------------------------
# Dry-run: build perfect transcriptions from scoring_tokens
# ---------------------------------------------------------------------------

def build_perfect_transcription(utt: dict) -> str:
    """
    Construct a transcription that should score PASS on all dimensions.
    Used in --dry-run mode to verify the fixture + scorer are consistent.
    """
    parts = []
    exp = utt.get("expected", {})

    # Weight
    for key in ("scoring_tokens", "scoring_tokens_1"):
        toks = utt.get(key, [])
        if toks:
            parts.append(toks[0])
            break

    for key in ("scoring_tokens_2",):
        toks = utt.get(key, [])
        if toks:
            parts.append(toks[0])

    # BP
    for key in ("scoring_tokens_systolic", "scoring_tokens_diastolic"):
        toks = utt.get(key, [])
        if toks:
            parts.append(toks[0])

    # Unit
    unit_toks = utt.get("unit_tokens", [])
    if unit_toks:
        parts.append(unit_toks[0])

    # Negation
    neg_toks = utt.get("negation_tokens", [])
    if neg_toks and exp.get("negation") is not None:
        parts.append(neg_toks[0])

    # Correction trigger + corrected value
    corr_toks = utt.get("correction_trigger_tokens", [])
    if corr_toks and exp.get("correction") is not None:
        parts.append(corr_toks[0])
        # Add corrected value tokens
        for key in ("scoring_tokens", "scoring_tokens_diastolic"):
            toks = utt.get(key, [])
            if toks:
                parts.append(toks[0])
                break

    return " ".join(str(p) for p in parts) if parts else utt.get("utterance_english", "")


# ---------------------------------------------------------------------------
# Formatting helpers
# ---------------------------------------------------------------------------

SCORE_SYMBOL = {
    SCORE_PASS:    "✅",
    SCORE_PARTIAL: "⚠️ ",
    SCORE_FAIL:    "❌",
    SCORE_NA:      "—",
}


def print_score_row(scores: dict):
    print()
    print(BOLD("  Dimension Scores:"))
    for dim in DIMENSIONS:
        s = scores.get(dim, SCORE_NA)
        sym = SCORE_SYMBOL.get(s, "?")
        label = dim.replace("_", " ").upper().ljust(14)
        color_fn = GREEN if s == SCORE_PASS else RED if s == SCORE_FAIL else YELLOW if s == SCORE_PARTIAL else DIM
        print(f"    {sym}  {label} {color_fn(s)}")

    overall = scores.get("overall", SCORE_NA)
    overall_color = GREEN if overall == SCORE_PASS else RED if overall == SCORE_FAIL else YELLOW
    print()
    print(f"  {BOLD('Overall:')} {overall_color(overall.upper())}")


def print_summary(summary: dict, results: list[dict]):
    print()
    print("=" * 60)
    print(BOLD("  EVALUATION SUMMARY"))
    print("=" * 60)
    print(f"  Utterances scored  : {summary['total_utterances']} / 20")
    print(f"  Active checks      : {summary['total_active_checks']}")
    print(f"  Failed             : {RED(str(summary['failed']))}")
    print(f"  Partial            : {YELLOW(str(summary['partial']))}")
    wer_color = GREEN if summary["wer_percent"] <= summary["gate_percent"] else RED
    print(f"  Critical-field error: {wer_color(str(summary['wer_percent']) + '%')} (gate: {summary['gate_percent']}%)")
    print()

    rec = summary["recommendation"]
    if rec == "INCONCLUSIVE":
        print("  Inconclusive. A complete live run is required for a recommendation.")
    elif rec == "GO":
        print(f"  {GREEN('✅ GO')} — Wispr Flow meets the critical-field error gate. Proceed with voice-first demo.")
    else:
        print(f"  {RED('❌ NO_GO')} — Critical-field error exceeds {summary['gate_percent']}%.")
        print(f"  {YELLOW('→')} Fall back to typed-input mode; use GCP STT/Whisper backend ASR (issue #3).")
    print("=" * 60)


# ---------------------------------------------------------------------------
# Main evaluation loop
# ---------------------------------------------------------------------------

def run_evaluation(
    utterances: list[dict],
    dry_run: bool = False,
    start_from: Optional[str] = None,
) -> list[dict]:
    results: list[dict] = []
    started = start_from is None

    for utt in utterances:
        uid = utt["id"]

        if not started:
            if uid == start_from:
                started = True
            else:
                print(DIM(f"  Skipping {uid} (before --start-from {start_from})"))
                continue

        print()
        print("─" * 60)
        print(f"  {BOLD(f'[{uid}]')}  Category: {CYAN(utt['category'].upper())}  "
              f"Difficulty: {utt['difficulty']}")
        print()
        print(f"  {BOLD('Read aloud:')}  {utt['utterance']}")
        if utt.get("utterance_romanised") and utt["utterance_romanised"] != utt["utterance"]:
            print(f"  {DIM('(Romanised):  ' + utt['utterance_romanised'])}")
        print(f"  {DIM('English:      ' + utt['utterance_english'])}")
        print()
        print(f"  {BOLD('Expected field:')} {utt['expected']}")
        print()

        if dry_run:
            transcription = build_perfect_transcription(utt)
            print(f"  {DIM('[DRY-RUN] Simulated transcription:')} {transcription}")
        else:
            print(f"  {YELLOW('→ Activate Wispr Flow Bubble and dictate the utterance above.')}")
            print(f"  {YELLOW('→ Paste the transcription here, then press Enter:')}")
            try:
                transcription = input("  > ").strip()
            except (KeyboardInterrupt, EOFError):
                print(f"\n{YELLOW('  Interrupted. Saving partial results...')}")
                break

        scores = score_utterance(utt, transcription)
        print_score_row(scores)

        results.append({
            "id": uid,
            "category": utt["category"],
            "difficulty": utt["difficulty"],
            "utterance": utt["utterance"],
            "utterance_english": utt["utterance_english"],
            "transcription": transcription,
            "scores": scores,
        })

    return results


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------

def save_results(results: list[dict], summary: dict, dry_run: bool, output: Path | None = None) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    suffix = "_dryrun" if dry_run else ""
    out_path = output or RESULTS_DIR / f"wispr_{timestamp}{suffix}.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "meta": {
            "timestamp": datetime.now().isoformat(),
            "dry_run": dry_run,
            "evaluator": "score_wispr.py v1.0",
        },
        "summary": summary,
        "results": results,
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    return out_path


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(encoding='utf-8', errors='replace')
    parser = argparse.ArgumentParser(
        description="Interactive Wispr Flow dictation scorer for ASHA Voice Copilot evaluation"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Auto-score using perfect expected transcriptions (verifies fixture integrity)",
    )
    parser.add_argument(
        "--id",
        metavar="ID",
        help="Score only one utterance (e.g. A1, B3)",
    )
    parser.add_argument(
        "--start-from",
        metavar="ID",
        help="Resume from a specific utterance ID (skip earlier ones)",
    )
    parser.add_argument("--output", type=Path, help="Destination JSON file.")
    args = parser.parse_args()

    # Load fixtures
    with open(UTTERANCES_FILE, encoding="utf-8") as f:
        data = json.load(f)
    utterances: list[dict] = data["utterances"]

    fixture_count = len(utterances)

    # Filter by --id
    if args.id:
        utterances = [u for u in utterances if u["id"] == args.id.upper()]
        if not utterances:
            print(RED(f"No utterance with id='{args.id}' found."))
            sys.exit(1)

    print()
    print(BOLD("=" * 56))
    print(BOLD("   ASHA Voice Copilot -- Wispr Flow Evaluation Scorer"))
    print(BOLD("=" * 56))
    if args.dry_run:
        print(YELLOW("  DRY-RUN MODE: scoring perfect transcriptions to verify fixture integrity"))
    print(f"  Utterances to score: {len(utterances)}")
    print(f"  Critical-field error gate: {data['meta']['wer_gate_percent']}%  (critical fields only)")
    print()

    if not args.dry_run and not args.id:
        print(CYAN("  Instructions:"))
        print("  1. Install Wispr Flow on your Android device and enable the Flow Bubble.")
        print("  2. Open any text field (e.g. Google Keep or the ASHA app observation field).")
        print("  3. For each utterance, read it aloud, activate the bubble, dictate,")
        print("     then copy the transcription and paste it here.")
        print()
        input(YELLOW("  Press Enter to begin... "))

    results = run_evaluation(
        utterances,
        dry_run=args.dry_run,
        start_from=args.start_from,
    )

    summary = compute_wer_summary(results)
    if args.dry_run or len(results) != fixture_count:
        summary["recommendation"] = "INCONCLUSIVE"
    print_summary(summary, results)

    out_path = save_results(results, summary, dry_run=args.dry_run, output=args.output)
    print()
    print(f"  {GREEN('Results saved:')} {out_path}")
    print()

    if args.dry_run:
        # Fail the script if dry-run doesn't score 100% — fixture is broken
        if summary["total_active_checks"] == 0 or summary["wer_percent"] > 0:
            print(RED("  ❌ DRY-RUN FAILED: fixture or scorer has bugs — fix before live eval."))
            sys.exit(1)
        else:
            print(GREEN("  ✅ DRY-RUN PASSED: fixture and scorer are consistent."))


if __name__ == "__main__":
    main()
