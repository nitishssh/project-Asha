from pathlib import Path

OFFLINE_MAIN = (
    Path(__file__).resolve().parents[2]
    / "android"
    / "app"
    / "src"
    / "main"
    / "java"
    / "com"
    / "asha"
    / "voicecopilot"
    / "offline"
)


def test_android_offline_layer_uses_utc_connectivity_and_honest_statuses():
    kt_files = list(OFFLINE_MAIN.glob("*.kt"))
    assert len(kt_files) >= 3

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "SimpleDateFormat" not in combined
    assert "ZoneOffset.UTC" in combined
    assert "ISO_LOCAL_DATE" in combined
    assert "ConnectivityManager" in combined
    assert "NET_CAPABILITY_INTERNET" in combined
    assert "queued_offline" in combined
    assert 'source = "manual"' in combined
