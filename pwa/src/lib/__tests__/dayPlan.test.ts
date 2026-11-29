import { describe, expect, it } from "vitest";
import { SYNTHETIC_HOUSEHOLDS } from "../../data/syntheticData";
import { filterAndSortDayPlan, getDayPlanCounts } from "../dayPlan";

describe("PWA Day Plan Sorting & Filtering", () => {
  const ruralVisits = SYNTHETIC_HOUSEHOLDS.filter(
    (h) => h.assigned_to === "demo_rural_1"
  );
  const urbanVisits = SYNTHETIC_HOUSEHOLDS.filter(
    (h) => h.assigned_to === "demo_urban_1"
  );

  it("sorts overdue first, then priority (high > medium > low), then earliest deadline", () => {
    const sorted = filterAndSortDayPlan(ruralVisits);
    expect(sorted[0].isOverdue).toBe(true);
    expect(sorted[1].isOverdue).toBe(true);
    expect(sorted[2].isOverdue).toBe(false);
    expect(sorted[2].priority).toBe("high");
    expect(sorted[sorted.length - 1].priority).toBe("low");
  });

  it("filters by programme and overdueOnly", () => {
    const ssbsk = filterAndSortDayPlan(ruralVisits, { programme: "ssbsk" });
    expect(ssbsk).toHaveLength(3);
    expect(ssbsk.every((v) => v.programme === "ssbsk")).toBe(true);

    const overdue = filterAndSortDayPlan(ruralVisits, { overdueOnly: true });
    expect(overdue).toHaveLength(2);
    expect(overdue.every((v) => v.isOverdue)).toBe(true);
  });

  it("filters urban visits by wardOrFacility", () => {
    const phcNorth = filterAndSortDayPlan(urbanVisits, {
      wardOrFacility: "PHC Kochi North",
    });
    expect(phcNorth).toHaveLength(3);
    expect(phcNorth.every((v) => v.wardOrFacility.includes("PHC Kochi North"))).toBe(
      true
    );
  });

  it("computes accurate summary counts", () => {
    const counts = getDayPlanCounts(ruralVisits);
    expect(counts).toEqual({
      total: 6,
      overdue: 2,
      dueToday: 4,
      ssbsk: 3,
      ncd: 3,
    });
  });
});
