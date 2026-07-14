# Design System — Therapy Notes Summarizer

The interface is built for clinicians documenting sensitive therapy sessions.
The register is **product** (the design serves the tool) and the chosen style
is **Accessible & Ethical**: calm, high-contrast, keyboard-friendly, and free of
the "AI app" clichés (no neon, no purple/pink gradients, minimal motion).

All tokens live in [`frontend/src/index.css`](frontend/src/index.css) as CSS
variables and reusable classes. Use them; do not hand-roll new colors or fonts
per component.

---

## Scene

> A therapist in a clinic office, on a laptop or desktop in daytime ambient
> light, reviewing a session between appointments. The mood is focused and
> reassuring, not flashy. Light theme, generous spacing, nothing that competes
> with the clinical content.

This forces a **light**, calm interface rather than the reflexive "dark tech"
look.

---

## Color

Calm cyan/teal + health green on a tinted-neutral background. Strategy:
**restrained** — tinted neutrals with one primary and one positive accent.

| Token | Value | Use |
| --- | --- | --- |
| `--primary` | `#0891B2` (cyan-600) | Brand, header bar, primary buttons, active nav |
| `--primary-dark` | `#0E7490` (cyan-700) | Primary hover |
| `--secondary` | `#22D3EE` (cyan-400) | Focus rings, highlights |
| `--accent` | `#059669` (emerald-600) | Positive actions, download buttons, "ready" status |
| `--text` | `#164E63` (cyan-900) | Primary text (≥ 4.5:1 on light surfaces) |
| `--muted` | `#475569` (slate-600) | Secondary text (meets contrast for body) |
| `--surface` | `#FFFFFF` | Cards, sidebar, inputs |
| `--app-bg` | `#F4FBFD` | App background (tinted toward brand hue) |
| `--border` | `#D7E7EC` | Card/input borders |

Neutrals are tinted toward the brand hue; avoid pure `#000`/`#fff` for text.

---

## Typography

- **Figtree** for UI and headings; **Noto Sans** fallback. Both convey a clean,
  trustworthy, medical tone.
- Headings: weight 700–800, slight negative tracking (`-0.01em`).
- Body: 16px minimum, line-height 1.6, weight 400–500.
- Hierarchy via scale + weight contrast (h1 2rem/800 → body 1rem/400).

---

## Layout & components

Implemented as React components (`frontend/src/components/`) + CSS classes
(`frontend/src/index.css`):

- **Header bar** (`<Header>` / `.page-header`) — solid primary bar with title +
  subtitle and a small inline SVG mark. One per page.
- **Cards** (`.card`) — white surface, 1px border, 14px radius, soft shadow.
  Used for the login panel, dashboard tiles, and status. Never nest cards.
- **Metrics** (`.metric`) — bordered KPI cards for the dashboard row.
- **Eyebrow** (`.eyebrow`) — uppercase primary label above section titles.
- **Buttons** (`.btn` + `.btn-primary` / `.btn-secondary` / `.btn-accent`) —
  44px min height, focus-visible rings, hover color shift only.
- **Segmented control** (`.segmented`) — for view tabs (Transcript, Summary).
- **Sidebar** (`<Sidebar>`) — white surface, logo, signed-in user, nav links
  (active = primary fill), shared file input, sign-out.
- Content width capped (~1080px) with generous vertical rhythm.

---

## Motion

Minimal. Color/opacity transitions only (150–220ms ease). No layout animation,
no bounce. `prefers-reduced-motion` disables all transitions.

---

## Accessibility (priority 1)

- Contrast ≥ 4.5:1 for body text; large header text ≥ 3:1.
- Visible focus rings (3px `--secondary`) on buttons, inputs, and radios.
- Labels on all inputs; icon-only buttons carry `help`/`aria` text.
- 44×44px effective touch targets via button padding.
- Keyboard order matches visual order; `reduced-motion` respected.

---

## Anti-patterns (do not introduce)

- Bright neon colors or motion-heavy animation.
- AI purple/pink gradients (the previous `#300070` header — removed).
- Gradient text, side-stripe accent borders, decorative glassmorphism.
- Emojis used as primary iconography (prefer SVG/Lucide-style marks).
- Nested cards or wrapping every element in a container.

---

## Login / auth UX

`frontend/src/pages/Login.tsx` renders a single centered card: brand header,
eyebrow, welcome line, username + password fields inside a form, full-width
primary "Sign in" button, and inline error on failure. It calls
`POST /api/login`; the backend validates `APP_USERNAME` / `APP_PASSWORD` and
returns a token stored by `auth.tsx` in `localStorage`. Sign-out lives at the
bottom of the sidebar. This is a demo gate; for production verify the token on
each backend request and integrate a real identity provider.
