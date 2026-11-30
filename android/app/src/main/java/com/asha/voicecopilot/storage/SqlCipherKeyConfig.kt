package com.asha.voicecopilot.storage

object SqlCipherKeyConfig {
    const val ANDROID_KEYSTORE_PROVIDER = "AndroidKeyStore"
    const val MASTER_KEY_ALIAS = "asha_sqlcipher_master_aes256"
    const val AES_KEY_SIZE_BITS = 256
    const val PASSPHRASE_BYTE_LENGTH = 32
    const val GCM_IV_BYTE_LENGTH = 12
    const val GCM_TAG_BIT_LENGTH = 128
    const val WRAPPED_KEY_FILENAME = "asha_db_key.enc"
}
