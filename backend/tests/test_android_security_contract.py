from pathlib import Path

ANDROID_ROOT = Path(__file__).resolve().parents[2] / "android"
STORAGE_MAIN = ANDROID_ROOT / "app" / "src" / "main" / "java" / "com" / "asha" / "voicecopilot" / "storage"
GRADLE_FILE = ANDROID_ROOT / "app" / "build.gradle.kts"


def test_android_forbids_encrypted_shared_preferences_and_security_crypto():
    all_files = list(ANDROID_ROOT.rglob("*.kt")) + list(ANDROID_ROOT.rglob("*.kts"))
    assert len(all_files) > 0

    for file_path in all_files:
        content = file_path.read_text(encoding="utf-8")
        assert "EncryptedSharedPreferences" not in content, f"Forbidden EncryptedSharedPreferences in {file_path}"
        assert "MasterKey" not in content, f"Forbidden MasterKey in {file_path}"
        assert "security-crypto" not in content, f"Forbidden security-crypto in {file_path}"


def test_gradle_declares_minsdk_26_room_and_sqlcipher():
    gradle_text = GRADLE_FILE.read_text(encoding="utf-8")
    assert "minSdk = 26" in gradle_text
    assert "net.zetetic:android-database-sqlcipher" in gradle_text
    assert "androidx.room:room-runtime" in gradle_text


def test_storage_module_uses_direct_android_keystore_and_zeroization():
    kt_files = list(STORAGE_MAIN.glob("*.kt"))
    assert len(kt_files) >= 4

    combined = "\n".join(f.read_text(encoding="utf-8") for f in kt_files)
    assert "AndroidKeyStore" in combined
    assert "KeyGenerator" in combined
    assert "KeyStore.SecretKeyEntry" in combined
    assert "KEY_ALGORITHM_AES" in combined
    assert "256" in combined
    assert "SupportFactory" in combined
    assert "noBackupFilesDir" in combined
    assert "fill(0)" in combined
