package com.asha.voicecopilot.forms

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ChecklistValidatorTest {

    @Test
    fun `ssbsk validation passes when all required fields are valid and critical fields confirmed`() {
        val entries = listOf(
            ChecklistEntry("weight", "3.1", "kg", confirmed = true),
            ChecklistEntry("temperature", "36.8", "C", confirmed = true),
            ChecklistEntry("feeding_difficulty", "absent", "", confirmed = true),
            ChecklistEntry("umbilical_cord_status", "normal", "", confirmed = true),
            ChecklistEntry("skin_color_jaundice", "absent", "", confirmed = true),
            ChecklistEntry("lethargy_or_convulsions", "absent", "", confirmed = true),
            ChecklistEntry("date_of_visit", "2026-11-30", "ISO-8601", confirmed = true)
        )
        val result = ChecklistValidator.validate("ssbsk", entries)
        assertTrue(result.validForSubmission)
    }

    @Test
    fun `ssbsk rejects not_assessed on weight and flags unconfirmed critical fields`() {
        val entries = listOf(
            ChecklistEntry("weight", "not_assessed", "", confirmed = false),
            ChecklistEntry("temperature", "not_assessed", "", confirmed = false),
            ChecklistEntry("date_of_visit", "2026-11-30", "ISO-8601", confirmed = false),
            ChecklistEntry("fabricated_field", "yes", "", confirmed = true)
        )
        val result = ChecklistValidator.validate("ssbsk", entries)
        assertFalse(result.validForSubmission)
        assertTrue("weight" in result.invalidFields)
        assertTrue("temperature" in result.notAssessedFields)
        assertTrue("date_of_visit" in result.unconfirmedCriticalFields)
        assertTrue("fabricated_field" in result.unknownFields)
        assertTrue("feeding_difficulty" in result.missingRequiredFields)
    }

    @Test
    fun `ncd validation enforces required CBAC fields and allows not_assessed where permitted`() {
        val entries = listOf(
            ChecklistEntry("age_bracket", "50-59", confirmed = true),
            ChecklistEntry("tobacco_use", "never", confirmed = true),
            ChecklistEntry("alcohol_use", "no", confirmed = true),
            ChecklistEntry("waist_circumference", "not_assessed", confirmed = true),
            ChecklistEntry("physical_activity", "adequate", confirmed = true),
            ChecklistEntry("family_history_ncd", "unknown", confirmed = true),
            ChecklistEntry("BP_systolic", "138", "mmHg", confirmed = true),
            ChecklistEntry("BP_diastolic", "86", "mmHg", confirmed = true),
            ChecklistEntry("facility_visit_occurred", "yes", confirmed = true),
            ChecklistEntry("date_of_visit", "2026-11-30", "ISO-8601", confirmed = true)
        )
        val result = ChecklistValidator.validate("ncd", entries)
        assertTrue(result.validForSubmission)
        assertTrue("waist_circumference" in result.notAssessedFields)
        assertFalse(result.cbacAssessment!!.scoreComplete)
    }

    @Test
    fun `ncd computes Part A high risk score and Part B symptom referral triggers`() {
        val entries = listOf(
            ChecklistEntry("sex", "female", confirmed = true),
            ChecklistEntry("age_bracket", "50-59", confirmed = true), // 2
            ChecklistEntry("tobacco_use", "past", confirmed = true), // 1
            ChecklistEntry("alcohol_use", "no", confirmed = true), // 0
            ChecklistEntry("waist_circumference", "92", "cm", confirmed = true), // 2 (>90 female)
            ChecklistEntry("physical_activity", "inadequate", confirmed = true), // 1
            ChecklistEntry("family_history_ncd", "yes", confirmed = true), // 2
            ChecklistEntry("symptom_cough_over_2_weeks", "yes", confirmed = true),
            ChecklistEntry("symptom_breast_lump_or_discharge", "no", confirmed = true),
            ChecklistEntry("BP_systolic", "142", "mmHg", confirmed = true),
            ChecklistEntry("BP_diastolic", "92", "mmHg", confirmed = true),
            ChecklistEntry("facility_visit_occurred", "no", confirmed = true),
            ChecklistEntry("date_of_visit", "2026-11-30", "ISO-8601", confirmed = true)
        )
        val result = ChecklistValidator.validate("ncd", entries)
        assertTrue(result.validForSubmission)
        val cbac = result.cbacAssessment!!
        assertEquals(8, cbac.partAScore)
        assertTrue(cbac.highRiskFlagged)
        assertTrue(cbac.scoreComplete)
        assertEquals(listOf("symptom_cough_over_2_weeks"), cbac.partBReferralTriggers)
        assertTrue(cbac.referralRecommended)
    }
}
