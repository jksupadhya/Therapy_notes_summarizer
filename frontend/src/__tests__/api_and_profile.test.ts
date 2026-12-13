import { afterEach, describe, expect, it, vi } from "vitest";
import { api } from "../api";
import { profileAge } from "../components/PatientProfileCard";
import { ageFromDob } from "../pages/Login";

function mockFetch(status: number, body: unknown) {
  const fn = vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body });
  vi.stubGlobal("fetch", fn);
  return fn;
}

afterEach(() => vi.unstubAllGlobals());

describe("api client", () => {
  it("posts login credentials as JSON", async () => {
    const fetchMock = mockFetch(200, { token: "t", username: "asha", name: "Asha", role: "patient" });
    const res = await api.login("asha", "pw", "patient");
    expect("role" in res && res.role).toBe("patient");
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/login");
    expect(init.method).toBe("POST");
    expect(JSON.parse(init.body)).toEqual({ username: "asha", password: "pw", portal: "patient" });
  });

  it("throws the server's own error message", async () => {
    mockFetch(401, { detail: "Invalid username or password. Attempts remaining: 4/5" });
    await expect(api.login("asha", "bad")).rejects.toThrow("Attempts remaining: 4/5");
  });

  it("falls back to a generic message when the body is not JSON", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false, status: 500, json: async () => { throw new Error("html"); } }));
    await expect(api.register({ username: "u", password: "p", name: "N", role: "patient" })).rejects.toThrow("(500)");
  });

  it("sends transcript text to the speaker-role endpoint", async () => {
    const fetchMock = mockFetch(200, { lines: [], model_labelled: 0 });
    await api.labelSpeakers("Therapist: hi");
    expect(fetchMock.mock.calls[0][0]).toBe("/api/ml/speaker-roles/label");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ text: "Therapist: hi" });
  });
});

describe("ages", () => {
  const yearsAgo = (n: number, dayShift = 0) => {
    const d = new Date();
    d.setFullYear(d.getFullYear() - n);
    d.setDate(d.getDate() + dayShift);
    return d.toISOString().slice(0, 10);
  };

  it("counts a birthday that already happened this year", () => {
    expect(ageFromDob(yearsAgo(30, -1))).toBe(30);
  });

  it("does not count a birthday that is still to come", () => {
    expect(ageFromDob(yearsAgo(30, 1))).toBe(29);
  });

  it("profileAge prefers date of birth, then stored age, else null", () => {
    expect(profileAge({ age: 99, date_of_birth: yearsAgo(40, -1) })).toBe(40);
    expect(profileAge({ age: 41 })).toBe(41);
    expect(profileAge(undefined)).toBeNull();
  });
});
