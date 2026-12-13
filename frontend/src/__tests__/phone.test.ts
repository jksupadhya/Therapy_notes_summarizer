import { describe, expect, it } from "vitest";
import { countryOptions, fromStored, toStored } from "../phone";

describe("phone helpers", () => {
  it("lists countries sorted by name with dial codes", () => {
    const list = countryOptions();
    expect(list.length).toBeGreaterThan(200);
    const india = list.find((c) => c.code === "IN");
    expect(india?.dial).toBe("91");
    const names = list.map((c) => c.name);
    expect(names).toEqual([...names].sort((a, b) => a.localeCompare(b)));
  });

  it("stores numbers in international form", () => {
    expect(toStored("IN", "98765 43210")).toBe("+91 98765 43210");
    expect(toStored("US", "(415) 555-2671")).toBe("+1 415 555 2671");
    expect(toStored("GB", "07911 123456")).toBe("+44 7911 123456");
  });

  it("returns an empty string when no digits were typed", () => {
    expect(toStored("IN", "")).toBe("");
    expect(toStored("IN", "  - ")).toBe("");
  });

  it("keeps an incomplete number under the right dial code", () => {
    expect(toStored("IN", "98765").startsWith("+91 ")).toBe(true);
  });

  it("reads a stored number back into country and national part", () => {
    expect(fromStored("+91 98765 43210", "US")).toEqual({ country: "IN", national: "98765 43210" });
    expect(fromStored("+44 7700 900123", "IN").country).toBe("GB");
  });

  it("uses the fallback country for a number with no country code", () => {
    expect(fromStored("98765 43210", "IN").country).toBe("IN");
    expect(fromStored("", "IN")).toEqual({ country: "IN", national: "" });
  });

  it("round-trips what the backend already stores", () => {
    const stored = "+1 555-0103"; // sample data format already in the database
    const { country } = fromStored(stored, "IN");
    expect(country).toBe("US");
  });

  it("produces values the backend phone check accepts", () => {
    const backendPattern = /^\+?[\d\s()\-]{7,20}$/;
    for (const [c, n] of [["IN", "98765 43210"], ["US", "415 555 2671"], ["AE", "50 123 4567"], ["GB", "7911 123456"]] as const) {
      expect(toStored(c, n)).toMatch(backendPattern);
    }
  });
});
