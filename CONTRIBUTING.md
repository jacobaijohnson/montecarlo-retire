# Contributing to Monte Carlo Retire

Welcome! This guide helps you contribute effectively to the Monte Carlo Retire project.

---

## Table of Contents

- [Getting Started](#getting-started)
- [Project Structure](#project-structure)
- [Help System](#help-system)
- [Code Style](#code-style)
- [Testing](#testing)
- [Submitting Changes](#submitting-changes)

---

## Getting Started

```bash
# Clone and setup
git clone <repository-url>
cd retire

# Install dependencies (creates .venv automatically)
python3 run.py --setup

# Run the app
python3 run.py          # Both API + UI
python3 run.py ui       # UI only
python3 run.py api      # API only

# Run tests
python3 run.py --test
```

---

## Project Structure

```
retire/
├── src/retire/           # Core engine & API
│   ├── api/              # FastAPI REST endpoints
│   ├── auth/             # Authentication (JWT, API keys, WebAuthn)
│   ├── db/               # Database models & repositories
│   ├── engine/           # Simulation engines
│   ├── models/           # Pydantic domain models
│   └── data/             # Tax brackets and financial data
├── ui_pages/             # Streamlit UI pages (modular)
│   ├── help_tooltips.py  # ⭐ Centralized help system
│   ├── overview.py
│   ├── scenario_editor.py
│   ├── simulation_runner.py
│   └── ...
├── ui/                   # UI components and utilities
├── tests/                # Test suite (1269 tests)
├── utils/                # Shared utilities
├── streamlit_app.py      # Main Streamlit entry point
└── run.py                # Quick start script
```

---

## Help System

The help system provides consistent, educational guidance throughout the UI. All help content is centralized in `/ui_pages/help_tooltips.py`.

### Architecture

```
┌─────────────────────────────────────────────────────┐
│                help_tooltips.py                     │
├─────────────────────────────────────────────────────┤
│  TOOLTIPS         │ Field-level help text (25+)    │
│  HELP_SECTIONS    │ In-depth articles (9)          │
│  QUICK_TIPS       │ Context-aware tips (5 contexts)│
│  GLOSSARY         │ Financial terms (19)           │
├─────────────────────────────────────────────────────┤
│  Helper Functions:                                  │
│  • show_help_expander()                            │
│  • show_contextual_help()                          │
│  • show_first_time_banner()                        │
│  • show_glossary()                                 │
│  • get_tooltip()                                   │
└─────────────────────────────────────────────────────┘
```

### Using the Help System

#### 1. Import the Module

```python
from ui_pages.help_tooltips import (
    TOOLTIPS,
    show_help_expander,
    show_contextual_help,
    show_first_time_banner,
    show_glossary,
    get_tooltip,
)
```

#### 2. Add Tooltips to Input Fields

```python
# Use the TOOLTIPS dictionary directly
st.number_input(
    "Expected Return %",
    min_value=1.0,
    max_value=15.0,
    value=7.0,
    help=TOOLTIPS["expected_return"]  # ← Adds hover tooltip
)

# Or use the helper function
st.slider(
    "Withdrawal Rate %",
    help=get_tooltip("withdrawal_rate")
)
```

#### 3. Show Expandable Help Sections

```python
# Display an in-depth help article in an expander
show_help_expander("monte_carlo")  # Shows "What is Monte Carlo Simulation?"

# Available section keys:
# - "getting_started"
# - "account_types"
# - "withdrawal_strategies"
# - "monte_carlo"
# - "roth_conversions"
# - "social_security"
# - "inflation"
# - "sequence_risk"
# - "tax_planning"
```

#### 4. Show Context-Aware Quick Tips

```python
# At the top of a page, show relevant tips
show_contextual_help("simulation")

# Available contexts:
# - "overview"
# - "settings"
# - "simulation"
# - "planning"
# - "stress_test"
```

#### 5. Welcome Banner for New Users

```python
def render_my_page():
    # Show dismissible welcome banner (only appears once)
    show_first_time_banner()

    # Rest of page...
```

#### 6. Display Glossary

```python
# Show full glossary in an expander
show_glossary()
```

### Adding New Help Content

#### Adding a New Tooltip

Edit `ui_pages/help_tooltips.py`:

```python
TOOLTIPS = {
    # ... existing tooltips ...

    # Add your new tooltip
    "my_new_field": (
        "Explanation of what this field does. Keep it concise but helpful. "
        "Include practical guidance like ranges or recommendations."
    ),
}
```

#### Adding a New Help Section

```python
HELP_SECTIONS = {
    # ... existing sections ...

    "my_new_topic": {
        "title": "🆕 My New Topic",
        "content": """
### Understanding My New Topic

**What It Is:**
Explanation of the concept...

**Why It Matters:**
- Point 1
- Point 2
- Point 3

**Example:**
```
Code or data example here
```

**Recommendations:**
Practical advice for the user...
        """,
    },
}
```

#### Adding Context-Specific Tips

```python
QUICK_TIPS = {
    # ... existing contexts ...

    "my_new_page": [
        "💡 First helpful tip for this page",
        "📊 Second tip with practical guidance",
        "⚠️ Warning or caution tip",
        "✅ Best practice recommendation",
    ],
}
```

#### Adding Glossary Terms

```python
GLOSSARY = {
    # ... existing terms ...

    "New Term": "Clear, concise definition of the term.",
}
```

### Help System Best Practices

1. **Keep tooltips concise** - 1-3 sentences max. Link to help sections for details.

2. **Use consistent tone** - Friendly but professional. Avoid jargon.

3. **Include practical values** - Give ranges, examples, typical values.

4. **Add context** - Explain *why* something matters, not just *what* it is.

5. **Update when adding features** - New fields should always have tooltips.

6. **Test on mobile** - Tooltips and expanders should work on small screens.

### Example: Complete Page with Help

```python
"""Example page demonstrating help system integration."""

import streamlit as st
from ui_pages.help_tooltips import (
    TOOLTIPS,
    show_help_expander,
    show_contextual_help,
    show_first_time_banner,
)


def render_example_page(scenario):
    # Welcome banner for first-time users
    show_first_time_banner()

    st.header("📊 Example Page")

    # Context-aware quick tips
    show_contextual_help("settings")

    # Input with tooltip
    value = st.number_input(
        "Expected Return %",
        min_value=1.0,
        max_value=15.0,
        value=7.0,
        help=TOOLTIPS["expected_return"]
    )

    # In-depth help for complex topics
    show_help_expander("monte_carlo")

    # Rest of page...
```

---

## Code Style

### Python

- **Type hints** - Use type hints for function signatures
- **Docstrings** - Google-style docstrings for public functions
- **Line length** - 100 characters max
- **Imports** - Group: stdlib, third-party, local. Use `from __future__ import annotations`

```python
"""Module docstring explaining purpose."""

from __future__ import annotations

from typing import Optional

import streamlit as st

from ui_pages.help_tooltips import TOOLTIPS


def my_function(
    value: float,
    optional_param: Optional[str] = None,
) -> dict:
    """Brief description of function.

    Args:
        value: Description of value parameter
        optional_param: Description of optional parameter

    Returns:
        Description of return value
    """
    pass
```

### Streamlit Pages

- Keep pages in `ui_pages/` directory
- Each page should be a single `render_*()` function
- Import help system and use tooltips on all inputs
- Use `st.expander()` for optional/advanced settings

---

## Testing

```bash
# Run all tests
python3 run.py --test

# Run specific test file
python3 run.py --test -k "test_scenario"

# Run with coverage
python3 run.py --test --cov=retire

# Run with verbose output
python3 run.py --test -v
```

### Test Categories

| Category | Location | Description |
|----------|----------|-------------|
| Unit | `tests/test_*.py` | Core business logic |
| Integration | `tests/test_integration.py` | API workflow tests |
| API | `tests/test_api_*.py` | REST endpoint tests |
| Auth | `tests/test_auth_*.py` | Authentication tests |

### Writing Tests

```python
"""Test module for my feature."""

import pytest
from retire.models.scenario import Scenario


class TestMyFeature:
    """Tests for MyFeature."""

    def test_basic_case(self):
        """Test basic functionality."""
        result = my_function(input_value)
        assert result == expected_value

    def test_edge_case(self):
        """Test edge case handling."""
        with pytest.raises(ValueError):
            my_function(invalid_input)
```

---

## Submitting Changes

### Before Submitting

1. **Run tests** - All tests should pass
   ```bash
   python3 run.py --test
   ```

2. **Check linting** - No lint errors
   ```bash
   ruff check .
   ```

3. **Update help content** - Add tooltips for new fields

4. **Update documentation** - README, GETTING_STARTED if needed

### Commit Message Format

```
[component] Brief description of change

Longer description if needed explaining:
- Why the change was made
- What was changed
- Any breaking changes or migration notes

Test Plan:
- How the change was tested
- Any manual testing steps
```

### Code Review Checklist

- [ ] Tests pass
- [ ] No lint errors
- [ ] Help tooltips added for new inputs
- [ ] Documentation updated
- [ ] No hardcoded secrets or PII
- [ ] Works on mobile (if UI change)

---

## Questions?

- Check existing code for patterns
- Review `docs/MULTI_EXPERT_CODE_REVIEW.md` for architecture
- Look at `GETTING_STARTED.md` for setup issues
