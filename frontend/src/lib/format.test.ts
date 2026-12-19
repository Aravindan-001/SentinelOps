import { describe, expect, it } from "vitest";
import { formatDay, formatTimestamp } from "@/lib/format";

describe("formatTimestamp", () => {
  it("formats a valid ISO timestamp with its year", () => {
    const value = "2026-12-19T10:00:00Z";

    expect(formatTimestamp(value)).toContain("2026");
    expect(formatTimestamp(value)).not.toBe(value);
  });

  it("returns invalid timestamp input unchanged", () => {
    expect(formatTimestamp("not-a-timestamp")).toBe("not-a-timestamp");
  });

  it("returns an empty string unchanged", () => {
    expect(formatTimestamp("")).toBe("");
  });
});

describe("formatDay", () => {
  it("formats a valid date without shifting its local calendar day", () => {
    const date = "2026-01-02";
    const expected = new Intl.DateTimeFormat(undefined, {
      month: "short",
      day: "numeric",
    }).format(new Date(2026, 0, 2));

    expect(formatDay(date)).toBe(expected);
  });

  it("returns invalid date input unchanged", () => {
    expect(formatDay("not-a-date")).toBe("not-a-date");
  });
});
