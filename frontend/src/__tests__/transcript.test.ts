import { describe, expect, it } from "vitest";
import { correctClinicalPhonetics, parseTranscriptLines } from "../pages/LiveVoiceChat";

describe("parseTranscriptLines (Live Voice Chat)", () => {
  const raw =
    "Therapist: Hi, how have you been?\r\n" +
    "[00:00:06] Client: A bit anxious.\r\n" +
    "I keep worrying about work.\r\n" +
    "\r\n" +
    "— end of transcript —";

  it("reads speaker, time offset and text, and handles Windows line endings", () => {
    const msgs = parseTranscriptLines(raw, "t");
    expect(msgs.map((m) => [m.speaker, m.offset, m.text])).toEqual([
      ["Doctor", undefined, "Hi, how have you been?"],
      ["Patient", "00:00:06", "A bit anxious."],
      ["Patient", undefined, "I keep worrying about work."], // keeps previous speaker until the model relabels
    ]);
  });

  it("drops blank lines and 'end of transcript' markers", () => {
    expect(parseTranscriptLines("***\n--- start of session ---\nTherapist: Hello", "t")).toHaveLength(1);
  });

  it("gives every message a unique id", () => {
    const ids = parseTranscriptLines(raw, "t").map((m) => m.id);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it("accepts Doctor/Patient labels too", () => {
    const [a, b] = parseTranscriptLines("Doctor: Any pain?\nPatient: No.", "t");
    expect([a.speaker, b.speaker]).toEqual(["Doctor", "Patient"]);
  });
});

describe("correctClinicalPhonetics", () => {
  it("fixes misheard drug names", () => {
    expect(correctClinicalPhonetics("I prescribed setraline yesterday")).toContain("Sertraline");
    expect(correctClinicalPhonetics("take flu ox e teen")).toContain("Fluoxetine");
  });

  it("repairs nested PRN text and leaves the plain form alone", () => {
    expect(correctClinicalPhonetics("Dolo 650 (PRN (PRN (as needed)))")).toBe("Dolo 650 PRN (as needed)");
    expect(correctClinicalPhonetics("Dolo 650 PRN (as needed)")).toBe("Dolo 650 PRN (as needed)");
  });

  it("tidies spaces", () => {
    expect(correctClinicalPhonetics("  so   tired  .")).toBe("so tired.");
  });

  it("is stable when run twice", () => {
    const once = correctClinicalPhonetics("she takes setraline and escitalopram");
    expect(correctClinicalPhonetics(once)).toBe(once);
  });
});
