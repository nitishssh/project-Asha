import { describe, expect, it } from "vitest";
import {
  applyFieldEdit,
  buildStructuredDraft,
  confirmDraftField,
  NOT_CAPTURED_LABEL,
} from "../draftReview";

describe("PWA Structured Draft Review", () => {
  it("marks missing fields explicitly as 'Not captured' and preserves utterance", () => {
    const review = buildStructuredDraft("A001", "ssbsk", "Weight 2.8 kg", [
      {
        field: "weight",
        value: "2.8",
        unit: "kg",
        source: "spoken",
        needs_confirmation: true,
      },
    ]);

    expect(review.utteranceExcerpt).toBe("Weight 2.8 kg");
    expect(review.reviewStatus).toBe("needs_review");
    const feeding = review.fields.find((f) => f.field === "feeding_difficulty");
    expect(feeding?.status).toBe("not_captured");
    expect(feeding?.displayValue).toBe(NOT_CAPTURED_LABEL);
  });

  it("records inline edit provenance and transitions to ready_to_submit when confirmed", () => {
    let review = buildStructuredDraft("A001", "ssbsk", "Weight 2.8 kg", [
      {
        field: "weight",
        value: "2.8",
        unit: "kg",
        source: "spoken",
        needs_confirmation: true,
      },
    ]);

    review = applyFieldEdit(review, "weight", "2.9");
    const weight = review.fields.find((f) => f.field === "weight");
    expect(weight?.status).toBe("edited");
    expect(weight?.originalValue).toBe("2.8");
    expect(weight?.needsConfirmation).toBe(true);

    for (const [field, val] of [
      ["temperature", "36.8"],
      ["feeding_difficulty", "absent"],
      ["umbilical_cord_status", "normal"],
      ["skin_color_jaundice", "absent"],
      ["lethargy_or_convulsions", "absent"],
      ["date_of_visit", "2026-11-30"],
    ]) {
      review = applyFieldEdit(review, field, val);
    }
    review = confirmDraftField(review, "weight", "demo_rural_1", "2026-11-30T10:00:00Z");
    review = confirmDraftField(review, "date_of_visit", "demo_rural_1", "2026-11-30T10:00:00Z");

    expect(review.reviewStatus).toBe("ready_to_submit");
    expect(review.missingRequiredFields).toEqual([]);
    expect(review.unconfirmedCriticalFields).toEqual([]);
  });
});
