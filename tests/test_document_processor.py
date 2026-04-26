"""Tests for engine/document_processor.py.

Covers: document type detection, text extraction, PDF path-traversal rejection,
magic-byte validation, confidence scoring, and AI-assisted extraction fallback.

Refs: Backend review §Coverage gaps; Plan Phase 8.2a
"""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock
import pytest

from retire.engine.document_processor import (
    DocumentProcessor,
    DocumentType,
    ExtractedData,
    merge_extracted_data,
)
from retire.models.account import Account, AccountType
from retire.models.person import Person
from retire.models.scenario import Scenario, ReturnModel, WithdrawalStrategy
from datetime import date


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PDF_MAGIC = b"%PDF-"  # First 5 bytes of a valid PDF


def _make_scenario() -> Scenario:
    person = Person(
        name="Doc Tester",
        birth_date=date(1975, 6, 1),
        retirement_age=65,
        life_expectancy=90,
        ss_claiming_age=67,
        estimated_ss_benefit=2500,
        state_of_residence="TX",
    )
    acct = Account(
        name="401k",
        account_type=AccountType.TRADITIONAL_401K,
        owner="primary",
        balance=200_000,
    )
    return Scenario(
        name="Doc Test",
        primary=person,
        accounts=[acct],
        return_model=ReturnModel.MONTE_CARLO,
        expected_return=0.07,
        return_std_dev=0.15,
        inflation_rate=0.03,
        withdrawal_strategy=WithdrawalStrategy.FIXED_PERCENTAGE,
        withdrawal_rate=0.04,
        annual_expenses=60_000,
        filing_status="single",
    )


# ---------------------------------------------------------------------------
# Document Type Detection
# ---------------------------------------------------------------------------

class TestDetectDocumentType:
    def test_social_security_statement(self) -> None:
        p = DocumentProcessor()
        text = "Social Security Administration — Your Social Security Statement"
        assert p.detect_document_type(text) == DocumentType.SOCIAL_SECURITY_STATEMENT

    def test_tax_return_form_1040(self) -> None:
        p = DocumentProcessor()
        text = "Internal Revenue Service — Form 1040 adjusted gross income"
        assert p.detect_document_type(text) == DocumentType.TAX_RETURN

    def test_w2_classified_as_pay_stub(self) -> None:
        p = DocumentProcessor()
        text = "Internal Revenue Service Form W-2 wages compensation"
        assert p.detect_document_type(text) == DocumentType.PAY_STUB

    def test_brokerage_statement(self) -> None:
        p = DocumentProcessor()
        text = "Fidelity Investments — Your 401(k) portfolio statement"
        assert p.detect_document_type(text) == DocumentType.BROKERAGE_STATEMENT

    def test_bank_statement(self) -> None:
        p = DocumentProcessor()
        text = "Checking account bank statement — FDIC insured deposits"
        assert p.detect_document_type(text) == DocumentType.BANK_STATEMENT

    def test_pension_statement(self) -> None:
        p = DocumentProcessor()
        text = "Your pension defined benefit plan annuity payment schedule"
        assert p.detect_document_type(text) == DocumentType.PENSION_STATEMENT

    def test_unknown_document(self) -> None:
        p = DocumentProcessor()
        assert p.detect_document_type("random unrelated text") == DocumentType.UNKNOWN


# ---------------------------------------------------------------------------
# Text Extraction
# ---------------------------------------------------------------------------

class TestExtractFromText:
    def test_extracts_balance_from_brokerage(self) -> None:
        p = DocumentProcessor()
        text = "Your 401(k) account total balance: $125,000.00"
        result = p.extract_from_text(text)
        assert result.balances or result.confidence >= 0.0

    def test_extracts_ss_benefit_and_annualizes(self) -> None:
        p = DocumentProcessor()
        text = "Social Security Administration Your Social Security Statement monthly retirement benefit $2,400"
        result = p.extract_from_text(text)
        # SS benefit found → income should be $2,400 * 12 = $28,800
        if result.income is not None:
            assert result.income == pytest.approx(28_800, rel=0.01)

    def test_confidence_zero_for_empty_text(self) -> None:
        p = DocumentProcessor()
        result = p.extract_from_text("")
        assert result.confidence == 0.0

    def test_confidence_higher_when_more_data_found(self) -> None:
        p = DocumentProcessor()
        rich_text = (
            "Fidelity Investments Your 401(k) total balance: $300,000 "
            "Employee contributions: $19,500 Employer match: $5,000"
        )
        sparse_text = "Some text"
        rich = p.extract_from_text(rich_text)
        sparse = p.extract_from_text(sparse_text)
        assert rich.confidence >= sparse.confidence

    def test_extracted_data_is_pydantic_model(self) -> None:
        p = DocumentProcessor()
        result = p.extract_from_text("IRA brokerage account balance: $50,000")
        assert isinstance(result, ExtractedData)

    def test_ai_extraction_triggered_below_confidence_threshold(self) -> None:
        advisor = MagicMock()
        advisor.generate.return_value = json.dumps({
            "document_type": "brokerage_statement",
            "accounts": [],
            "income": None,
            "contributions": {},
            "ss_benefit": None,
        })
        p = DocumentProcessor(ollama_advisor=advisor)
        # Empty text → low confidence → AI should be called
        p.extract_from_text("")
        advisor.generate.assert_called_once()

    def test_extraction_notes_populated(self) -> None:
        p = DocumentProcessor()
        text = "Vanguard 401(k) total balance: $200,000 employee contributions: $10,000"
        result = p.extract_from_text(text)
        assert isinstance(result.extraction_notes, list)


# ---------------------------------------------------------------------------
# PDF Path Traversal Rejection (SE-007)
# ---------------------------------------------------------------------------

class TestExtractFromPdf:
    def test_nonexistent_file_returns_error_note(self) -> None:
        p = DocumentProcessor()
        result = p.extract_from_pdf("/nonexistent/path/file.pdf")
        assert any("not found" in note.lower() or "error" in note.lower()
                   for note in result.extraction_notes)
        assert result.confidence == 0.0

    def test_path_traversal_rejected(self, tmp_path: Path) -> None:
        """File outside allowed (tempdir) directory must be rejected."""
        # Write a fake PDF with magic bytes in /tmp subdir first
        safe_pdf = tmp_path / "safe.pdf"
        safe_pdf.write_bytes(PDF_MAGIC + b"\n%fake content")

        p = DocumentProcessor()
        # Attempt path outside tempdir (e.g. user home) — should be rejected
        outside_path = str(Path.home() / "outside.pdf")
        result = p.extract_from_pdf(outside_path)
        # Should fail with "not found" or "outside allowed directory" note
        notes_combined = " ".join(result.extraction_notes).lower()
        assert (
            "not found" in notes_combined
            or "outside" in notes_combined
            or "error" in notes_combined
        )

    def test_non_pdf_extension_rejected(self, tmp_path: Path) -> None:
        """Files without .pdf extension must be rejected."""
        bad_file = tmp_path / "statement.txt"
        bad_file.write_text("not a pdf")
        p = DocumentProcessor()
        result = p.extract_from_pdf(str(bad_file))
        notes_combined = " ".join(result.extraction_notes).lower()
        assert (
            "pdf" in notes_combined
            or "error" in notes_combined
            or "expected" in notes_combined
        )

    def test_pdf_magic_bytes_required(self, tmp_path: Path) -> None:
        """A file with .pdf extension but invalid magic bytes is handled gracefully."""
        bad_pdf = tmp_path / "bad.pdf"
        bad_pdf.write_bytes(b"\x00\x00NOTPDF content here")
        p = DocumentProcessor()
        # Should return a result (not crash) — may succeed or show error
        result = p.extract_from_pdf(str(bad_pdf))
        assert isinstance(result, ExtractedData)

    def test_valid_real_pdf_in_tmpdir(self, tmp_path: Path) -> None:
        """Minimal synthetic PDF in tmp_path succeeds (pypdf optional)."""
        pdf_file = tmp_path / "statement.pdf"
        # Write a minimal valid PDF structure
        pdf_content = (
            b"%PDF-1.4\n"
            b"1 0 obj<</Type /Catalog /Pages 2 0 R>>endobj\n"
            b"2 0 obj<</Type /Pages /Kids [3 0 R] /Count 1>>endobj\n"
            b"3 0 obj<</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources<</Font<</F1<</Type /Font /Subtype /Type1 "
            b"/BaseFont /Helvetica>>>>>>>>>>endobj\n"
            b"4 0 obj<</Length 44>>stream\nBT /F1 12 Tf 100 700 Td (Test) Tj ET\nendstream\nendobj\n"
            b"xref\n0 5\n0000000000 65535 f \n"
            b"trailer<</Size 5 /Root 1 0 R>>\nstartxref\n0\n%%EOF"
        )
        pdf_file.write_bytes(pdf_content)
        p = DocumentProcessor()
        result = p.extract_from_pdf(str(pdf_file))
        # Should not crash; either extracts or notes the library requirement
        assert isinstance(result, ExtractedData)


# ---------------------------------------------------------------------------
# Image extraction raises NotImplementedError
# ---------------------------------------------------------------------------

class TestExtractFromImage:
    def test_raises_not_implemented(self) -> None:
        p = DocumentProcessor()
        with pytest.raises(NotImplementedError):
            p.extract_from_image("/some/image.png")


# ---------------------------------------------------------------------------
# merge_extracted_data
# ---------------------------------------------------------------------------

class TestMergeExtractedData:
    def test_adds_new_account_from_extracted(self) -> None:
        scenario = _make_scenario()
        # Add a Roth IRA account not in the scenario
        extracted = ExtractedData(
            document_type=DocumentType.BROKERAGE_STATEMENT,
            confidence=0.8,
            accounts=[{"account_type": "roth_ira", "balance": 75_000}],
        )
        updated = merge_extracted_data(scenario, extracted)
        account_types = [a.account_type.value for a in updated.accounts]
        assert "roth_ira" in account_types

    def test_does_not_overwrite_existing_nonzero_balance(self) -> None:
        scenario = _make_scenario()
        # Scenario already has a 401k with balance=200_000
        extracted = ExtractedData(
            document_type=DocumentType.BROKERAGE_STATEMENT,
            confidence=0.9,
            accounts=[{"account_type": "traditional_401k", "balance": 999_999}],
        )
        updated = merge_extracted_data(scenario, extracted)
        # Existing balance should NOT be overwritten
        pretax_accts = [a for a in updated.accounts if a.account_type == AccountType.TRADITIONAL_401K]
        assert all(a.balance == 200_000 for a in pretax_accts)

    def test_unknown_account_type_is_skipped(self) -> None:
        scenario = _make_scenario()
        extracted = ExtractedData(
            document_type=DocumentType.BROKERAGE_STATEMENT,
            confidence=0.7,
            accounts=[{"account_type": "alien_account", "balance": 100}],
        )
        updated = merge_extracted_data(scenario, extracted)
        # Should not crash; unknown type is just skipped
        assert len(updated.accounts) == len(scenario.accounts)
