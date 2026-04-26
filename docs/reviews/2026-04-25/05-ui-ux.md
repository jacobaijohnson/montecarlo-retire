# UX / UI Design Review

**Reviewer:** Opus 4.7. Counts: 8 critical / 15 high / 17 medium / 17 low/nits.

**Executive summary:** Competent, **engineering-led MVP** built on a clean shadcn-style design system, but reads as a *settings-dense calculator* rather than a *retirement coaching product*. Biggest gap between **sophistication of the underlying simulation** (Monte Carlo, regime-switching, Roth conversions, guardrails) and **bluntness of the UI exposing it** — raw decimals (`0.07`), dumped JSON (`<pre>{JSON.stringify(...)}`), and a six-step wizard that asks for `Return Std Dev` from someone who just wanted to know "can I retire at 62?". IA reasonable for a CRUD-flavored tool, but workflows don't connect: scenario → simulate → compare → stress test → advisor → report are six independent pages. Visual design is polished, but the chart and microcopy work — the surfaces where users actually decide about life savings — is underdeveloped, and the dark-only theme + low-contrast `text-muted-foreground` choices put it below WCAG in places. Trust signals (disclaimers, methodology, demo-mode treatment) inconsistent.

---

## Critical UX Issues

- **C1.** Raw decimals exposed as user-facing inputs for percentages — `scenarios/new/page.tsx:504,519,533,547`, `scenarios/[id]/edit/page.tsx:217-300`, `admin/settings/page.tsx:589` (`sim_default_return = "0.07"`). Label literally says "*e.g., 0.07 = 7%*" — a red flag the team noticed but instructed around. Off-by-100 risk on the most consequential numbers.
- **C2.** No "can I retire?" headline answer — `(dashboard)/scenarios/page.tsx`, `scenarios/[id]/simulate/page.tsx`. Most important number ("yes, plan succeeds 87%") hidden 4 metric cards into the third panel.
- **C3.** Sidebar IA mislabels home and conflates concepts — `sidebar.tsx:25-55`. `Dashboard` links to `/scenarios` (a list page). `Stress Test` is conceptually a *kind of simulation*, not a sibling of the dashboard. `Report` is an *output*. Six sibling top-level features make every interaction feel like "go pick a scenario again from a chip list."
- **C4.** "Demo mode" mock data is indistinguishable from real data — `(dashboard)/scenarios/page.tsx:29-75` ships `MOCK_SCENARIOS` as truth. No banner, no badge.
- **C5.** AI Advisor has zero compliance scaffolding — `(dashboard)/advisor/page.tsx`. Chat returns Ollama text directly with no disclaimer, no "not financial advice," no source attribution, no confidence/grounding signals.
- **C6.** Browser back / unsaved changes lose all wizard data — `scenarios/new/page.tsx`, `scenarios/[id]/edit/page.tsx`. All form state in `useState`; no `beforeunload`, no draft autosave, no localStorage.
- **C7.** Delete confirmation is single-click "Confirm" with no escape — `(dashboard)/scenarios/page.tsx:135-152`. Click 🗑, trash morphs into red `Confirm`. No Cancel, no "are you sure", no undo. Same for `admin/users/page.tsx:233` `window.confirm`.
- **C8.** Fan chart's percentile bands are visually wrong — `components/charts/balance-fan-chart.tsx:79-117`. Inner percentiles "punch out" via overlay `fill="hsl(var(--background))"`. Bands un-stacked; legend shows percentiles as if independent series rather than upper bounds of bands.

## High-Priority UX Issues

- H1. Wizard steps unbalanced; most important step (Financial Parameters) is lightest.
- H2. Scenario name asked twice; primary person `name` defaults to empty.
- H3. Spouse toggle wires UX backward (full step even when single).
- H4. Accounts UX deeply lacking — no owner selector, employer match invisible, no HSA/Roth explainer, silent validation.
- H5. Return-model selector exposes 7 options with no guidance.
- H6. Stress-test results are educational only — no actual stress-test executed against user's plan.
- H7. Analytics page is a JSON viewer (`<pre>{JSON.stringify(...)}</pre>` for sensitivity, tax, what-if).
- H8. Compare results table doesn't visually compare (no bars, no winner highlight, no chart).
- H9. Forms validate at the wrong moment — `Next` never disabled; step 2 has no validation; invalid birth dates pass through.
- H10. Settings tab navigation inconsistent (vertical pill list vs horizontal underline tabs vs outline button row).
- H11. Color choices fail contrast in dark mode — `globals.css:25-43`. `app/layout.tsx:20` has hardcoded `className="dark"`.
- H12. AI Advisor has no input-side guidance, no prompt suggestions persistence (example prompts not clickable; switching scenarios wipes conversation).
- H13. Edit page does not warn about destroying simulation history.
- H14. The 'Filter' tab row in admin lacks a count.
- H15. Reset Password modal accessibility issues — custom modal, no focus trap, no `role="dialog"`/`aria-modal`, escape doesn't dismiss.

## Medium UX Issues

- M1. Currency input UX hostile (no `$`, no thousand-separator, no `inputMode="decimal"`).
- M2. `Birth Date` defaults to 1970-01-01.
- M3. State of residence is free-text input.
- M4. SS Claiming Age numeric input lacks bounds; opaque label.
- M5. Empty states are formulaic and don't guide.
- M6. Loading states use spinners instead of skeletons.
- M7. Number formatting isn't compact for headline metrics ($1,250,000 vs $1.25M).
- M8. Print stylesheet is half-implemented.
- M9. Sidebar has no hover tooltips when collapsed.
- M10. Logout button has no confirmation when there are unsaved drafts.
- M11. Comparison's batchRun is hardcoded to 5000 sims.
- M12. Stress-test card color logic misleading (COVID Crash colored green by cumulative return).
- M13. No keyboard shortcuts (cmd+k, n for new, etc.).
- M14. No breadcrumbs anywhere.
- M15. Mobile collapse behavior unspecified (no hamburger drawer below md:).
- M16. Form labels not `htmlFor`-associated.
- M17. Region/landmark/skip-link absent.

## Low / Nits

- N1. "Last Updated" lacks relative time.
- N2. Account row formats `traditional_401k` → "traditional 401k" (lowercase) via `replace(/_/g, " ")`.
- N3. Setup footer is single line, missing version/source/copyright.
- N4. Brand name inconsistency: `RetirePlan` / `Monte Carlo Retire` / `app_name` setting.
- N5. "Forgot password?" link is `text-xs` and `text-muted-foreground` (easy to miss).
- N6. Login error clears on every keystroke (jittery).
- N7. Success rate `text-2xl font-bold` standalone — `87%` of *what* not obvious.
- N8. Wizard "Step 1 of 6: Basic Info" `:` separator + Card title repeats "Basic Information."
- N9. Return models selector missing `(Recommended)` badge.
- N10. Lucide icon semantic mismatches.
- N11. Invite codes shown but not click-to-copy.
- N12. Reset Password modal lacks autofocus on New Password.
- N13. Favicon / app icon unverified.
- N14. Auth-store flash of unauthenticated content.
- N15. Number-input arrow controls jump 0.07 → 0.08 (1% absolute return).
- N16. `formatPercent` always 1 decimal (87.0% vs 87%).
- N17. `cn("", className)` cosmetic.

---

## Strategic Design Recommendations

- **S1.** Pivot IA from CRUD to "Plan Workspace" — `/scenarios/[id]/{overview,inputs,simulation,stress-test,compare,advisor,report}` as sub-tabs.
- **S2.** Build real number-input design-system primitives — `<MoneyInput>`, `<PercentInput>`, `<AgeInput>`, `<DateInput>`.
- **S3.** Add "Plain English Mode" / Beginner Mode for advanced options like Antithetic Variates, Block Bootstrap.
- **S4.** Build a results-first dashboard page with headline answer + bullets.
- **S5.** Design a charts package — drawdown, cash-flow waterfall, glide path, tax breakdown, side-by-side small multiples, tornado chart.
- **S6.** Trust & compliance design pass — persistent footer, methodology page, AI provenance, demo-mode banner, privacy notice.
- **S7.** Onboarding & first-run flow — 60-second walkthrough → instant simulation → "Make this more accurate."

---

## Highest-ROI investment

Not new features — IA refactor (S1), number-input primitives (S2), charts/results pass (S4–S5).
