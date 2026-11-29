package com.asha.voicecopilot.offline

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.time.Instant
import java.util.Locale
import java.util.UUID

class IdempotencyKeyGeneratorTest {

    @Test
    fun `generate uses UTC YYYY-MM-DD even under en-IN locale`() {
        val originalLocale = Locale.getDefault()
        try {
            Locale.setDefault(Locale("en", "IN"))
            val instant = Instant.parse("2026-11-30T20:30:00Z")
            val uuid = UUID.fromString("550e8400-e29b-41d4-a716-446655440000")
            val key = IdempotencyKeyGenerator.generate("A001", "ssbsk", instant, uuid)

            assertTrue(key == "A001:2026-11-30:ssbsk:550e8400-e29b-41d4-a716-446655440000")
            assertTrue(IdempotencyKeyGenerator.isValid(key))
        } finally {
            Locale.setDefault(originalLocale)
        }
    }

    @Test
    fun `isValid rejects locale-formatted dd-MM-yyyy dates and malformed keys`() {
        assertFalse(
            IdempotencyKeyGenerator.isValid(
                "A001:30/11/2026:ssbsk:550e8400-e29b-41d4-a716-446655440000"
            )
        )
        assertFalse(
            IdempotencyKeyGenerator.isValid(
                "A001:2026-11-30:unknown:550e8400-e29b-41d4-a716-446655440000"
            )
        )
        assertFalse(IdempotencyKeyGenerator.isValid("invalid-key"))
    }
}
