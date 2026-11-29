package com.asha.voicecopilot.storage

import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import java.io.File
import java.security.KeyStore
import java.security.SecureRandom
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

/**
 * Manages the SQLCipher database passphrase using a hardware-backed AES-256 key
 * stored directly in AndroidKeyStore as a KeyStore.SecretKeyEntry.
 */
class AndroidKeyStoreKeyManager(
    private val keyAlias: String = SqlCipherKeyConfig.MASTER_KEY_ALIAS
) {

    fun getOrCreateWrappingKey(): SecretKey {
        val keyStore = KeyStore.getInstance(SqlCipherKeyConfig.ANDROID_KEYSTORE_PROVIDER).apply {
            load(null)
        }
        val existingEntry = keyStore.getEntry(keyAlias, null) as? KeyStore.SecretKeyEntry
        if (existingEntry != null) {
            return existingEntry.secretKey
        }

        val keyGenerator = KeyGenerator.getInstance(
            KeyProperties.KEY_ALGORITHM_AES,
            SqlCipherKeyConfig.ANDROID_KEYSTORE_PROVIDER
        )
        val spec = KeyGenParameterSpec.Builder(
            keyAlias,
            KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT
        )
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
            .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
            .setKeySize(SqlCipherKeyConfig.AES_KEY_SIZE_BITS)
            .build()

        keyGenerator.init(spec)
        return keyGenerator.generateKey()
    }

    @Synchronized
    fun getOrCreateDatabasePassphrase(noBackupDir: File): ByteArray {
        val wrappingKey = getOrCreateWrappingKey()
        val wrappedFile = File(noBackupDir, SqlCipherKeyConfig.WRAPPED_KEY_FILENAME)

        if (wrappedFile.exists()) {
            val wrappedBytes = wrappedFile.readBytes()
            return KeyWrappingCipher.unwrap(wrappedBytes, wrappingKey)
        }

        val passphrase = ByteArray(SqlCipherKeyConfig.PASSPHRASE_BYTE_LENGTH)
        SecureRandom().nextBytes(passphrase)

        val wrappedBytes = KeyWrappingCipher.wrap(passphrase, wrappingKey)
        val tempFile = File(noBackupDir, "${SqlCipherKeyConfig.WRAPPED_KEY_FILENAME}.tmp")
        tempFile.writeBytes(wrappedBytes)
        if (!tempFile.renameTo(wrappedFile)) {
            wrappedFile.writeBytes(wrappedBytes)
            tempFile.delete()
        }
        return passphrase
    }

    fun <T> withDatabasePassphrase(noBackupDir: File, block: (ByteArray) -> T): T {
        val passphrase = getOrCreateDatabasePassphrase(noBackupDir)
        return try {
            block(passphrase)
        } finally {
            passphrase.fill(0)
        }
    }
}
