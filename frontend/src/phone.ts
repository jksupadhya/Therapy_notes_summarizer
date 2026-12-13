import {
  AsYouType,
  getCountries,
  getCountryCallingCode,
  parsePhoneNumberFromString,
  type CountryCode,
} from "libphonenumber-js";

export type { CountryCode };

export interface CountryOption {
  code: CountryCode;
  name: string;
  dial: string;
}

export const FALLBACK_COUNTRY: CountryCode = "IN";

let cachedOptions: CountryOption[] | null = null;

/** Every country the phone library knows, sorted by name, with its dial code. */
export function countryOptions(): CountryOption[] {
  if (cachedOptions) return cachedOptions;
  let names: Intl.DisplayNames | null = null;
  try {
    names = new Intl.DisplayNames(["en"], { type: "region" });
  } catch {
    names = null;
  }
  cachedOptions = getCountries()
    .map((code) => ({ code, name: names?.of(code) || code, dial: getCountryCallingCode(code) }))
    .sort((a, b) => a.name.localeCompare(b.name));
  return cachedOptions;
}

/** The browser's own region (en-IN -> IN), so the picker starts on a sensible country. */
export function localeCountry(): CountryCode {
  try {
    const region = new Intl.Locale(navigator.language).region;
    if (region && getCountries().includes(region as CountryCode)) return region as CountryCode;
  } catch {
    /* older browsers */
  }
  return FALLBACK_COUNTRY;
}

/** "+91 98765 43210" for a country and typed digits; the digits alone, prefixed, when it can't be parsed yet. */
export function toStored(country: CountryCode, typed: string): string {
  const digits = typed.replace(/[^\d]/g, "");
  if (!digits) return "";
  const parsed = parsePhoneNumberFromString(typed, country);
  if (parsed) return parsed.formatInternational();
  return `+${getCountryCallingCode(country)} ${new AsYouType(country).input(typed)}`.trim();
}

/** Calling codes shared by several countries: the one people almost always mean. */
const MAIN_COUNTRY: Record<string, CountryCode> = {
  "1": "US", "7": "RU", "39": "IT", "44": "GB", "47": "NO", "61": "AU", "64": "NZ",
  "212": "MA", "262": "RE", "358": "FI", "590": "GP", "599": "CW",
};

/** The country to show for a bare calling code such as "+1". */
function mainCountryForDial(dial: string): CountryCode | undefined {
  const sharing = countryOptions().filter((c) => c.dial === dial);
  return sharing.find((c) => c.code === MAIN_COUNTRY[dial])?.code || sharing[0]?.code;
}

/** Split a stored value ("+91 98765 43210") into its country and the national part to show. */
export function fromStored(value: string, fallback: CountryCode): { country: CountryCode; national: string } {
  const v = (value || "").trim();
  if (!v) return { country: fallback, national: "" };
  if (v.startsWith("+")) {
    const parsed = parsePhoneNumberFromString(v);
    if (parsed?.country) {
      return { country: parsed.country, national: new AsYouType(parsed.country).input(parsed.nationalNumber) };
    }
    // A calling code shared by several countries, or an incomplete number: match the longest dial code.
    const digits = v.replace(/[^\d]/g, "");
    const dial = countryOptions()
      .map((c) => c.dial)
      .filter((d) => digits.startsWith(d))
      .sort((x, y) => y.length - x.length)[0];
    const match = dial ? mainCountryForDial(dial) : undefined;
    if (match && dial) return { country: match, national: new AsYouType(match).input(digits.slice(dial.length)) };
  }
  return { country: fallback, national: new AsYouType(fallback).input(v) };
}

