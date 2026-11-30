import { describe, expect, it } from "vitest";
import {
  createInitialNavState,
  isWithinTwoTapBudget,
  MAX_TAPS_TO_VOICE_CAPTURE,
  openVoiceCapture,
  selectDemoPersona,
} from "../personaNavigation";

describe("PWA Demo Persona Selection & <=2-Tap UX Constraint", () => {
  it("reaches voice_capture in <=2 taps for both Rural and Urban ASHA personas", () => {
    expect(MAX_TAPS_TO_VOICE_CAPTURE).toBe(2);

    for (const personaId of ["demo_rural_1", "demo_urban_1"] as const) {
      const initial = createInitialNavState();
      expect(initial.screen).toBe("demo_entry");
      expect(initial.isDemo).toBe(true);
      expect(initial.tapCountFromAppOpen).toBe(0);

      // Tap 1: select persona -> Day Plan
      const afterTap1 = selectDemoPersona(personaId, "V-01");
      expect(afterTap1.screen).toBe("day_plan");
      expect(afterTap1.tapCountFromAppOpen).toBe(1);
      expect(afterTap1.isDemo).toBe(true);

      // Tap 2: Start Visit -> Voice Capture
      const afterTap2 = openVoiceCapture(afterTap1, "V-01");
      expect(afterTap2.screen).toBe("voice_capture");
      expect(afterTap2.tapCountFromAppOpen).toBe(2);
      expect(isWithinTwoTapBudget(afterTap2.tapCountFromAppOpen)).toBe(true);
    }
  });
});
