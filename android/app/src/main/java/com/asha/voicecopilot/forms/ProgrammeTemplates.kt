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
            ChecklistFieldSpec(
                name = "sex",
                label = "Sex",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("female", "male", "other", "not_assessed"),
                cbacSection = "demographics",
                nhmReference = "NHM NCD Module §5 — CBAC General Information"
            ),
            ChecklistFieldSpec(
                name = "age_bracket",
                label = "Age Bracket",
                type = FieldType.ENUM,
                unit = "",
                required = true,
                allowNotAssessed = false,
                critical = false,
                allowedValues = listOf("30-39", "40-49", "50-59", "60+"),
                cbacSection = "part_a_risk_assessment",
                nhmReference = "NHM NCD Module §5 — CBAC Part A Q1",
                scoring = mapOf("30-39" to 0, "40-49" to 1, "50-59" to 2, "60+" to 2)
            ),
            ChecklistFieldSpec(
                name = "tobacco_use",
                label = "Tobacco Use (Smoke / Smokeless)",
                type = FieldType.ENUM,
                unit = "",
                required = true,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("never", "past", "daily", "not_assessed"),
                cbacSection = "part_a_risk_assessment",
                nhmReference = "NHM NCD Module §5 — CBAC Part A Q2",
                scoring = mapOf("never" to 0, "past" to 1, "daily" to 2)
            ),
            ChecklistFieldSpec(
                name = "alcohol_use",
                label = "Daily Alcohol Consumption",
                type = FieldType.ENUM,
                unit = "",
                required = true,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_a_risk_assessment",
                nhmReference = "NHM NCD Module §5 — CBAC Part A Q3",
                scoring = mapOf("no" to 0, "yes" to 1)
            ),
            ChecklistFieldSpec(
                name = "waist_circumference",
                label = "Waist Circumference",
                type = FieldType.NUMBER,
                unit = "cm",
                required = true,
                allowNotAssessed = true,
                critical = false,
                cbacSection = "part_a_risk_assessment",
                nhmReference = "NHM NCD Module §5 — CBAC Part A Q4"
            ),
            ChecklistFieldSpec(
                name = "physical_activity",
                label = "Physical Activity (>=150 min/week)",
                type = FieldType.ENUM,
                unit = "",
                required = true,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("adequate", "inadequate", "not_assessed"),
                cbacSection = "part_a_risk_assessment",
                nhmReference = "NHM NCD Module §5 — CBAC Part A Q5",
                scoring = mapOf("adequate" to 0, "inadequate" to 1)
            ),
            ChecklistFieldSpec(
                name = "family_history_ncd",
                label = "Family History of Hypertension/Diabetes/Heart Disease",
                type = FieldType.ENUM,
                unit = "",
                required = true,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("yes", "no", "unknown", "not_assessed"),
                cbacSection = "part_a_risk_assessment",
                nhmReference = "NHM NCD Module §5 — CBAC Part A Q6",
                scoring = mapOf("no" to 0, "yes" to 2)
            ),
            ChecklistFieldSpec(
                name = "symptom_shortness_of_breath",
                label = "Shortness of Breath",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_cough_over_2_weeks",
                label = "Coughing > 2 Weeks",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_blood_in_sputum",
                label = "Blood in Sputum",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_fever_over_2_weeks",
                label = "Fever > 2 Weeks",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_difficulty_opening_mouth",
                label = "Difficulty in Opening Mouth",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_oral_ulcer_or_patch",
                label = "Ulcer / Patch / Growth in Mouth (> 2 Weeks)",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_history_of_fits",
                label = "History of Fits",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_b1_early_detection",
                nhmReference = "NHM NCD Module §5 — CBAC Part B1",
                applicability = "all",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_breast_lump_or_discharge",
                label = "Breast Lump / Shape Change / Blood-Stained Nipple Discharge",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_applicable", "not_assessed"),
                cbacSection = "part_b2_women_only",
                nhmReference = "NHM NCD Module §5 — CBAC Part B2",
                applicability = "women_only",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_abnormal_vaginal_bleeding",
                label = "Bleeding Between Periods / After Menopause / After Intercourse",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_applicable", "not_assessed"),
                cbacSection = "part_b2_women_only",
                nhmReference = "NHM NCD Module §5 — CBAC Part B2",
                applicability = "women_only",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "symptom_foul_vaginal_discharge",
                label = "Foul-Smelling Vaginal Discharge",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_applicable", "not_assessed"),
                cbacSection = "part_b2_women_only",
                nhmReference = "NHM NCD Module §5 — CBAC Part B2",
                applicability = "women_only",
                referralTrigger = listOf("yes")
            ),
            ChecklistFieldSpec(
                name = "cooking_fuel_type",
                label = "Primary Cooking Fuel Used",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("clean_lpg_electric", "biomass_firewood_dung_coal", "not_assessed"),
                cbacSection = "part_c_copd_exposure",
                nhmReference = "NHM NCD Module §5 — CBAC Part C"
            ),
            ChecklistFieldSpec(
                name = "occupational_smoke_dust_exposure",
                label = "Occupational Smoke / Gas / Dust Exposure",
                type = FieldType.ENUM,
                unit = "",
                required = false,
                allowNotAssessed = true,
                critical = false,
                allowedValues = listOf("no", "yes", "not_assessed"),
                cbacSection = "part_c_copd_exposure",
                nhmReference = "NHM NCD Module §5 — CBAC Part C"
            ),
            ChecklistFieldSpec("BP_systolic", "BP Systolic", FieldType.NUMBER, "mmHg", required = true, allowNotAssessed = true, critical = true, cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("BP_diastolic", "BP Diastolic", FieldType.NUMBER, "mmHg", required = true, allowNotAssessed = true, critical = true, cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("facility_visit_occurred", "Facility / PHC Visit Occurred", FieldType.ENUM, "", required = true, allowNotAssessed = true, critical = false, allowedValues = listOf("yes", "no", "not_assessed"), cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("date_of_visit", "Date of Visit", FieldType.DATE, "ISO-8601", required = true, allowNotAssessed = false, critical = true, cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("blood_glucose_random", "Random Blood Glucose", FieldType.NUMBER, "mg/dL", required = false, allowNotAssessed = true, critical = false, cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("medicine_name", "Prescribed Medicine Name", FieldType.STRING, "", required = false, allowNotAssessed = true, critical = true, cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("dose", "Prescribed Dose", FieldType.STRING, "", required = false, allowNotAssessed = true, critical = true, cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("medication_adherence", "Medication Adherence", FieldType.ENUM, "", required = false, allowNotAssessed = true, critical = false, allowedValues = listOf("regular", "missed", "not_assessed"), cbacSection = "ncd_follow_up"),
            ChecklistFieldSpec("asha_notes", "ASHA Observation Notes", FieldType.STRING, "", required = false, allowNotAssessed = false, critical = false, cbacSection = "ncd_follow_up")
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
