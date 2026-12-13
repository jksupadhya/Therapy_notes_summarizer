import { useEffect, useMemo, useRef, useState } from "react";
import { AsYouType, isValidPhoneNumber } from "libphonenumber-js";
import { countryOptions, fromStored, localeCountry, toStored, type CountryCode } from "../phone";

function Flag({ code }: { code: string }) {
  return (
    <img
      className="phone-flag"
      src={`/flags/${code.toLowerCase()}.svg`}
      width={22}
      height={16}
      alt=""
      loading="lazy"
      onError={(e) => ((e.currentTarget as HTMLImageElement).style.visibility = "hidden")}
    />
  );
}

/**
 * Phone number field with a country flag picker and live formatting.
 * `value` / `onChange` use the international form, e.g. "+91 98765 43210".
 */
export default function PhoneInput({
  id,
  value,
  onChange,
  required,
  ariaLabel,
}: {
  id: string;
  value: string;
  onChange: (value: string) => void;
  required?: boolean;
  ariaLabel?: string;
}) {
  const fallback = useMemo(localeCountry, []);
  const initial = useMemo(() => fromStored(value, fallback), []); // eslint-disable-line react-hooks/exhaustive-deps
  const [country, setCountry] = useState<CountryCode>(initial.country);
  const [national, setNational] = useState(initial.national);
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const lastEmitted = useRef(value);
  const rootRef = useRef<HTMLDivElement>(null);
  const searchRef = useRef<HTMLInputElement>(null);
  const listRef = useRef<HTMLUListElement>(null);

  // The parent changed the value from outside (form loaded, reset, edit started): re-read it.
  useEffect(() => {
    if (value === lastEmitted.current) return;
    lastEmitted.current = value;
    const next = fromStored(value, fallback);
    setCountry(next.country);
    setNational(next.national);
  }, [value, fallback]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  const options = countryOptions();
  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase().replace(/^\+/, "");
    if (!q) return options;
    return options.filter((c) => c.name.toLowerCase().includes(q) || c.code.toLowerCase() === q || c.dial.startsWith(q));
  }, [query, options]);

  useEffect(() => {
    if (open) {
      setActive(0);
      searchRef.current?.focus();
    }
  }, [open, query]);

  useEffect(() => {
    listRef.current?.children[active]?.scrollIntoView?.({ block: "nearest" });
  }, [active]);

  const emit = (c: CountryCode, typed: string) => {
    const stored = toStored(c, typed);
    lastEmitted.current = stored;
    onChange(stored);
  };

  const onType = (raw: string) => {
    const shown = new AsYouType(country).input(raw);
    setNational(shown);
    emit(country, shown);
  };

  const pick = (c: CountryCode) => {
    setCountry(c);
    setOpen(false);
    setQuery("");
    emit(c, national);
  };

  const onSearchKey = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown") {
      e.preventDefault();
      setActive((a) => Math.min(a + 1, filtered.length - 1));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (filtered[active]) pick(filtered[active].code);
    } else if (e.key === "Escape") {
      setOpen(false);
    }
  };

  const current = options.find((c) => c.code === country);
  const digitCount = national.replace(/[^\d]/g, "").length;
  const valid = digitCount > 0 && isValidPhoneNumber(national, country);
  const showInvalid = digitCount >= 4 && !valid;

  return (
    <div className="phone-input" ref={rootRef}>
      <div className={`phone-row${showInvalid ? " phone-row-invalid" : ""}${valid ? " phone-row-valid" : ""}`}>
        <button
          type="button"
          className="phone-country-btn"
          aria-haspopup="listbox"
          aria-expanded={open}
          aria-label={`Country: ${current?.name || country}, +${current?.dial}. Change country`}
          onClick={() => setOpen((o) => !o)}
        >
          <Flag code={country} />
          <span>+{current?.dial}</span>
          <span aria-hidden="true" className="phone-caret">▾</span>
        </button>
        <input
          id={id}
          type="tel"
          inputMode="tel"
          autoComplete="tel-national"
          required={required}
          aria-label={ariaLabel}
          aria-invalid={showInvalid}
          aria-describedby={`${id}-hint`}
          value={national}
          placeholder="Phone number"
          onChange={(e) => onType(e.target.value)}
        />
      </div>

      {open && (
        <div className="phone-popover">
          <input
            ref={searchRef}
            className="phone-search"
            type="search"
            placeholder="Search country or code"
            aria-label="Search country"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={onSearchKey}
          />
          <ul ref={listRef} role="listbox" className="phone-list" aria-label="Countries">
            {filtered.length === 0 && <li className="phone-empty">No matching country</li>}
            {filtered.map((c, i) => (
              <li
                key={c.code}
                role="option"
                aria-selected={c.code === country}
                className={`phone-option${i === active ? " active" : ""}${c.code === country ? " selected" : ""}`}
                onMouseEnter={() => setActive(i)}
                onMouseDown={(e) => {
                  e.preventDefault();
                  pick(c.code);
                }}
              >
                <Flag code={c.code} />
                <span className="phone-option-name">{c.name}</span>
                <span className="muted">+{c.dial}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div id={`${id}-hint`} className="phone-hint" aria-live="polite">
        {valid && <span className="phone-ok">✓ Valid number for {current?.name}</span>}
        {showInvalid && <span className="phone-bad">Enter a valid {current?.name} number</span>}
      </div>
    </div>
  );
}
