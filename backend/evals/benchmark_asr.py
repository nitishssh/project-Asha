#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
benchmark_asr.py — Pre-hackathon ASR benchmark for Issue #3.

Evaluates Google Cloud Speech-to-Text (GCP STT) and Whisper on 20 synthetic
Malayalam-English clinical utterances (5 names, 5 measurements, 5 medical
terms, 5 code-switch phrases) against the 15% WER go/no-go gate.

Usage:
    # Verify fixture, WER math, and gate logic without audio or API keys:
    python backend/evals/benchmark_asr.py --dry-run

    # Run against recorded 16kHz mono LINEAR16 WAV files (<id>.wav in audio_dir):
    python backend/evals/benchmark_asr.py --audio-dir backend/evals/audio

    # Run only one engine:
    python backend/evals/benchmark_asr.py --audio-dir backend/evals/audio --engines gcp_stt
"""

from __future__ import annotations

import argparse
import re
import io
import json
import os
import sys
import time
import wave
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Protocol

try:
    from backend.evals.text_norm import normalise, token_pattern
except ImportError:  # pragma: no cover - direct script execution
    from text_norm import normalise, token_pattern

EVALS_DIR = Path(__file__).parent
DEFAULT_UTTERANCES_FILE = EVALS_DIR / "asr_utterances.json"
RESULTS_DIR = EVALS_DIR / "results"

REQUIRED_ENCODING = "LINEAR16"
REQUIRED_SAMPLE_RATE_HZ = 16000
REQUIRED_CHANNELS = 1
REQUIRED_SAMPLE_WIDTH_BYTES = 2  # 16-bit PCM
DEFAULT_WER_GATE_PERCENT = 15.0
DEFAULT_REQUEST_TIMEOUT_SEC = 15.0


class AudioFormatError(ValueError):
    """Raised when an audio file violates the LINEAR16 16kHz mono WAV contract."""


class TranscriberConfigError(RuntimeError):
    """Raised when an ASR engine lacks required packages or credentials."""


@dataclass(frozen=True)
class AudioInfo:
    """Validated metadata for a WAV file matching the PRD audio contract."""

    path: Path
    sample_rate_hz: int
    channels: int
    sample_width_bytes: int
    duration_sec: float


@dataclass(frozen=True)
class WerMetrics:
    """Word Error Rate breakdown for a single utterance."""

    edits: int
    ref_words: int
    wer_percent: float
    matched_reference: str


@dataclass(frozen=True)
class TranscriptionResult:
    """Output from a single ASR engine call."""

    text: str
    latency_ms: float


class Transcriber(Protocol):
    """Common interface for ASR benchmark engines."""

    name: str

    def transcribe(self, utt: dict[str, Any], audio_path: Path | None) -> TranscriptionResult:
        ...


def validate_wav_linear16_16k_mono(audio_path: Path) -> AudioInfo:
    """Validate that audio_path is an uncompressed 16-bit mono 16kHz PCM WAV file."""
    if not audio_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_path}")
    if audio_path.stat().st_size == 0:
        raise AudioFormatError(f"Audio file is empty: {audio_path}")

    try:
        with wave.open(str(audio_path), "rb") as wf:
            comptype = wf.getcomptype()
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            framerate = wf.getframerate()
            nframes = wf.getnframes()
    except wave.Error as exc:
        raise AudioFormatError(f"Invalid WAV file {audio_path}: {exc}") from exc

    problems: list[str] = []
    if comptype != "NONE":
        problems.append(f"compression={comptype} (expected NONE / LINEAR16)")
    if sampwidth != REQUIRED_SAMPLE_WIDTH_BYTES:
        problems.append(f"sample_width={sampwidth * 8}-bit (expected 16-bit LINEAR16)")
    if framerate != REQUIRED_SAMPLE_RATE_HZ:
        problems.append(f"sample_rate={framerate}Hz (expected {REQUIRED_SAMPLE_RATE_HZ}Hz)")
    if channels != REQUIRED_CHANNELS:
        problems.append(f"channels={channels} (expected {REQUIRED_CHANNELS} mono)")

    if problems:
        raise AudioFormatError(
            f"{audio_path.name} violates PRD audio contract (LINEAR16, 16000 Hz, mono): "
            + "; ".join(problems)
        )

    duration = round(nframes / float(framerate), 3) if framerate else 0.0
    return AudioInfo(
        path=audio_path,
        sample_rate_hz=framerate,
        channels=channels,
        sample_width_bytes=sampwidth,
        duration_sec=duration,
    )


def _word_edit_distance(ref_words: list[str], hyp_words: list[str]) -> int:
    """Compute Levenshtein edit distance between two word token sequences."""
    n, m = len(ref_words), len(hyp_words)
    if n == 0:
        return m
    if m == 0:
        return n

    prev = list(range(m + 1))
    for i in range(1, n + 1):
        curr = [i] + [0] * m
        rw = ref_words[i - 1]
        for j in range(1, m + 1):
            cost = 0 if rw == hyp_words[j - 1] else 1
            curr[j] = min(
                prev[j] + 1,      # deletion
                curr[j - 1] + 1,  # insertion
                prev[j - 1] + cost,  # substitution
            )
        prev = curr
    return prev[m]


def compute_word_wer(reference: str, hypothesis: str) -> WerMetrics:
    """Compute normalized word-level WER percentage between reference and hypothesis."""
    ref_words = normalise(reference).split()
    hyp_words = normalise(hypothesis).split()

    if not ref_words:
        wer = 0.0 if not hyp_words else 100.0
        return WerMetrics(edits=len(hyp_words), ref_words=0, wer_percent=wer, matched_reference=reference)

    edits = _word_edit_distance(ref_words, hyp_words)
    wer = round((edits / len(ref_words)) * 100.0, 2)
    return WerMetrics(
        edits=edits,
        ref_words=len(ref_words),
        wer_percent=wer,
        matched_reference=reference,
    )


def best_reference_wer(references: list[str], hypothesis: str) -> WerMetrics:
    """Score hypothesis against acceptable reference variants and return the lowest WER."""
    if not references:
        return compute_word_wer("", hypothesis)
    candidates = [compute_word_wer(ref, hypothesis) for ref in references]
    return min(candidates, key=lambda m: (m.wer_percent, m.edits))


class DryRunTranscriber:
    """Simulated ASR engine for --dry-run fixture and pipeline verification."""

    def __init__(self, name: str) -> None:
        self.name = name

    def transcribe(self, utt: dict[str, Any], audio_path: Path | None) -> TranscriptionResult:
        del audio_path
        return TranscriptionResult(text=utt["utterance"], latency_ms=0.0)


class GcpSttTranscriber:
    """Google Cloud Speech-to-Text recognizer configured for Malayalam + English."""

    name = "gcp_stt"

    def __init__(
        self,
        client: Any | None = None,
        language_code: str = "ml-IN",
        alternative_language_codes: list[str] | None = None,
        timeout_sec: float = DEFAULT_REQUEST_TIMEOUT_SEC,
    ) -> None:
        self._client = client
        self.language_code = language_code
        self.alternative_language_codes = alternative_language_codes or ["en-IN"]
        self.timeout_sec = timeout_sec

    def _get_client_and_types(self) -> tuple[Any, Any]:
        try:
            from google.cloud import speech  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TranscriberConfigError(
                "google-cloud-speech is not installed. Run: python -m pip install -r backend/requirements.txt"
            ) from exc

        if self._client is None:
            if not os.environ.get("GOOGLE_APPLICATION_CREDENTIALS"):
                raise TranscriberConfigError(
                    "GOOGLE_APPLICATION_CREDENTIALS is not set for GCP STT."
                )
            self._client = speech.SpeechClient()
        return self._client, speech

    def transcribe(self, utt: dict[str, Any], audio_path: Path | None) -> TranscriptionResult:
        del utt
        if audio_path is None:
            raise FileNotFoundError("GCP STT requires an audio file path (--audio-dir).")
        validate_wav_linear16_16k_mono(audio_path)

        client, speech = self._get_client_and_types()
        config = speech.RecognitionConfig(
            encoding=speech.RecognitionConfig.AudioEncoding.LINEAR16,
            sample_rate_hertz=REQUIRED_SAMPLE_RATE_HZ,
            audio_channel_count=REQUIRED_CHANNELS,
            language_code=self.language_code,
            alternative_language_codes=self.alternative_language_codes,
        )
        audio = speech.RecognitionAudio(content=audio_path.read_bytes())

        t0 = time.perf_counter()
        response = client.recognize(config=config, audio=audio, timeout=self.timeout_sec)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)

        parts = [
            result.alternatives[0].transcript.strip()
            for result in getattr(response, "results", [])
            if getattr(result, "alternatives", None)
        ]
        return TranscriptionResult(text=" ".join(p for p in parts if p), latency_ms=latency_ms)


class WhisperTranscriber:
    """Whisper recognizer supporting OpenAI API or local openai-whisper package."""

    name = "whisper"

    def __init__(
        self,
        backend: str = "openai",
        model: str = "whisper-1",
        language: str = "ml",
        timeout_sec: float = DEFAULT_REQUEST_TIMEOUT_SEC,
        transcribe_fn: Callable[[Path], str] | None = None,
    ) -> None:
        if backend not in ("openai", "local"):
            raise ValueError(f"Unsupported Whisper backend: {backend}")
        self.backend = backend
        self.model = model
        self.language = language
        self.timeout_sec = timeout_sec
        self._transcribe_fn = transcribe_fn
        self._local_model: Any | None = None

    def _transcribe_openai(self, audio_path: Path) -> str:
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise TranscriberConfigError("OPENAI_API_KEY is not set for Whisper API backend.")
        try:
            import httpx
        except ImportError as exc:
            raise TranscriberConfigError(
                "httpx is required for OpenAI Whisper API calls."
            ) from exc

        with audio_path.open("rb") as fh:
            resp = httpx.post(
                "https://api.openai.com/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {api_key}"},
                data={"model": self.model, "language": self.language},
                files={"file": (audio_path.name, fh, "audio/wav")},
                timeout=self.timeout_sec,
            )
        resp.raise_for_status()
        return str(resp.json().get("text", "")).strip()

    def _transcribe_local(self, audio_path: Path) -> str:
        try:
            import whisper  # type: ignore[import-not-found]
        except ImportError as exc:
            raise TranscriberConfigError(
                "Local whisper package is not installed. Install openai-whisper or use --whisper-backend openai."
            ) from exc
        if self._local_model is None:
            model_name = "small" if self.model == "whisper-1" else self.model
            self._local_model = whisper.load_model(model_name)
        result = self._local_model.transcribe(str(audio_path), language=self.language)
        return str(result.get("text", "")).strip()

    def transcribe(self, utt: dict[str, Any], audio_path: Path | None) -> TranscriptionResult:
        del utt
        if audio_path is None:
            raise FileNotFoundError("Whisper requires an audio file path (--audio-dir).")
        validate_wav_linear16_16k_mono(audio_path)

        t0 = time.perf_counter()
        if self._transcribe_fn is not None:
            text = self._transcribe_fn(audio_path)
        elif self.backend == "openai":
            text = self._transcribe_openai(audio_path)
        else:
            text = self._transcribe_local(audio_path)
        latency_ms = round((time.perf_counter() - t0) * 1000.0, 1)
        return TranscriptionResult(text=text.strip(), latency_ms=latency_ms)


def evaluate_gate(
    engine_summaries: dict[str, dict[str, Any]],
    gate_percent: float = DEFAULT_WER_GATE_PERCENT,
) -> dict[str, Any]:
    """
    Apply Issue #3 WER gate: if WER > 15% on both engines, recommend TYPED_FALLBACK.
    If at least one engine scores <= 15% WER, recommend GO with the lowest-WER engine.
    """
    passing: list[tuple[str, float]] = []
    for name, summary in engine_summaries.items():
        if summary.get("status") == "ok" and float(summary["wer_percent"]) <= gate_percent:
            passing.append((name, float(summary["wer_percent"])))

    if passing:
        best_engine, best_wer = min(passing, key=lambda item: item[1])
        return {
            "gate_percent": gate_percent,
            "decision": "GO",
            "recommended_engine": best_engine,
            "best_wer_percent": best_wer,
            "reason": (
                f"{best_engine} achieved {best_wer}% WER (<= {gate_percent}% gate). "
                "Proceed with voice-first capture using this engine."
            ),
        }

    return {
        "gate_percent": gate_percent,
        "decision": "TYPED_FALLBACK",
        "recommended_engine": None,
        "best_wer_percent": None,
        "reason": (
            f"All evaluated engines exceeded {gate_percent}% WER or failed. "
            "Start in typed-fallback mode and demonstrate voice as a stretch goal."
        ),
    }


def _summarize_engine(
    records: list[dict[str, Any]],
    gate_percent: float,
) -> dict[str, Any]:
    """Aggregate utterance-level WER, per-category WER, and critical token hits."""
    if not records:
        return {"status": "error", "error": "no utterances evaluated", "wer_percent": 100.0}

    errors = [r["error"] for r in records if r.get("error")]
    total_edits = sum(r["edits"] for r in records)
    total_ref_words = sum(r["ref_words"] for r in records)
    overall_wer = round((total_edits / total_ref_words) * 100.0, 2) if total_ref_words else 0.0

    by_category: dict[str, dict[str, Any]] = {}
    for rec in records:
        cat = rec["category"]
        bucket = by_category.setdefault(cat, {"utterances": 0, "edits": 0, "ref_words": 0})
        bucket["utterances"] += 1
        bucket["edits"] += rec["edits"]
        bucket["ref_words"] += rec["ref_words"]

    for cat, bucket in by_category.items():
        rw = bucket["ref_words"]
        bucket["wer_percent"] = round((bucket["edits"] / rw) * 100.0, 2) if rw else 0.0

    crit_hits = sum(r["critical_hits"] for r in records)
    crit_total = sum(r["critical_total"] for r in records)
    latencies = [r["latency_ms"] for r in records if r.get("latency_ms") is not None]
    avg_latency = round(sum(latencies) / len(latencies), 1) if latencies else 0.0

    return {
        "status": "error" if len(errors) == len(records) else "ok",
        "utterances_evaluated": len(records),
        "failed_utterances": len(errors),
        "total_edits": total_edits,
        "total_ref_words": total_ref_words,
        "wer_percent": overall_wer,
        "passed_gate": overall_wer <= gate_percent and len(errors) < len(records),
        "critical_token_accuracy_percent": round((crit_hits / crit_total) * 100.0, 1) if crit_total else 100.0,
        "avg_latency_ms": avg_latency,
        "by_category": by_category,
    }


def load_utterances(path: Path = DEFAULT_UTTERANCES_FILE) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Load and return (meta, utterances) from the benchmark JSON fixture."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["meta"], payload["utterances"]


def _count_critical_hits(utt: dict[str, Any], hypothesis: str) -> tuple[int, int]:
    """Count critical concept matches; each item may be a token or list of acceptable variants."""
    tokens = utt.get("critical_tokens", [])
    if not tokens:
        return 0, 0
    hyp_norm = normalise(hypothesis)
    hits = 0
    for item in tokens:
        variants = item if isinstance(item, list) else [item]
        if any(re.search(token_pattern(str(v)), hyp_norm) for v in variants):
            hits += 1
    return hits, len(tokens)


def run_benchmark(
    utterances: list[dict[str, Any]],
    transcribers: list[Transcriber],
    audio_dir: Path | None = None,
    gate_percent: float = DEFAULT_WER_GATE_PERCENT,
) -> dict[str, Any]:
    """Run all provided ASR transcribers over utterances and evaluate the WER gate."""
    per_engine_results: dict[str, list[dict[str, Any]]] = {}
    engine_summaries: dict[str, dict[str, Any]] = {}

    for engine in transcribers:
        records: list[dict[str, Any]] = []
        for utt in utterances:
            uid = utt["id"]
            audio_path = (audio_dir / f"{uid}.wav") if audio_dir is not None else None
            refs = utt.get("references") or [utt["utterance"]]
            try:
                res = engine.transcribe(utt, audio_path)
                metrics = best_reference_wer(refs, res.text)
                crit_hits, crit_total = _count_critical_hits(utt, res.text)
                records.append({
                    "id": uid,
                    "category": utt["category"],
                    "hypothesis": res.text,
                    "matched_reference": metrics.matched_reference,
                    "edits": metrics.edits,
                    "ref_words": metrics.ref_words,
                    "wer_percent": metrics.wer_percent,
                    "critical_hits": crit_hits,
                    "critical_total": crit_total,
                    "latency_ms": res.latency_ms,
                    "error": None,
                })
            except Exception as exc:  # noqa: BLE001 - capture per-utterance failures in report
                ref_words = len(normalise(refs[0]).split())
                records.append({
                    "id": uid,
                    "category": utt["category"],
                    "hypothesis": "",
                    "matched_reference": refs[0],
                    "edits": ref_words,
                    "ref_words": ref_words,
                    "wer_percent": 100.0,
                    "critical_hits": 0,
                    "critical_total": len(utt.get("critical_tokens", [])),
                    "latency_ms": None,
                    "error": str(exc),
                })
        per_engine_results[engine.name] = records
        engine_summaries[engine.name] = _summarize_engine(records, gate_percent)

    gate = evaluate_gate(engine_summaries, gate_percent=gate_percent)
    return {
        "meta": {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "issue": 3,
            "utterance_count": len(utterances),
            "wer_gate_percent": gate_percent,
            "audio_contract": {
                "encoding": REQUIRED_ENCODING,
                "sample_rate_hz": REQUIRED_SAMPLE_RATE_HZ,
                "channels": REQUIRED_CHANNELS,
            },
        },
        "gate": gate,
        "engines": engine_summaries,
        "results": per_engine_results,
    }


def save_benchmark_report(report: dict[str, Any], dry_run: bool, output: Path | None = None) -> Path:
    """Persist benchmark JSON report and return its path."""
    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        return output

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    suffix = "_dryrun" if dry_run else ""
    out_path = RESULTS_DIR / f"asr_{ts}{suffix}.json"
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return out_path


def _ensure_utf8_stdio() -> None:
    for stream_name in ("stdout", "stderr"):
        stream = getattr(sys, stream_name)
        enc = getattr(stream, "encoding", None)
        buf = getattr(stream, "buffer", None)
        if enc and enc.lower() not in ("utf-8", "utf8") and buf is not None:
            setattr(sys, stream_name, io.TextIOWrapper(buf, encoding="utf-8", errors="replace"))


def main(argv: list[str] | None = None) -> int:
    _ensure_utf8_stdio()
    parser = argparse.ArgumentParser(
        description="Benchmark GCP STT and Whisper on 20 Malayalam clinical utterances (Issue #3)."
    )
    parser.add_argument("--dry-run", action="store_true", help="Simulate both engines without audio or API keys.")
    parser.add_argument(
        "--engines",
        nargs="+",
        choices=["gcp_stt", "whisper"],
        default=["gcp_stt", "whisper"],
        help="Engines to benchmark (default: gcp_stt whisper).",
    )
    parser.add_argument("--audio-dir", type=Path, default=None, help="Directory with <id>.wav (16kHz mono LINEAR16).")
    parser.add_argument("--whisper-backend", choices=["openai", "local"], default="openai")
    parser.add_argument("--whisper-model", default="whisper-1")
    parser.add_argument("--utterances", type=Path, default=DEFAULT_UTTERANCES_FILE)
    parser.add_argument("--id", metavar="ID", help="Evaluate only a single utterance ID (e.g. N1, M2).")
    parser.add_argument("--output", type=Path, default=None, help="Optional explicit JSON output path.")
    args = parser.parse_args(argv)

    if not args.dry_run and args.audio_dir is None:
        parser.error("--audio-dir is required unless --dry-run is set.")

    meta, utterances = load_utterances(args.utterances)
    gate_percent = float(meta.get("wer_gate_percent", DEFAULT_WER_GATE_PERCENT))

    if args.id:
        target = args.id.upper()
        utterances = [u for u in utterances if u["id"].upper() == target]
        if not utterances:
            print(f"No utterance with id={args.id!r} found.", file=sys.stderr)
            return 1

    if args.dry_run:
        transcribers: list[Transcriber] = [DryRunTranscriber(name) for name in args.engines]
    else:
        transcribers = []
        for name in args.engines:
            if name == "gcp_stt":
                transcribers.append(GcpSttTranscriber())
            else:
                transcribers.append(
                    WhisperTranscriber(backend=args.whisper_backend, model=args.whisper_model)
                )

    report = run_benchmark(
        utterances=utterances,
        transcribers=transcribers,
        audio_dir=args.audio_dir,
        gate_percent=gate_percent,
    )
    report["meta"]["dry_run"] = args.dry_run
    out_path = save_benchmark_report(report, dry_run=args.dry_run, output=args.output)

    print(f"ASR Benchmark ({'DRY-RUN' if args.dry_run else 'LIVE'}) — {len(utterances)} utterances")
    for name, summary in report["engines"].items():
        print(
            f"  {name:8s}: WER={summary['wer_percent']}% | "
            f"critical_tokens={summary['critical_token_accuracy_percent']}% | "
            f"gate={'PASS' if summary['passed_gate'] else 'FAIL'}"
        )
    if args.dry_run or args.id:
        print("Fixture or single-utterance check only. Run the full live benchmark for an ASR decision.")
    else:
        print(f"Gate decision: {report['gate']['decision']} — {report['gate']['reason']}")
    print(f"Results saved: {out_path}")

    if args.dry_run and report["gate"]["decision"] != "GO":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
