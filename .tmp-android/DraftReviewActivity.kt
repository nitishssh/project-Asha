package com.asha.voicecopilot.review

import android.app.Activity
import android.app.AlertDialog
import android.graphics.Color
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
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
    private lateinit var capture: AndroidSpeechCapture
    private lateinit var readback: MeasurementReadback
    private lateinit var scroll: ScrollView
    private lateinit var content: LinearLayout
    private lateinit var availabilityNotice: TextView
    private lateinit var review: LinearLayout
    private lateinit var introPanel: LinearLayout
    private var timeout: Runnable? = null
    private var captureState = "ready"
    private lateinit var captureAction: TextView

    private data class RetainedReview(
        val draft: StructuredDraftState?,
        val silent: Boolean,
        val confirmed: Boolean
    )

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        title = "Asha Voice"
        actionBar?.hide()
        window.statusBarColor = Color.rgb(7, 22, 31)
        window.navigationBarColor = Color.rgb(7, 22, 31)
        window.navigationBarDividerColor = Color.rgb(7, 22, 31)
        window.isNavigationBarContrastEnforced = false
        window.decorView.setBackgroundColor(Color.rgb(7, 22, 31))
        speech = AndroidReadbackSpeech(
            this,
            onAvailability = { readback.updateSpeechAvailability(it) },
            onProgress = { readback.progress(it) },
            onComplete = { readback.complete(it) },
            onFailure = { readback.failed(it) }
        )
        capture = AndroidSpeechCapture(
            this,
            onState = { state -> captureState = state; updateCaptureAction() },
            onTranscript = { transcript -> availabilityNotice.text = "Heard:  $transcript"; availabilityNotice.visibility = View.VISIBLE },
            onError = { message -> captureState = "error"; availabilityNotice.text = message; availabilityNotice.visibility = View.VISIBLE; updateCaptureAction() }
        )
        readback = MeasurementReadback(speech, ::restartTimeout, ::renderReview)
        content = column().apply {
            setPadding(dp(20), dp(20), dp(20), dp(28))
            setBackgroundColor(Color.rgb(7, 22, 31))
        }
        scroll = ScrollView(this).apply {
            setBackgroundColor(Color.rgb(7, 22, 31))
            isFillViewport = true
            addView(content)
        }
        scroll.setOnApplyWindowInsetsListener { view, insets ->
            view.setPadding(
                insets.systemWindowInsetLeft, insets.systemWindowInsetTop,
                insets.systemWindowInsetRight, insets.systemWindowInsetBottom
            )
            insets
        }
        setContentView(scroll)

        val retained = lastNonConfigurationInstance as? RetainedReview
        introPanel = column()
        content.addView(introPanel)
        introPanel.addView(TextView(this).apply {
            text = "ASHA VOICE"
            textSize = 13f
            setTextColor(Color.rgb(143, 209, 194))
            letterSpacing = .16f
            setTypeface(null, Typeface.BOLD)
        })
        introPanel.addView(TextView(this).apply {
            text = "Speak naturally.\nWe’ll structure the visit."
            textSize = 30f
            setTextColor(Color.WHITE)
            setTypeface(null, Typeface.BOLD)
            setPadding(0, dp(18), 0, dp(8))
        })
        introPanel.addView(TextView(this).apply {
            text = "Voice-first capture for every field visit"
            textSize = 15f
            setTextColor(Color.rgb(166, 185, 192))
        })
        introPanel.addView(TextView(this).apply {
            text = "●  READY TO CAPTURE"
            textSize = 12f
            setTextColor(Color.rgb(143, 209, 194))
            setPadding(0, dp(24), 0, dp(12))
        })
        captureAction = TextView(this).apply {
            text = "Load demo visit"
            gravity = android.view.Gravity.CENTER
            textSize = 20f
            setTextColor(Color.rgb(7, 22, 31))
            background = rounded(Color.rgb(143, 209, 194), 24)
            setPadding(0, dp(18), 0, dp(18))
            setOnClickListener { onCaptureAction() }
        }
        introPanel.addView(captureAction)
        introPanel.addView(TextView(this).apply {
            text = "Loads a synthetic visit for review"
            gravity = android.view.Gravity.CENTER
            textSize = 13f
            setTextColor(Color.rgb(166, 185, 192))
            setPadding(0, dp(12), 0, dp(18))
        })
        introPanel.addView(Switch(this).apply {
            text = "Silent mode for this session"
            setTextColor(Color.WHITE)
            isChecked = retained?.silent == true
            setOnCheckedChangeListener { _, checked -> readback.setSilent(checked) }
        })
        availabilityNotice = TextView(this).apply {
            accessibilityLiveRegion = View.ACCESSIBILITY_LIVE_REGION_POLITE
        }
        introPanel.addView(availabilityNotice)
        introPanel.addView(button("Open newborn draft") { openSample("ssbsk") })
        introPanel.addView(button("Open NCD draft") { openSample("ncd") })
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
        updateCaptureAction()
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
        capture.close()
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
        val draft = readback.draft
        introPanel.visibility = if (draft == null) View.VISIBLE else View.GONE
        if (draft == null) return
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
                setPadding(dp(14), dp(8), dp(10), dp(8))
                background = rounded(Color.rgb(13, 36, 45), 14)
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.MATCH_PARENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT
                ).apply {
                    topMargin = dp(5)
                    bottomMargin = dp(5)
                }
            }
            row.addView(TextView(this).apply {
                text = listOf(field.label, field.displayValue.replace('_', ' '), unit)
                    .filter(String::isNotBlank).joinToString(" · ")
                textSize = 16f
                setTextColor(Color.rgb(247, 250, 249))
                maxLines = 3
            }, LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f))
            if (!confirmed) row.addView(editButton { editField(draft, field) }.apply {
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
        styleReview(review)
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
        setTextColor(Color.rgb(143, 209, 194))
        background = roundedStroke(Color.rgb(17, 48, 58), Color.rgb(50, 92, 99), 16)
        minHeight = dp(54)
        textSize = 15f
        setPadding(dp(12), 0, dp(12), 0)
        layoutParams = LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT,
            LinearLayout.LayoutParams.WRAP_CONTENT
        ).apply {
            topMargin = dp(6)
            bottomMargin = dp(6)
        }
        setOnClickListener { action() }
    }

    private fun editButton(action: () -> Unit) = Button(this).apply {
        text = "Edit"
        textSize = 13f
        setTextColor(Color.rgb(143, 209, 194))
        background = roundedStroke(Color.rgb(7, 22, 31), Color.rgb(79, 139, 132), 12)
        minHeight = dp(42)
        minimumWidth = dp(78)
        setPadding(dp(8), 0, dp(8), 0)
        layoutParams = LinearLayout.LayoutParams(dp(82), dp(44)).apply {
            leftMargin = dp(10)
        }
        setOnClickListener { action() }
    }

    private fun dp(value: Int) = (resources.displayMetrics.density * value).roundToInt()

    private fun rounded(color: Int, radius: Int) = GradientDrawable().apply {
        setColor(color)
        cornerRadius = dp(radius).toFloat()
    }

    private fun roundedStroke(color: Int, stroke: Int, radius: Int) = rounded(color, radius).apply {
        setStroke(dp(1), stroke)
    }

    private fun onCaptureAction() {
        when (captureState) {
            "ready", "error", "transcribed" -> {
                availabilityNotice.visibility = View.GONE
                capture.start()
            }
            "starting", "listening", "processing" -> capture.stop()
        }
    }

    private fun updateCaptureAction() {
        if (!::captureAction.isInitialized) return
        captureAction.text = when (captureState) {
            "starting" -> "Starting microphone…"
            "listening" -> "Stop recording"
            "processing" -> "Transcribing…"
            "transcribed" -> "Record another note"
            "error" -> "Try voice again"
            else -> "Tap to speak"
        }
        captureAction.setTextColor(if (captureState == "listening") Color.WHITE else Color.rgb(7, 22, 31))
        captureAction.background = rounded(
            if (captureState == "listening") Color.rgb(208, 117, 106) else Color.rgb(143, 209, 194), 24
        )
    }

    private fun styleReview(view: View) {
        if (view is Button) view.setTextColor(Color.rgb(143, 209, 194))
        if (view is TextView && view !is Button) view.setTextColor(Color.WHITE)
        if (view is LinearLayout) for (i in 0 until view.childCount) styleReview(view.getChildAt(i))
    }
}
