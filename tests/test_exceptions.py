"""Behavioral tests for retire.exceptions.

Refs: Backend review §Coverage gaps; post-P1.3 fix; Plan Phase 8.2d
"""

import pytest

from retire.exceptions import (
    AgeValidationError,
    ExternalServiceError,
    InvalidFilingStatusError,
    InvalidStateError,
    OllamaError,
    RetireError,
    SimulationError,
    TaxCalculationError,
    ValidationError,
)


# ---------------------------------------------------------------------------
# All public exception classes
# ---------------------------------------------------------------------------

ALL_EXCEPTIONS = [
    RetireError,
    ValidationError,
    AgeValidationError,
    SimulationError,
    ExternalServiceError,
    OllamaError,
    TaxCalculationError,
    InvalidFilingStatusError,
    InvalidStateError,
]


# ---------------------------------------------------------------------------
# test_each_exception_has_unique_class_name
# ---------------------------------------------------------------------------

def test_each_exception_has_unique_class_name():
    """Every exception class must have a distinct __name__."""
    names = [cls.__name__ for cls in ALL_EXCEPTIONS]
    assert len(names) == len(set(names)), (
        f"Duplicate exception class names found: {names}"
    )


# ---------------------------------------------------------------------------
# Hierarchy
# ---------------------------------------------------------------------------

class TestExceptionHierarchy:
    def test_all_inherit_from_retire_error(self):
        for cls in ALL_EXCEPTIONS:
            if cls is RetireError:
                continue
            assert issubclass(cls, RetireError), (
                f"{cls.__name__} does not inherit from RetireError"
            )

    def test_validation_error_hierarchy(self):
        assert issubclass(AgeValidationError, ValidationError)
        assert issubclass(ValidationError, RetireError)

    def test_external_service_error_hierarchy(self):
        assert issubclass(OllamaError, ExternalServiceError)
        assert issubclass(ExternalServiceError, RetireError)

    def test_tax_error_hierarchy(self):
        assert issubclass(InvalidFilingStatusError, TaxCalculationError)
        assert issubclass(InvalidStateError, TaxCalculationError)
        assert issubclass(TaxCalculationError, RetireError)


# ---------------------------------------------------------------------------
# RetireError.__str__ works correctly
# ---------------------------------------------------------------------------

class TestRetireErrorStrRepresentation:
    def test_str_with_message_arg(self):
        """str(RetireError('msg')) must return 'msg'."""
        err = RetireError("something went wrong")
        assert str(err) == "something went wrong"

    def test_str_empty_message(self):
        err = RetireError("")
        assert str(err) == ""

    def test_str_subclass_inherits_behaviour(self):
        """Subclasses must produce the correct str without additional logic."""
        err = ValidationError("bad input")
        assert str(err) == "bad input"

    def test_str_simulation_error(self):
        err = SimulationError("simulation failed")
        assert str(err) == "simulation failed"

    def test_retire_error_is_catchable_as_exception(self):
        with pytest.raises(RetireError):
            raise RetireError("test")

    def test_subclass_is_catchable_as_retire_error(self):
        with pytest.raises(RetireError):
            raise OllamaError("ollama down")


# ---------------------------------------------------------------------------
# post-P1.3: test_str_overrides_removed_no_op_was_dropped
# ---------------------------------------------------------------------------

@pytest.mark.xfail(
    reason="post-P1.3: redundant __str__ overrides not yet removed from subclasses. "
           "Each subclass has its own __str__ that duplicates RetireError.__str__. "
           "Post-fix should remove them, leaving only the base class definition.",
    strict=True,
)
def test_str_overrides_removed_no_op_was_dropped():
    """
    Post-P1.3: Only RetireError should define __str__. Subclasses that merely
    duplicate the base logic (self.message if hasattr(...) else super().__str__())
    should have their __str__ removed to avoid confusion and fragility.
    """
    subclasses_with_str = [
        cls for cls in ALL_EXCEPTIONS
        if cls is not RetireError and "__str__" in cls.__dict__
    ]
    assert subclasses_with_str == [], (
        f"These subclasses still have redundant __str__ overrides (should be removed): "
        f"{[c.__name__ for c in subclasses_with_str]}"
    )


# ---------------------------------------------------------------------------
# Instantiation sanity
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("cls", ALL_EXCEPTIONS)
def test_each_exception_can_be_instantiated(cls):
    """Every exception class must be constructable with a message string."""
    err = cls("test message")
    assert isinstance(err, Exception)
    assert "test message" in str(err)


@pytest.mark.parametrize("cls", ALL_EXCEPTIONS)
def test_each_exception_can_be_raised_and_caught(cls):
    """Every exception must be raise-able and catch-able."""
    with pytest.raises(cls):
        raise cls("error")


# ---------------------------------------------------------------------------
# No .message attribute confusion
# ---------------------------------------------------------------------------

def test_retire_error_has_no_message_attribute_by_default():
    """
    RetireError.__str__ guards with hasattr(self, 'message') but BaseException
    does not set .message. Confirm the guard falls through to super().__str__()
    which correctly returns the args string.
    """
    err = RetireError("direct message")
    assert not hasattr(err, "message"), (
        "RetireError should not expose a .message attribute; "
        "use str(err) or err.args[0] instead"
    )
    assert str(err) == "direct message"
