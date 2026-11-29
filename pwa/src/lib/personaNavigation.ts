import type { PersonaId } from "../types/asha";

export const MAX_TAPS_TO_VOICE_CAPTURE = 2;

export type PwaNavScreen = "demo_entry" | "day_plan" | "voice_capture" | "anm_inbox" | "supervisor";

export interface PersonaNavState {
  screen: PwaNavScreen;
  activePersona: PersonaId | null;
  activeVisitId: string | null;
  tapCountFromAppOpen: number;
  isDemo: true;
}

export function isWithinTwoTapBudget(tapCount: number): boolean {
  return tapCount <= MAX_TAPS_TO_VOICE_CAPTURE;
}

export function createInitialNavState(): PersonaNavState {
  return {
    screen: "demo_entry",
    activePersona: null,
    activeVisitId: null,
    tapCountFromAppOpen: 0,
    isDemo: true,
  };
}

export function selectDemoPersona(
  personaId: PersonaId,
  primaryVisitId: string | null = null
): PersonaNavState {
  const screen: PwaNavScreen =
    personaId === "anm_inbox"
      ? "anm_inbox"
      : personaId === "supervisor"
      ? "supervisor"
      : "day_plan";

  return {
    screen,
    activePersona: personaId,
    activeVisitId: primaryVisitId,
    tapCountFromAppOpen: 1,
    isDemo: true,
  };
}

export function openVoiceCapture(
  prevState: PersonaNavState,
  visitId: string
): PersonaNavState {
  const nextTaps = prevState.tapCountFromAppOpen + 1;
  return {
    ...prevState,
    screen: "voice_capture",
    activeVisitId: visitId,
    tapCountFromAppOpen: nextTaps,
  };
}
