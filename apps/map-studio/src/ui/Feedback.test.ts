import { describe, expect, it } from "vitest";
import type { FeedbackReport } from "../api/types";
import { changeLine, flagLines, ratingLine } from "./Feedback";

const report: FeedbackReport = {
  building_id: "b",
  map_version: "b_v2-1",
  versions: ["b_v2-1"],
  retention_days: 90,
  since: "2026-07-30",
  places: [
    {
      place: "s_w",
      name: "Drinking water",
      floor: 5,
      works: 1,
      does_not_work: 3,
      flagged: true,
      last_day: "2026-10-27",
    },
    {
      place: "s_r",
      name: "CR 501",
      floor: 5,
      works: 4,
      does_not_work: 0,
      flagged: false,
      last_day: "2026-10-27",
    },
  ],
  areas: [
    {
      area: "n2",
      name: "near Drinking water",
      floor: 5,
      queries: 30,
      failures: 15,
      flagged: true,
    },
  ],
  survey: {
    answers: 2,
    ease_rating_mean: 4.5,
    directions_rating_mean: null,
    ease_ratings: [0, 0, 0, 1, 1],
    directions_ratings: [0, 0, 0, 0, 0],
    changes: {
      PLACE_MOVED_OR_CLOSED: 2,
      PATH_BLOCKED: 0,
      NAME_OR_SIGN_WRONG: 1,
    },
    unchanged: 3,
  },
  reports: [],
};

describe("feedback summary", () => {
  it("names only the flagged places and areas", () => {
    expect(flagLines(report)).toEqual([
      "Check Drinking water, floor 5: 3 of 4 visitors said it does not work",
      "Re-scan near Drinking water, floor 5: 15 of 30 position fixes failed",
    ]);
  });

  it("writes the rating mean and counts", () => {
    expect(ratingLine(4.5, [0, 0, 0, 1, 1])).toBe(
      "4.5 from 2 answers (1: 0, 2: 0, 3: 0, 4: 1, 5: 1)",
    );
    expect(ratingLine(null, [0, 0, 0, 0, 0])).toBe("No answers");
  });

  it("counts what visitors found different", () => {
    expect(changeLine(report)).toBe(
      "A place moved or closed: 2; A name or sign was wrong: 1; No, all as shown: 3",
    );
  });
});
