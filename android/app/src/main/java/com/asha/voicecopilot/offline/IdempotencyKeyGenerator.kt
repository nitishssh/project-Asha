package com.asha.voicecopilot.offline

import java.time.Instant
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.UUID

object IdempotencyKeyGenerator {

    private val UTC_DATE_FORMATTER: DateTimeFormatter =
        DateTimeFormatter.ISO_LOCAL_DATE.withZone(ZoneOffset.UTC)

    private val KEY_PATTERN = Regex(
        "^[A-Za-z0-9_-]+:\\d{4}-\\d{2}-\\d{2}:(ssbsk|ncd):[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
    )

    fun generate(
        patientRef: String,
        programme: String,
        instant: Instant = Instant.now(),
        uuid: UUID = UUID.randomUUID()
    ): String {
        require(patientRef.isNotBlank()) { "patientRef must not be blank." }
        require(programme == "ssbsk" || programme == "ncd") {
            "programme must be 'ssbsk' or 'ncd', got '$programme'."
        }
        val utcDate = UTC_DATE_FORMATTER.format(instant)
        return "$patientRef:$utcDate:$programme:$uuid"
    }

    fun isValid(key: String): Boolean {
        return KEY_PATTERN.matches(key)
    }
}
