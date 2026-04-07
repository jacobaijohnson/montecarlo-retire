# Test Suite

Comprehensive test suite for Monte Carlo Retire covering the simulation engine, financial calculations, REST API, authentication, and frontend UI.

## Running Tests

**Backend** (from inside the container or with dependencies installed):

```bash
pytest tests/ -v
```

**Frontend** (from the `frontend/` directory):

```bash
pnpm test
```

## Backend Test Files

| File | Coverage |
| :--- | :--- |
| `test_models.py` | Pydantic model validation and computed properties |
| `test_tax_engine.py` | Federal, state, capital gains, NIIT, Social Security taxation |
| `test_rmd.py` | Required Minimum Distribution calculations (SECURE 2.0) |
| `test_social_security.py` | AIME, PIA, bend points, spousal and survivor benefits |
| `test_withdrawal_strategies.py` | All five withdrawal strategy implementations |
| `test_simulator.py` | Core simulation engine: accumulation, distribution, edge cases |
| `test_monte_carlo.py` | Monte Carlo return generation and statistical validation |
| `test_historical.py` | Historical data bootstrap and S&P 500 projections |
| `test_api_scenarios.py` | REST API CRUD operations for scenarios |
| `test_api_simulations.py` | Simulation endpoint integration tests |
| `test_auth_api.py` | Authentication API endpoints |
| `test_auth_service.py` | Auth service: password hashing, JWT, sessions |
| `test_better_auth.py` | Better Auth JWKS integration tests |
| `test_access_control.py` | Role-based access control enforcement |
| `test_architecture.py` | Architectural invariants and module boundaries |
| `test_e2e_simulation.py` | End-to-end simulation lifecycle tests |

## Frontend Test Files

Frontend tests are in `frontend/tests/` and use Jest with React Testing Library:

| File | Coverage |
| :--- | :--- |
| `login.test.tsx` | Login form validation, submission, error handling |
| `register.test.tsx` | Registration with invite codes |
| `forgot-password.test.tsx` | Password reset request flow |
| `reset-password.test.tsx` | Token-based password reset |
| `settings.test.tsx` | Settings page and change password |
| `db-pool.test.ts` | Shared database pool singleton |
| `security-headers.test.ts` | Security headers in Next.js config |
| `error-boundaries.test.tsx` | Error boundaries and 404 page |
| `email-console.test.ts` | Console-based password reset link logging |
| `dockerfile-healthcheck.test.ts` | Docker HEALTHCHECK instructions |
| `dependency-hygiene.test.ts` | Package.json correctness |
| `gitignore.test.ts` | .gitignore coverage |

## Fixtures

Shared fixtures are defined in `conftest.py` (engine fixtures) and `conftest_auth.py` (authentication fixtures). These provide pre-configured scenarios, tax engines, calculators, database sessions, and authenticated users.
