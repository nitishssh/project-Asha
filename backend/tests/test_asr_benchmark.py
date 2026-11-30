import json
import sys
import types
import unicodedata
import wave
from pathlib import Path

import pytest

import backend.evals.benchmark_asr as benchmark_asr
from backend.evals.benchmark_asr import (
    AudioFormatError,
    DryRunTranscriber,
    GcpSttTranscriber,
    TranscriberConfigError,
    WhisperTranscriber,
    best_reference_wer,
    compute_word_wer,
    evaluate_gate,
    load_utterances,
    main as benchmark_main,
    run_benchmark,
    validate_wav_linear16_16k_mono,
)
import backend.evals.score_wispr as score_wispr
from backend.evals.score_wispr import score_utterance
from backend.evals.text_norm import normalise


def _write_wav(
    path: Path,
    *,
    channels: int = 1,
    sampwidth: int = 2,
    framerate: int = 16000,
    frames: bytes = b"\x00\x00" * 160,
) -> Path:
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(sampwidth)
        wf.setframerate(framerate)
        wf.writeframes(frames)
    return path


def test_asr_fixture_has_20_utterances_across_4_categories():
    meta, utterances = load_utterances()
    assert meta["issue"] == 3
    assert meta["wer_gate_percent"] == 15
    assert len(utterances) == 20

    counts: dict[str, int] = {}
    for utt in utterances:
        counts[utt["category"]] = counts.get(utt["category"], 0) + 1
        assert utt["references"]
        assert utt["critical_tokens"]

    assert counts == {
        "names": 5,
        "measurements": 5,
        "medical_terms": 5,
        "code_switch": 5,
    }


def test_compute_word_wer_and_best_reference():
    assert compute_word_wer("BP 140 by 90", "bp 140 by 90!").wer_percent == 0.0
    assert compute_word_wer("BP 140 by 90", "").wer_percent == 100.0
    # 1 substitution out of 4 words => 25%
    assert compute_word_wer("BP 140 by 90", "BP 140 by 80").wer_percent == 25.0

    best = best_reference_wer(
        ["ബിപി 140 ബൈ 90", "BP 140 by 90"],
        "BP 140 by 90",
    )
    assert best.wer_percent == 0.0


def test_validate_wav_accepts_linear16_16k_mono(tmp_path):
    wav_path = _write_wav(tmp_path / "N1.wav")
    info = validate_wav_linear16_16k_mono(wav_path)
    assert info.sample_rate_hz == 16000
    assert info.channels == 1
    assert info.sample_width_bytes == 2


@pytest.mark.parametrize(
    "kwargs,expected_fragment",
    [
        ({"framerate": 44100}, "sample_rate=44100Hz"),
        ({"channels": 2}, "channels=2"),
        ({"sampwidth": 1}, "sample_width=8-bit"),
    ],
)
def test_validate_wav_rejects_non_contract_audio(tmp_path, kwargs, expected_fragment):
    wav_path = _write_wav(tmp_path / "bad.wav", **kwargs)
    with pytest.raises(AudioFormatError, match=expected_fragment):
        validate_wav_linear16_16k_mono(wav_path)


def test_validate_wav_rejects_empty_and_missing(tmp_path):
    with pytest.raises(FileNotFoundError):
        validate_wav_linear16_16k_mono(tmp_path / "missing.wav")
    empty = tmp_path / "empty.wav"
    empty.write_bytes(b"")
    with pytest.raises(AudioFormatError, match="empty"):
        validate_wav_linear16_16k_mono(empty)


def test_evaluate_gate_picks_lowest_passing_engine_or_typed_fallback():
    go_gcp = evaluate_gate({
        "gcp_stt": {"status": "ok", "wer_percent": 10.5},
        "whisper": {"status": "ok", "wer_percent": 18.0},
    })
    assert go_gcp["decision"] == "GO"
    assert go_gcp["recommended_engine"] == "gcp_stt"

    boundary = evaluate_gate({
        "gcp_stt": {"status": "ok", "wer_percent": 15.0},
        "whisper": {"status": "ok", "wer_percent": 14.0},
    })
    assert boundary["decision"] == "GO"
    assert boundary["recommended_engine"] == "whisper"

    fallback = evaluate_gate({
        "gcp_stt": {"status": "ok", "wer_percent": 15.1},
        "whisper": {"status": "ok", "wer_percent": 24.0},
    })
    assert fallback["decision"] == "TYPED_FALLBACK"
    assert fallback["recommended_engine"] is None

    errored = evaluate_gate({
        "gcp_stt": {"status": "error", "wer_percent": 0.0},
        "whisper": {"status": "ok", "wer_percent": 20.0},
    })
    assert errored["decision"] == "TYPED_FALLBACK"


def test_dry_run_benchmark_end_to_end(tmp_path):
    out_file = tmp_path / "asr_dryrun.json"
    rc = benchmark_main(["--dry-run", "--output", str(out_file)])
    assert rc == 0
    report = json.loads(out_file.read_text(encoding="utf-8"))
    assert report["meta"]["utterance_count"] == 20
    assert report["gate"]["decision"] == "GO"
    assert report["engines"]["gcp_stt"]["wer_percent"] == 0.0
    assert report["engines"]["gcp_stt"]["critical_token_accuracy_percent"] == 100.0
    assert report["engines"]["whisper"]["wer_percent"] == 0.0
    assert report["engines"]["whisper"]["critical_token_accuracy_percent"] == 100.0
    assert len(report["engines"]["gcp_stt"]["by_category"]) == 4


def test_whisper_transcriber_with_injected_fn_and_missing_key(tmp_path, monkeypatch):
    wav_path = _write_wav(tmp_path / "N1.wav")
    utt = {"id": "N1", "category": "names", "utterance": "Anitha Kumari", "references": ["Anitha Kumari"]}

    transcriber = WhisperTranscriber(transcribe_fn=lambda p: "Anitha Kumari")
    report = run_benchmark([utt], [transcriber], audio_dir=tmp_path)
    assert report["engines"]["whisper"]["wer_percent"] == 0.0
    assert report["gate"]["decision"] == "GO"

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    live_whisper = WhisperTranscriber(backend="openai")
    with pytest.raises(TranscriberConfigError, match="OPENAI_API_KEY"):
        live_whisper.transcribe(utt, wav_path)


def test_gcp_stt_transcriber_enforces_linear16_config(tmp_path, monkeypatch):
    wav_path = _write_wav(tmp_path / "M2.wav")
    captured: dict[str, object] = {}

    class FakeAudioEncoding:
        LINEAR16 = "LINEAR16"

    class FakeRecognitionConfig:
        AudioEncoding = FakeAudioEncoding

        def __init__(self, **kwargs):
            captured["config"] = kwargs

    class FakeRecognitionAudio:
        def __init__(self, **kwargs):
            captured["audio"] = kwargs

    class FakeClient:
        def recognize(self, *, config, audio, timeout):
            captured["timeout"] = timeout
            alt = types.SimpleNamespace(transcript="BP 140 by 90")
            res = types.SimpleNamespace(alternatives=[alt])
            return types.SimpleNamespace(results=[res])

    fake_speech = types.SimpleNamespace(
        RecognitionConfig=FakeRecognitionConfig,
        RecognitionAudio=FakeRecognitionAudio,
        SpeechClient=FakeClient,
    )
    fake_google = types.ModuleType("google")
    fake_cloud = types.ModuleType("google.cloud")
    fake_cloud.speech = fake_speech
    fake_google.cloud = fake_cloud
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.cloud", fake_cloud)
    monkeypatch.setitem(sys.modules, "google.cloud.speech", fake_speech)
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(tmp_path / "creds.json"))

    transcriber = GcpSttTranscriber()
    result = transcriber.transcribe({"id": "M2"}, wav_path)
    assert result.text == "BP 140 by 90"
    assert captured["config"] == {
        "encoding": "LINEAR16",
        "sample_rate_hertz": 16000,
        "audio_channel_count": 1,
        "language_code": "ml-IN",
        "alternative_language_codes": ["en-IN"],
    }
    assert captured["timeout"] == 15.0


def test_run_benchmark_records_per_utterance_errors_without_crashing(tmp_path):
    _, utterances = load_utterances()
    subset = utterances[:2]
    # Audio files do not exist in tmp_path -> both utterances record error and 100% WER -> TYPED_FALLBACK
    report = run_benchmark(subset, [WhisperTranscriber(backend="openai")], audio_dir=tmp_path)
    assert report["engines"]["whisper"]["status"] == "error"
    assert report["engines"]["whisper"]["failed_utterances"] == 2
    assert report["gate"]["decision"] == "TYPED_FALLBACK"


def test_score_wispr_and_text_norm_unicode_decimals():
    malayalam_nfc = "കുഞ്ഞിന്റെ ഭാരം 2.8 കിലോ"
    malayalam_nfd = unicodedata.normalize("NFD", malayalam_nfc) + "!"
    assert normalise(malayalam_nfd) == malayalam_nfc
    assert normalise("BP 140/90!!   ") == "bp 140 90"
    assert normalise("!!!") == ""

    utt = {
        "category": "measurements",
        "expected": {"field": "weight"},
        "scoring_tokens": ["2.8"],
        "unit_tokens": ["കിലോ", "kg"],
    }
    scores = score_utterance(utt, malayalam_nfd)
    assert scores["weight"] == "pass"
    assert scores["unit"] == "pass"
    assert scores["overall"] == "pass"


def test_gcp_stt_transcriber_error_paths_and_multi_result(tmp_path, monkeypatch):
    with pytest.raises(FileNotFoundError, match="audio file path"):
        GcpSttTranscriber().transcribe({"id": "N1"}, None)

    wav_path = _write_wav(tmp_path / "N1.wav")
    monkeypatch.setitem(sys.modules, "google", None)
    monkeypatch.setitem(sys.modules, "google.cloud", None)
    monkeypatch.setitem(sys.modules, "google.cloud.speech", None)
    with pytest.raises(TranscriberConfigError, match="google-cloud-speech"):
        GcpSttTranscriber().transcribe({"id": "N1"}, wav_path)

    class FakeAudioEncoding:
        LINEAR16 = "LINEAR16"

    class FakeRecognitionConfig:
        AudioEncoding = FakeAudioEncoding

        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeRecognitionAudio:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    fake_speech = types.SimpleNamespace(
        RecognitionConfig=FakeRecognitionConfig,
        RecognitionAudio=FakeRecognitionAudio,
    )
    fake_google = types.ModuleType("google")
    fake_cloud = types.ModuleType("google.cloud")
    fake_cloud.speech = fake_speech
    fake_google.cloud = fake_cloud
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.cloud", fake_cloud)
    monkeypatch.setitem(sys.modules, "google.cloud.speech", fake_speech)

    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    with pytest.raises(TranscriberConfigError, match="GOOGLE_APPLICATION_CREDENTIALS"):
        GcpSttTranscriber().transcribe({"id": "N1"}, wav_path)

    class MultiResultClient:
        def recognize(self, *, config, audio, timeout):
            return types.SimpleNamespace(
                results=[
                    types.SimpleNamespace(alternatives=[types.SimpleNamespace(transcript=" അനിത ")]),
                    types.SimpleNamespace(alternatives=[]),
                    types.SimpleNamespace(alternatives=[types.SimpleNamespace(transcript="കുമാരി")]),
                ]
            )

    fake_speech.SpeechClient = MultiResultClient
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(tmp_path / "creds.json"))
    res = GcpSttTranscriber().transcribe({"id": "N1"}, wav_path)
    assert res.text == "അനിത കുമാരി"


def test_whisper_transcriber_openai_http_local_and_errors(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="Unsupported Whisper backend"):
        WhisperTranscriber(backend="invalid")

    with pytest.raises(FileNotFoundError, match="audio file path"):
        WhisperTranscriber().transcribe({"id": "N1"}, None)

    wav_path = _write_wav(tmp_path / "N1.wav")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-123")
    http_calls: list[dict[str, object]] = []

    def make_httpx(status_exc: Exception | None = None, payload: dict[str, object] | None = None):
        class FakeResp:
            def raise_for_status(self):
                if status_exc is not None:
                    raise status_exc

            def json(self):
                return payload or {"text": " BP 140 by 90 "}

        def fake_post(url, *, headers, data, files, timeout):
            http_calls.append({"url": url, "headers": headers, "data": data, "timeout": timeout})
            return FakeResp()

        return types.SimpleNamespace(post=fake_post)

    monkeypatch.setitem(sys.modules, "httpx", make_httpx())
    res = WhisperTranscriber(backend="openai").transcribe({"id": "N1"}, wav_path)
    assert res.text == "BP 140 by 90"
    assert http_calls[0]["headers"] == {"Authorization": "Bearer sk-test-123"}
    assert http_calls[0]["data"] == {"model": "whisper-1", "language": "ml"}

    monkeypatch.setitem(sys.modules, "httpx", make_httpx(status_exc=RuntimeError("HTTP 502")))
    with pytest.raises(RuntimeError, match="HTTP 502"):
        WhisperTranscriber(backend="openai").transcribe({"id": "N1"}, wav_path)

    monkeypatch.setitem(sys.modules, "whisper", None)
    with pytest.raises(TranscriberConfigError, match="Local whisper package"):
        WhisperTranscriber(backend="local").transcribe({"id": "N1"}, wav_path)

    loaded_models: list[str] = []

    class FakeLocalModel:
        def transcribe(self, path_str, *, language):
            assert language == "ml"
            return {"text": " Anitha Kumari "}

    def fake_load_model(name):
        loaded_models.append(name)
        return FakeLocalModel()

    monkeypatch.setitem(sys.modules, "whisper", types.SimpleNamespace(load_model=fake_load_model))
    local_res = WhisperTranscriber(backend="local", model="whisper-1").transcribe({"id": "N1"}, wav_path)
    assert loaded_models == ["small"]
    assert local_res.text == "Anitha Kumari"


def test_summarize_and_run_benchmark_partial_failure_and_empty_utterances(tmp_path, monkeypatch):
    empty_report = run_benchmark([], [DryRunTranscriber("gcp_stt")])
    assert empty_report["engines"]["gcp_stt"]["status"] == "error"
    assert empty_report["engines"]["gcp_stt"]["error"] == "no utterances evaluated"
    assert empty_report["gate"]["decision"] == "TYPED_FALLBACK"

    _write_wav(tmp_path / "U1.wav")

    class FakeLocalWhisper:
        def transcribe(self, path_str, *, language):
            del path_str, language
            return {"text": "Anitha"}

    monkeypatch.setitem(sys.modules, "whisper", types.SimpleNamespace(load_model=lambda name: FakeLocalWhisper()))
    utterances = [
        {
            "id": "U1",
            "category": "names",
            "utterance": "Anitha Kumari",
            "references": ["Anitha Kumari"],
            "critical_tokens": [["അനിത", "anitha"], ["കുമാരി", "kumari"]],
        },
        {
            "id": "U2",
            "category": "names",
            "utterance": "Lakshmi Nair",
            "references": ["Lakshmi Nair"],
            "critical_tokens": [["ലക്ഷ്മി", "lakshmi"], ["നായർ", "nair"]],
        },
    ]
    report = run_benchmark(
        utterances,
        [WhisperTranscriber(backend="local")],
        audio_dir=tmp_path,
    )
    summary = report["engines"]["whisper"]
    assert summary["status"] == "ok"
    assert summary["failed_utterances"] == 1
    assert summary["critical_token_accuracy_percent"] == 25.0


def test_cli_id_filter_missing_audio_dir_and_default_output(tmp_path, monkeypatch):
    with pytest.raises(SystemExit) as exc_info:
        benchmark_main([])
    assert exc_info.value.code == 2

    assert benchmark_main(["--dry-run", "--id", "X99"]) == 1

    monkeypatch.setattr(benchmark_asr, "RESULTS_DIR", tmp_path)
    rc = benchmark_main(["--dry-run", "--id", "n1", "--engines", "gcp_stt"])
    assert rc == 0
    saved_files = list(tmp_path.glob("asr_*_dryrun.json"))
    assert len(saved_files) == 1
    report = json.loads(saved_files[0].read_text(encoding="utf-8"))
    assert report["meta"]["utterance_count"] == 1
    assert len(report["results"]["gcp_stt"]) == 1
    assert report["results"]["gcp_stt"][0]["id"] == "N1"


def test_validate_wav_raises_on_corrupt_bytes(tmp_path):
    corrupt = tmp_path / "bad.wav"
    corrupt.write_bytes(b"RIFF\x00\x00\x00\x00JUNK")
    with pytest.raises(AudioFormatError, match="Invalid WAV file"):
        validate_wav_linear16_16k_mono(corrupt)


def test_evaluate_gate_exact_boundary():
    at_boundary = {"gcp_stt": {"status": "ok", "wer_percent": 15.0}}
    above_boundary = {"gcp_stt": {"status": "ok", "wer_percent": 20.0}}
    result_pass = evaluate_gate(at_boundary)
    assert result_pass["decision"] == "GO"
    assert result_pass["best_wer_percent"] == 15.0
    result_fail = evaluate_gate(above_boundary)
    assert result_fail["decision"] == "TYPED_FALLBACK"


def test_compute_word_wer_empty_reference_cases():
    result_both_empty = compute_word_wer("", "")
    assert result_both_empty.wer_percent == 0.0
    result_empty_ref_nonempty_hyp = compute_word_wer("", "word")
    assert result_empty_ref_nonempty_hyp.wer_percent == 100.0
    result_best = best_reference_wer([""], "")
    assert result_best.wer_percent == 0.0


def test_whisper_transcriber_missing_httpx_raises_config_error(tmp_path, monkeypatch):
    wav = tmp_path / "sample.wav"
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes(b"\x00\x00" * 160)
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setitem(sys.modules, "httpx", None)
    t = WhisperTranscriber(backend="openai")
    with pytest.raises(TranscriberConfigError, match="httpx"):
        t.transcribe({"id": "N1"}, wav)


# Generated by /gstack-ship coverage audit
def test_cli_live_audio_dir_wiring_and_non_dryrun_report(tmp_path, monkeypatch):
    audio_dir = tmp_path / "audio"
    audio_dir.mkdir()
    _write_wav(audio_dir / "N1.wav")

    utt_file = tmp_path / "utts.json"
    utt_file.write_text(
        json.dumps(
            {
                "meta": {"wer_gate_percent": 15},
                "utterances": [
                    {
                        "id": "N1",
                        "category": "names",
                        "utterance": "അനിത കുമാരി",
                        "references": ["അനിത കുമാരി"],
                        "critical_tokens": [["അനിത", "anitha"]],
                    },
                    {
                        "id": "N2",
                        "category": "names",
                        "utterance": "ലക്ഷ്മി നായർ",
                        "references": ["ലക്ഷ്മി നായർ"],
                        "critical_tokens": [["ലക്ഷ്മി", "lakshmi"]],
                    },
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    class FakeAudioEncoding:
        LINEAR16 = "LINEAR16"

    class FakeRecognitionConfig:
        AudioEncoding = FakeAudioEncoding

        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeRecognitionAudio:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeSpeechClient:
        def recognize(self, *, config, audio, timeout):
            alt = types.SimpleNamespace(transcript="wrong gcp output")
            return types.SimpleNamespace(results=[types.SimpleNamespace(alternatives=[alt])])

    fake_speech = types.SimpleNamespace(
        RecognitionConfig=FakeRecognitionConfig,
        RecognitionAudio=FakeRecognitionAudio,
        SpeechClient=FakeSpeechClient,
    )
    fake_google = types.ModuleType("google")
    fake_cloud = types.ModuleType("google.cloud")
    fake_cloud.speech = fake_speech
    fake_google.cloud = fake_cloud
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.cloud", fake_cloud)
    monkeypatch.setitem(sys.modules, "google.cloud.speech", fake_speech)
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(tmp_path / "gcp.json"))

    loaded_models: list[str] = []

    class FakeLocalWhisper:
        def transcribe(self, path_str, *, language):
            assert language == "ml"
            return {"text": "wrong whisper output"}

    def fake_load_model(name):
        loaded_models.append(name)
        return FakeLocalWhisper()

    monkeypatch.setitem(sys.modules, "whisper", types.SimpleNamespace(load_model=fake_load_model))

    results_dir = tmp_path / "results"
    monkeypatch.setattr(benchmark_asr, "RESULTS_DIR", results_dir)

    rc = benchmark_main(
        [
            "--audio-dir",
            str(audio_dir),
            "--utterances",
            str(utt_file),
            "--engines",
            "gcp_stt",
            "whisper",
            "--whisper-backend",
            "local",
            "--whisper-model",
            "medium",
        ]
    )
    assert rc == 0
    assert loaded_models == ["medium"]

    saved_files = list(results_dir.glob("asr_*.json"))
    assert len(saved_files) == 1
    assert "_dryrun" not in saved_files[0].name

    report = json.loads(saved_files[0].read_text(encoding="utf-8"))
    assert report["meta"]["dry_run"] is False
    assert report["gate"]["decision"] == "TYPED_FALLBACK"
    assert report["engines"]["gcp_stt"]["failed_utterances"] == 1
    assert report["engines"]["whisper"]["failed_utterances"] == 1


# Generated by /gstack-ship coverage audit
def test_cli_dry_run_exits_nonzero_when_gate_fails(tmp_path):
    utt_file = tmp_path / "broken_utts.json"
    utt_file.write_text(
        json.dumps(
            {
                "meta": {"wer_gate_percent": 15},
                "utterances": [
                    {
                        "id": "N1",
                        "category": "names",
                        "utterance": "completely wrong words",
                        "references": ["അനിത കുമാരി"],
                        "critical_tokens": [],
                    }
                ],
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    out_file = tmp_path / "fail_dryrun.json"

    rc = benchmark_main(["--dry-run", "--utterances", str(utt_file), "--output", str(out_file)])
    assert rc == 1
    report = json.loads(out_file.read_text(encoding="utf-8"))
    assert report["gate"]["decision"] == "TYPED_FALLBACK"
    assert report["engines"]["gcp_stt"]["passed_gate"] is False


# Generated by /gstack-ship coverage audit
def test_gcp_stt_instantiates_and_caches_default_speech_client(tmp_path, monkeypatch):
    wav_path = _write_wav(tmp_path / "N1.wav")
    init_count = 0

    class FakeAudioEncoding:
        LINEAR16 = "LINEAR16"

    class FakeRecognitionConfig:
        AudioEncoding = FakeAudioEncoding

        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeRecognitionAudio:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

    class FakeSpeechClient:
        def __init__(self):
            nonlocal init_count
            init_count += 1

        def recognize(self, *, config, audio, timeout):
            alt = types.SimpleNamespace(transcript="അനിത കുമാരി")
            return types.SimpleNamespace(results=[types.SimpleNamespace(alternatives=[alt])])

    fake_speech = types.SimpleNamespace(
        RecognitionConfig=FakeRecognitionConfig,
        RecognitionAudio=FakeRecognitionAudio,
        SpeechClient=FakeSpeechClient,
    )
    fake_google = types.ModuleType("google")
    fake_cloud = types.ModuleType("google.cloud")
    fake_cloud.speech = fake_speech
    fake_google.cloud = fake_cloud
    monkeypatch.setitem(sys.modules, "google", fake_google)
    monkeypatch.setitem(sys.modules, "google.cloud", fake_cloud)
    monkeypatch.setitem(sys.modules, "google.cloud.speech", fake_speech)
    monkeypatch.setenv("GOOGLE_APPLICATION_CREDENTIALS", str(tmp_path / "creds.json"))

    transcriber = GcpSttTranscriber()
    r1 = transcriber.transcribe({"id": "N1"}, wav_path)
    r2 = transcriber.transcribe({"id": "N1"}, wav_path)
    assert init_count == 1
    assert r1.text == "അനിത കുമാരി"
    assert r2.text == "അനിത കുമാരി"


# Generated by /gstack-ship coverage audit
def test_whisper_local_custom_model_and_model_caching(tmp_path, monkeypatch):
    wav_path = _write_wav(tmp_path / "N1.wav")
    loaded_models: list[str] = []

    class FakeLocalModel:
        def transcribe(self, path_str, *, language):
            assert language == "ml"
            return {"text": " ലക്ഷ്മി നായർ "}

    def fake_load_model(name):
        loaded_models.append(name)
        return FakeLocalModel()

    monkeypatch.setitem(sys.modules, "whisper", types.SimpleNamespace(load_model=fake_load_model))

    transcriber = WhisperTranscriber(backend="local", model="medium")
    r1 = transcriber.transcribe({"id": "N1"}, wav_path)
    r2 = transcriber.transcribe({"id": "N1"}, wav_path)
    assert loaded_models == ["medium"]
    assert r1.text == "ലക്ഷ്മി നായർ"
    assert r2.text == "ലക്ഷ്മി നായർ"


# Generated by /gstack-ship coverage audit
def test_score_wispr_dry_run_fixture_with_shared_normalise(tmp_path, monkeypatch):
    monkeypatch.setattr(score_wispr, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(sys, "argv", ["score_wispr.py", "--dry-run"])

    score_wispr.main()

    saved_files = list(tmp_path.glob("wispr_*_dryrun.json"))
    assert len(saved_files) == 1
    payload = json.loads(saved_files[0].read_text(encoding="utf-8"))
    summary = payload["summary"]
    assert summary["total_utterances"] == 20
    assert summary["wer_percent"] == 0.0
    assert summary["failed"] == 0
    assert summary["partial"] == 0
    assert summary["recommendation"] == "INCONCLUSIVE"


def test_wispr_rejects_partial_numbers_unrelated_negation_and_wrong_correction_order():
    fixture = json.loads(score_wispr.UTTERANCES_FILE.read_text(encoding="utf-8"))
    cases = {item["id"]: item for item in fixture["utterances"]}

    assert score_utterance(cases["A1"], "weight 12.8 kg")["weight"] == "fail"
    assert score_utterance(cases["A1"], "weight 2.8kg")["weight"] == "pass"
    reversed_bp = score_utterance(cases["B1"], "90/140 mmHg")
    assert reversed_bp["bp_systolic"] == reversed_bp["bp_diastolic"] == "fail"
    assert score_utterance(cases["A6"], "no bleeding, fever present")["negation"] == "fail"
    assert score_utterance(cases["B7"], "no chest pain, breathlessness present")["negation"] == "fail"
    recorded_bmi = score_utterance(cases["B9"], "68 kg, BMI calculated")
    assert recorded_bmi["weight"] == "pass"
    assert recorded_bmi["negation"] == "fail"
    assert score_utterance(cases["A3"], "3.1 kg, correction, 3.2 kg")["correction"] == "partial"
    assert score_utterance(cases["A3"], "3.2 kg, correction, 3.1 kg")["correction"] == "pass"
    assert score_wispr.compute_wer_summary([])["recommendation"] == "INCONCLUSIVE"
