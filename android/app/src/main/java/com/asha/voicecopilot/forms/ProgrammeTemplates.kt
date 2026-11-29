package com.asha.voicecopilot.forms

object ProgrammeTemplates {

    val ssbskTemplate = ChecklistTemplate(
        programme = "ssbsk",
        title = "NHM SSBSK / HBNC Newborn Home-Visit Checklist (Simulation)",
        schemaVersion = "1.0",
        fields = listOf(
            ChecklistFieldSpec("weight", "Newborn Weight", FieldType.NUMBER, "kg", required = true, allowNotAssessed = false, critical = true),
            ChecklistFieldSpec("temperature", "Body Temperature", FieldType.NUMBER, "C", required = true, allowNotAssessed = true, critical = false),
            ChecklistFieldSpec("feeding_difficulty", "Feeding Difficulty", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("absent", "present", "not_assessed")),
            ChecklistFieldSpec("umbilical_cord_status", "Umbilical Cord Status", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("normal", "redness_or_discharge", "not_assessed")),
            ChecklistFieldSpec("skin_color_jaundice", "Skin Color / Visible Jaundice", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("absent", "present", "not_assessed")),
            ChecklistFieldSpec("lethargy_or_convulsions", "Lethargy or Convulsions", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("absent", "present", "not_assessed")),
            ChecklistFieldSpec("date_of_visit", "Date of Visit", FieldType.DATE, "ISO-8601", required = true, allowNotAssessed = false, critical = true),
            ChecklistFieldSpec("breathing_rate", "Breathing Rate", FieldType.NUMBER, "breaths/min", required = false, allowNotAssessed = true, critical = false),
            ChecklistFieldSpec("immunization_status", "Birth-Dose Immunization Status", FieldType.ENUM, "", required = false, allowNotAssessed = true, critical = false, allowedValues = listOf("up_to_date", "due", "not_assessed")),
            ChecklistFieldSpec("maternal_wellbeing_notes", "Maternal Wellbeing Notes", FieldType.STRING, "", required = false, allowNotAssessed = false, critical = false)
        )
    )

    val ncdTemplate = ChecklistTemplate(
        programme = "ncd",
        title = "NHM NCD / CBAC Follow-up Checklist (Simulation)",
        schemaVersion = "1.0",
        fields = listOf(
            ChecklistFieldSpec("age_bracket", "Age Bracket", FieldType.ENUM, "", required = true, allowNotAssessed = false, critical = false, allowedValues = listOf("30-39", "40-49", "50-59", "60+")),
            ChecklistFieldSpec("tobacco_use", "Tobacco Use", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("never", "past", "daily", "not_assessed")),
            ChecklistFieldSpec("alcohol_use", "Alcohol Use", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("no", "yes", "not_assessed")),
            ChecklistFieldSpec("waist_circumference", "Waist Circumference", FieldType.NUMBER, "cm", required = true, allowNotAssessed = true, critical = false),
            ChecklistFieldSpec("physical_activity", "Physical Activity (>=150 min/week)", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("adequate", "inadequate", "not_assessed")),
            ChecklistFieldSpec("family_history_ncd", "Family History of Hypertension/Diabetes", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("yes", "no", "unknown", "not_assessed")),
            ChecklistFieldSpec("BP_systolic", "BP Systolic", FieldType.NUMBER, "mmHg", required = true, allowNotAssessed = true, critical = true),
            ChecklistFieldSpec("BP_diastolic", "BP Diastolic", FieldType.NUMBER, "mmHg", required = true, allowNotAssessed = true, critical = true),
            ChecklistFieldSpec("facility_visit_occurred", "Facility / PHC Visit Occurred", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("yes", "no", "not_assessed")),
            ChecklistFieldSpec("date_of_visit", "Date of Visit", FieldType.DATE, "ISO-8601", required = true, allowNotAssessed = false, critical = true),
            ChecklistFieldSpec("blood_glucose_random", "Random Blood Glucose", FieldType.NUMBER, "mg/dL", required = false, allowNotAssessed = true, critical = false),
            ChecklistFieldSpec("medicine_name", "Prescribed Medicine Name", FieldType.STRING, "", required = false, allowNotAssessed = true, critical = true),
            ChecklistFieldSpec("dose", "Prescribed Dose", FieldType.STRING, "", required = false, allowNotAssessed = true, critical = true),
            ChecklistFieldSpec("medication_adherence", "Medication Adherence", FieldType.ENUM, "", required = false, allowNotAssessed = true, critical = false, allowedValues = listOf("regular", "missed", "not_assessed")),
            ChecklistFieldSpec("asha_notes", "ASHA Observation Notes", FieldType.STRING, "", required = false, allowNotAssessed = false, critical = false)
        )
    )

    fun forProgramme(programme: String): ChecklistTemplate {
        return when (programme.lowercase()) {
            "ssbsk" -> ssbskTemplate
            "ncd" -> ncdTemplate
            else -> throw IllegalArgumentException("Unsupported programme: $programme")
        }
    }
}
