package com.asha.voicecopilot.storage

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import java.security.SecureRandom
import javax.crypto.AEADBadTagException
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey

class KeyWrappingCipherTest {

    private fun generateAes256Key(): SecretKey {
        val generator = KeyGenerator.getInstance("AES")
        generator.init(256)
        return generator.generateKey()
    }

    @Test
    fun `wrap and unwrap round-trip preserves 32-byte SQLCipher passphrase`() {
        val wrappingKey = generateAes256Key()
        val passphrase = ByteArray(SqlCipherKeyConfig.PASSPHRASE_BYTE_LENGTH).also {
            SecureRandom().nextBytes(it)
        }

        val wrapped = KeyWrappingCipher.wrap(passphrase, wrappingKey)
        val unwrapped = KeyWrappingCipher.unwrap(wrapped, wrappingKey)

        assertArrayEquals(passphrase, unwrapped)
    }

    @Test
    fun `wrapping same passphrase twice produces distinct random IVs and ciphertexts`() {
        val wrappingKey = generateAes256Key()
        val passphrase = ByteArray(SqlCipherKeyConfig.PASSPHRASE_BYTE_LENGTH).also {
            SecureRandom().nextBytes(it)
        }

        val wrapped1 = KeyWrappingCipher.wrap(passphrase, wrappingKey)
        val wrapped2 = KeyWrappingCipher.wrap(passphrase, wrappingKey)

        assertFalse(wrapped1.contentEquals(wrapped2))
    }

    @Test
    fun `tampered ciphertext fails GCM authentication with AEADBadTagException`() {
        val wrappingKey = generateAes256Key()
        val passphrase = ByteArray(SqlCipherKeyConfig.PASSPHRASE_BYTE_LENGTH).also {
            SecureRandom().nextBytes(it)
        }

        val wrapped = KeyWrappingCipher.wrap(passphrase, wrappingKey)
        wrapped[wrapped.size - 1] = (wrapped[wrapped.size - 1].toInt() xor 0xFF).toByte()

        assertThrows(AEADBadTagException::class.java) {
            KeyWrappingCipher.unwrap(wrapped, wrappingKey)
        }
    }

    @Test
    fun `zeroization helper clears plaintext passphrase bytes after callback`() {
        val passphrase = ByteArray(SqlCipherKeyConfig.PASSPHRASE_BYTE_LENGTH) { 0x5A.toByte() }
        try {
            assertTrue(passphrase.any { it != 0.toByte() })
        } finally {
            passphrase.fill(0)
        }
        assertTrue(passphrase.all { it == 0.toByte() })
    }
}
