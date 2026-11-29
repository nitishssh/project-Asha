import type { HouseholdVisit, Programme } from "../types/asha";

export interface DayPlanFilter {
  programme?: Programme | "all";
  wardOrFacility?: string;
  overdueOnly?: boolean;
}

const PRIORITY_RANK: Record<HouseholdVisit["priority"], number> = {
  high: 0,
  medium: 1,
  low: 2,
};

export function filterAndSortDayPlan(
  visits: HouseholdVisit[],
  filter: DayPlanFilter = {}
): HouseholdVisit[] {
  const { programme = "all", wardOrFacility = "", overdueOnly = false } = filter;

  const filtered = visits.filter((v) => {
    const programmeOk = programme === "all" || v.programme === programme;
    const areaOk =
      !wardOrFacility.trim() ||
      v.wardOrFacility.toLowerCase().includes(wardOrFacility.trim().toLowerCase());
    const overdueOk = !overdueOnly || v.isOverdue;
    return programmeOk && areaOk && overdueOk;
  });

  return [...filtered].sort((a, b) => {
    if (a.isOverdue !== b.isOverdue) {
      return a.isOverdue ? -1 : 1;
    }
    const prioDiff = PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority];
    if (prioDiff !== 0) return prioDiff;
    return a.deadlineUtc.localeCompare(b.deadlineUtc);
  });
}

export function getDayPlanCounts(visits: HouseholdVisit[]) {
  return {
    total: visits.length,
    overdue: visits.filter((v) => v.isOverdue).length,
    dueToday: visits.filter((v) => !v.isOverdue).length,
    ssbsk: visits.filter((v) => v.programme === "ssbsk").length,
    ncd: visits.filter((v) => v.programme === "ncd").length,
  };
}
