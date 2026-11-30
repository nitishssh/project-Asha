package com.asha.voicecopilot.review

import android.app.Activity
import android.app.AlertDialog
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.View
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.Switch
import android.widget.TextView
import com.asha.voicecopilot.forms.ChecklistEntry
import com.asha.voicecopilot.forms.ChecklistValidator
import kotlin.math.roundToInt

private const val DEMO_WORKER = "demo_rural_1"
private const val STALL_TIMEOUT_MS = 3_000L

class DraftReviewActivity : Activity() {
    private val main = Handler(Looper.getMainLooper())
    private lateinit var speech: AndroidReadbackSpeech
    private lateinit var readback: MeasurementReadback
    private lateinit var scroll: ScrollView
    private lateinit var content: LinearLayout
    private lateinit var availabilityNotice: TextView
    private lateinit var review: LinearLayout
    private var timeout: Runnable? = null

    private data class RetainedReview(
        val draft: StructuredDraftState?,
        val silent: Boolean,
        val confirmed: Boolean
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Measurement review"
        speech = AndroidReadbackSpeech(
            this,
            onAvailability = { readback.updateSpeechAvailability(it) },
            onProgress = { readback.progress(it) },
            onComplete = { readback.complete(it) },
            onFailure = { readback.failed(it) }
        )
        readback = MeasurementReadback(speech, ::restartTimeout, ::renderReview)
        content = column().apply { setPadding(dp(16), dp(16), dp(16), dp(20)) }
        scroll = ScrollView(this).apply { addView(content) }
        scroll.setOnApplyWindowInsetsListener { view, insets ->
            view.setPadding(
                insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                insets.systemWindowInsetRight, insets.systemWindowInsetBottom
            )
            insets
        }
        setContentView(scroll)

        val retained = lastNonConfigurationInstance as? RetainedReview
        content.addView(TextView(this).apply {
            textSize = 20f
            text = "Simulation only"
        })
        content.addView(Switch(this).apply {
            text = "Silent mode for this session"
            isChecked = retained?.silent == true
            setOnCheckedChangeListener { _, checked -> readback.setSilent(checked) }
        })
        availabilityNotice = TextView(this).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        content.addView(availabilityNotice)
        content.addView(button("Open newborn draft") { openSample("ssbsk") })
        content.addView(button("Open NCD draft") { openSample("ncd") })
        review = column()
        content.addView(review)

        readback.setSilent(retained?.silent == true)
        if (retained != null) {
            retained.draft?.let {
                readback.open(it, playAudio = false)
                if (retained.confirmed) readback.confirm(DEMO_WORKER)
            }
        }
        renderReview()
    }

    override fun onRetainNonConfigurationInstance(): Any =
        RetainedReview(readback.draft, readback.silentMode, readback.state == ReadbackState.CONFIRMED)

    override fun onStop() {
        readback.pause()
        super.onStop()
    }

    override fun onDestroy() {
        restartTimeout(null)
        speech.close()
        super.onDestroy()
    }

    private fun restartTimeout(id: String?) {
        timeout?.let(main::removeCallbacks)
        timeout = id?.let { Runnable { readback.failed(it) } }
        timeout?.let { main.postDelayed(it, STALL_TIMEOUT_MS) }
    }

    private fun openSample(programme: String) {
        readback.open(sampleDraft(programme))
    }

    private fun renderReview() {
        availabilityNotice.text = when (readback.speechAvailability) {
            SpeechAvailability.CHECKING, SpeechAvailability.READY -> ""
            SpeechAvailability.MISSING_LANGUAGE_DATA ->
                "Malayalam speech data is missing. Use visual review, or install it in your device's text-to-speech settings for audio."
            SpeechAvailability.LANGUAGE_UNSUPPORTED ->
                "This speech engine does not support Malayalam. Use visual review."
            SpeechAvailability.ENGINE_UNAVAILABLE ->
                "The speech engine could not start. Use visual review."
        }
        availabilityNotice.visibility = if (availabilityNotice.text.isEmpty()) View.GONE else View.VISIBLE
        val offset = scroll.scrollY
        review.removeAllViews()
        val draft = readback.draft ?: return
        val confirmed = readback.state == ReadbackState.CONFIRMED
        val status = when (readback.state) {
            ReadbackState.IDLE -> ""
            ReadbackState.PENDING -> if (readback.speechAvailability == SpeechAvailability.CHECKING) {
                "Preparing Malayalam audio..."
            } else {
                "Reading the critical values. Follow along below."
            }
            ReadbackState.FINISHED -> "Readback complete. Review the values before confirming."
            ReadbackState.VISUAL -> if (readback.silentMode) {
                "Silent mode is on. Review the values visually."
            } else {
                "Review the values visually before confirming."
            }
            ReadbackState.CONFIRMED -> "Demo draft confirmed."
        }
        review.addView(TextView(this).apply {
            text = if (draft.programme == "ssbsk") "Newborn visit" else "NCD follow-up"
            textSize = 20f
        })
        review.addView(TextView(this).apply {
            text = status
            accessibilityLiveRegion = TextView.ACCESSIBILITY_LIVE_REGION_POLITE
        })
        if (!confirmed && !readback.silentMode) {
            review.addView(button("Replay readback") { readback.replay() }.apply {
                isEnabled = readback.canReplay
            })
        }
        val displayedFields = draft.fields.filter { it.value != null || it.required }
        for (field in displayedFields) {
            val unit = field.unit.takeUnless { it == "ISO-8601" || field.value == null }.orEmpty()
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = android.view.Gravity.CENTER_VERTICAL
            }
            row.addView(TextView(this).apply {
                text = listOf(field.label, field.displayValue.replace('_', ' '), unit)
                    .filter(String::isNotBlank).joinToString(" · ")
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            if (!confirmed) row.addView(button("Edit") { editField(draft, field) }.apply {
                contentDescription = "Edit ${field.label}"
            })
            review.addView(row)
        }
        if (!confirmed) {
            if (draft.missingRequiredFields.isNotEmpty()) {
                review.addView(TextView(this).apply { text = "Fill in the missing required values." })
            }
            review.addView(button("Confirm reviewed draft") { readback.confirm(DEMO_WORKER) }.apply {
                isEnabled = readback.canConfirm
            })
        }
        scroll.post { scroll.scrollTo(0, offset) }
    }

    private fun editField(draft: StructuredDraftState, field: DraftFieldItem) {
        val input = EditText(this).apply {
            setSingleLine()
            setText(field.value.orEmpty())
            selectAll()
        }
        val dialog = AlertDialog.Builder(this, AlertDialog.THEME_DEVICE_DEFAULT_DARK)
            .setTitle("Edit ${field.label}")
            .setView(input)
            .setNegativeButton("Cancel", null)
            .setPositiveButton("Save", null)
            .create()
        dialog.setOnShowListener {
            dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener {
                val value = input.text.toString().trim()
                val validation = ChecklistValidator.validate(
                    draft.programme, listOf(ChecklistEntry(field.field, value))
                )
                if (value.isNotEmpty() && field.field in validation.invalidFields) {
                    input.error = "Enter a valid ${field.label.lowercase()}."
                } else {
                    dialog.dismiss()
                    readback.edit(field.field, value, DEMO_WORKER)
                }
            }
        }
        dialog.show()
    }

    private fun column() = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL }

    private fun button(label: String, action: () -> Unit) = Button(this).apply {
        text = label
        minHeight = dp(48)
        setOnClickListener { action() }
    }

    private fun dp(value: Int) = (resources.displayMetrics.density * value).roundToInt()
}
