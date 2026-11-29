package com.asha.voicecopilot.storage

import javax.crypto.Cipher
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

object KeyWrappingCipher {

    private const val TRANSFORMATION = "AES/GCM/NoPadding"

    fun wrap(plaintext: ByteArray, wrappingKey: SecretKey): ByteArray {
        require(plaintext.isNotEmpty()) { "Plaintext key material must not be empty." }
        val cipher = Cipher.getInstance(TRANSFORMATION)
        cipher.init(Cipher.ENCRYPT_MODE, wrappingKey)
        val iv = cipher.iv
        require(iv.size == SqlCipherKeyConfig.GCM_IV_BYTE_LENGTH) {
            "Expected ${SqlCipherKeyConfig.GCM_IV_BYTE_LENGTH}-byte GCM IV, got ${iv.size}."
        }
        val ciphertext = cipher.doFinal(plaintext)
        return iv + ciphertext
    }

    fun unwrap(wrappedPayload: ByteArray, wrappingKey: SecretKey): ByteArray {
        val minLength = SqlCipherKeyConfig.GCM_IV_BYTE_LENGTH + 16
        require(wrappedPayload.size > minLength) {
            "Wrapped key payload is too short (${wrappedPayload.size} bytes)."
        }
        val iv = wrappedPayload.copyOfRange(0, SqlCipherKeyConfig.GCM_IV_BYTE_LENGTH)
        val ciphertext = wrappedPayload.copyOfRange(
            SqlCipherKeyConfig.GCM_IV_BYTE_LENGTH,
            wrappedPayload.size
        )
        val cipher = Cipher.getInstance(TRANSFORMATION)
        val spec = GCMParameterSpec(SqlCipherKeyConfig.GCM_TAG_BIT_LENGTH, iv)
        cipher.init(Cipher.DECRYPT_MODE, wrappingKey, spec)
        return cipher.doFinal(ciphertext)
    }
}
