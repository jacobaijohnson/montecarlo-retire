# Frontend Review

**Reviewer:** Opus 4.7. Counts: 4 critical / 11 high / 14 medium / 12 low.

**Stack:** Next.js 15 (App Router) + React 19 + TypeScript, TanStack Query, Zustand, Better Auth, Axios, Recharts, Tailwind v4, `pg` (PostgreSQL).

**Architecture pattern:** Next.js BFF — has its own `/api/*` route handlers (admin, profile, invites, setup) that talk to PostgreSQL directly, **and** proxies a separate FastAPI backend via Axios. Better Auth handles sessions; the API client mints a short-lived JWT per request and forwards it to FastAPI.

**Overall:** Well-organized with sensible component primitives (shadcn-style) and clean React Query usage. Serious security defects in Demo Mode (forgeable admin sessions, weak CSP, env-based bypasses still wired into the auth-store), a rewrite/proxy collision that can leak the FastAPI backend through the Next BFF, and several correctness bugs in form/number handling. Scenarios list is still backed by hard-coded mock data.

---

## Critical

1. **`frontend/src/app/api/auth/demo-login/route.ts:48-54` — Forgeable demo admin session (privilege escalation).** `demo-session` cookie is `httpOnly: false` and stores raw user JSON; `demo-session/route.ts:14-29` and `profile/route.ts:14-22` `JSON.parse` and trust it. With `DEMO_MODE=true` any unauth client can `document.cookie='demo-session={"id":"x","role":"admin"}'` and hit any admin endpoint. PATCH/DELETE handlers return `{ success: true, demo: true }` with no auth check.
2. **`frontend/next.config.js:6-13` — Rewrite proxies *all* unmatched `/api/*` to FastAPI (BFF/backend collision).** Catch-all `/api/:path*` → `${NEXT_PUBLIC_API_URL}/api/:path*`. Any deleted/renamed local route falls through to backend. Client can call `/api/v1/auth/setup/create-admin` directly with a 1-char password and bypass BFF validation.
3. **`frontend/next.config.js:50` — CSP allows `'unsafe-inline' 'unsafe-eval'` in `script-src`.** Effectively neuters CSP. Combined with `style-src 'self' 'unsafe-inline'` and no nonces, an injected `<script>` runs.
4. **`frontend/src/lib/auth.ts:159-161` — HTML email injection / stored-XSS via `user.name` in password-reset email.** `sendResetPassword` builds HTML by string-interpolating `${user.name}` and `${url}` into `<p>` and `<a href="${url}">`. Better Auth allows arbitrary `name`.

## High

5. **`frontend/src/app/(dashboard)/scenarios/page.tsx:29-75,158` — Production renders hard-coded mock data.** `MOCK_SCENARIOS` shipped as truth; `useScenarios` never called. Buttons "Copy"/"Delete confirm" just toggle local state.
6. **`scenarios/new/page.tsx:511-571` and `[id]/edit/page.tsx:223-298` — `parseFloat(e.target.value)` with no fallback yields `NaN`.** Clearing "Expected Return" stores `NaN`, then `(formData.expected_return * 100).toFixed(1)` shows `"NaN%"` and request body sends `null`. Person fields use `parseInt(...) || 65` (can't type 0).
7. **`src/lib/store/auth-store.ts:137-148` and `components/layout/sidebar.tsx:200` — Logout doesn't clear React Query cache or per-user state.** Second user sees previous user's data; `staleTime: 60s` queries don't refetch.
8. **`src/lib/api/client.ts:24-39` — Token fetched on every request (latency, races, no cancellation).** Interceptor awaits `authClient.token()` per call — extra round-trip + new JWT each time. No `signal` plumbing.
9. **`src/lib/api/endpoints.ts:72-78` — `EventSource` for `runStream` cannot send `Authorization` header.** Cross-origin SSE has no auth; either endpoint is unauthenticated server-side or it's broken. No cancellation either.
10. **`src/lib/auth.ts:148-150,297-304` — Module-load side effects + `BETTER_AUTH_SECRET` may be undefined.** `betterAuth({ secret: process.env.BETTER_AUTH_SECRET })` constructed at import; `void bootstrapAdmin()` fires on first import including during `next build`.
11. **`components/layout/providers.tsx:14-35` and `(dashboard)/layout.tsx:14-28` — Stacked auth gates; "logged-out" users flash chrome / spinner forever on backend down.**
12. **`(dashboard)/scenarios/page.tsx:135-151` — Delete "Confirm" doesn't delete.** Trash flips `showConfirmDelete=true`; "Confirm" only flips it back. No `useDeleteScenario().mutate()`.
13. **`src/lib/api/client.ts:45-50` — 401 redirect uses `window.location.href = "/login"` from interceptor.** Full reload from any failing API call; possible infinite loop if `/login` itself 401s.
14. **`src/app/api/auth/demo-login/route.ts:14`, `demo-session/route.ts:10`, `auth-store.ts:55-72,154-165` — Demo branches still execute on the *client*.** Auth store unconditionally tries `/api/auth/demo-*` first on every login and session check.
15. **`src/lib/api/client.ts:12` — 30s timeout kills long AI-advisor and large-N simulations.** `advisor.analyze` and `simulations.run` regularly exceed 30s.

## Medium

16. `lib/utils.ts:8-15` — Currency/locale hard-coded `en-US`/USD; no per-user currency on Scenario type.
17. `scenarios/new/page.tsx:503-509` — Percentages collected as decimals with confusing label ("e.g., 0.07 = 7%"); typo of 7 silently sends 700% returns.
18. `lib/hooks/use-scenarios.ts:5-10` — Query key `["scenarios"]` not user-scoped; no `gcTime: 0`.
19. `(dashboard)/admin/settings/page.tsx:201-229` — `defaultValue` + `onBlur` save on uncontrolled inputs is racy.
20. `(dashboard)/admin/users/page.tsx:88-178` — `ResetPasswordModal` is a raw `<div>`; no focus trap, escape, ARIA.
21. `scenarios/new/page.tsx:75-89` — `addAccount` validation silent; owner hard-coded to `"primary"`.
22. `scenarios/new/page.tsx:139-156,166-261` — Form labels not associated (`htmlFor`/`id`).
23. `components/charts/balance-fan-chart.tsx:46-118` — No accessible alt-text/table; tooltips use `hsl(var(--card))` incorrectly.
24. `(dashboard)/admin/settings/page.tsx:285,335` — Internal links use `<a href>` instead of `<Link>` (full reload).
25. `components/layout/sidebar.tsx:111` — `pathname.startsWith(item.href)` over-matches.
26. `src/app/api/admin/settings/route.ts:152-163` — Settings update is N×N round-trips and not transactional.
27. `scenarios/new/page.tsx:417` — `${acc.balance.toLocaleString()}` mixes `$` with locale; ignores formatCurrency helper.
28. `(dashboard)/stress-test/page.tsx:17-53` — Historical-crisis data has accuracy issues ("Great Depression … ~86% decline" but `[-0.086, -0.249, -0.434, -0.085]` cumulative is ~−65%).
29. `(dashboard)/analytics/page.tsx:34-38,56-60,78-82` — Three panels render `<pre>{JSON.stringify(data, null, 2)}</pre>`.

## Low / Nits

30. `app/layout.tsx:20` — Hard-coded `className="dark"`.
31. `tsconfig.json:3` — `"target": "ES2017"` unnecessarily old.
32. `tsconfig.json:23` — `"exclude": ["tests"]` — tests never type-checked with src.
33. `jest.config.js:13-31` — Inline ts-jest tsconfig duplicates.
34. `src/lib/store/auth-store.ts:114-116` — `(authClient.signUp.email as any)(signUpBody)` to inject `invite_code`.
35. `src/lib/api/client.ts:59-70` — Dead `setTokens`/`getAccessToken`/`clearTokens` exports.
36. `components/charts/balance-fan-chart.tsx:88-93,102-108` — Hack `fill="hsl(var(--background))"` overlay won't work with translucent backgrounds.
37. `(auth)/login/page.tsx:84` — Label "Email or Username" but `type="email"`.
38. `(auth)/forgot-password/page.tsx:46-48` — `setRequestSent(true)` on most errors leaks "valid email" via "network/fetch" path.
39. `(dashboard)/advisor/page.tsx:57` — Markdown rendered as plain text via `whitespace-pre-wrap`.
40. `scenarios/new/page.tsx:54-71` — `filing_status: "married_filing_jointly"` even when `includeSpouse=false`.
41. Big inline switch-step JSX (~700 lines) hurts maintenance and bundle size.

---

## Positive observations

- No `dangerouslySetInnerHTML` usage anywhere in `src/`.
- Password reset uses `Suspense` correctly around `useSearchParams`.
- Security headers (`X-Frame-Options`, `nosniff`, `Referrer-Policy`, `frame-ancestors 'none'`) present.
- React Strict Mode enabled.
- SQL queries throughout `/api/admin/*` parameterized.
- Dockerfile uses non-root user, multi-stage build, healthcheck.
