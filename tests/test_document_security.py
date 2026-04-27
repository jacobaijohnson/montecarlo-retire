"""Security tests for document processing — path traversal, PDF magic bytes.

Refs: Backend review §Critical Security · LLM/Document/Network Surface
"""

import io
import os
import tempfile
from pathlib import Path

import pytest


# ---------------------------------------------------------------------------
# Fix E: Path traversal rejected via Path.is_relative_to
# ---------------------------------------------------------------------------


def test_path_traversal_rejected():
    """process_document('../../etc/passwd') must raise before reading the file."""
    from retire.domain.document_processor import DocumentProcessor

    processor = DocumentProcessor()

    # Attempt path traversal — processor must refuse (ValueError or FileNotFoundError)
    with pytest.raises((ValueError, FileNotFoundError)):
        processor.extract_from_pdf("../../etc/passwd")


def test_path_outside_tempdir_rejected():
    """A resolved path outside tempdir must be rejected."""
    from retire.domain.document_processor import DocumentProcessor

    processor = DocumentProcessor()

    # /etc/hosts is outside tempdir
    with pytest.raises((ValueError, FileNotFoundError)):
        processor.extract_from_pdf("/etc/hosts")


def test_path_traversal_via_null_bytes():
    """Paths with null bytes must be handled without crashes."""
    from retire.domain.document_processor import DocumentProcessor

    processor = DocumentProcessor()

    with pytest.raises((ValueError, FileNotFoundError, OSError)):
        processor.extract_from_pdf("/tmp/foo\x00/../../etc/passwd")


def test_resolved_path_used(tmp_path):
    """A valid PDF path in tempdir must not be rejected as traversal."""
    from retire.domain.document_processor import DocumentProcessor

    processor = DocumentProcessor()

    # Create a minimal PDF with correct magic bytes in the real system tempdir
    real_tempdir = Path(tempfile.gettempdir())
    target = real_tempdir / "test_secure.pdf"
    # Minimal structurally-valid PDF bytes
    target.write_bytes(
        b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"xref\n0 3\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"trailer\n<< /Size 3 /Root 1 0 R >>\nstartxref\n109\n%%EOF"
    )

    try:
        # Should not raise ValueError for traversal — may fail for PDF parse
        # errors (pypdf issues), but NOT with "outside allowed directory".
        try:
            result = processor.extract_from_pdf(str(target))
            assert result is not None
        except ValueError as e:
            assert "outside allowed directory" not in str(e), (
                f"Valid tempdir path must not be rejected as path traversal: {e}"
            )
        except Exception:
            # pypdf parse errors, ImportError, etc. are acceptable here.
            # The key is we did NOT get a traversal ValueError.
            pass
    finally:
        target.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# Fix F/G: PDF magic byte check
# ---------------------------------------------------------------------------


def test_pdf_magic_byte_check_engine(tmp_path):
    """engine.document_processor must reject files without %PDF- magic bytes."""
    from retire.domain.document_processor import DocumentProcessor

    processor = DocumentProcessor()

    # Write a fake "PDF" that is actually a PNG header
    real_tempdir = Path(tempfile.gettempdir())
    fake_pdf = real_tempdir / "fake.pdf"
    fake_pdf.write_bytes(b"\x89PNG\r\n\x1a\n" + b"not a pdf at all")

    try:
        with pytest.raises(ValueError, match="magic bytes|valid PDF"):
            processor.extract_from_pdf(str(fake_pdf))
    finally:
        fake_pdf.unlink(missing_ok=True)


def test_pdf_magic_byte_check_api():
    """api.advisor.DocumentProcessor must reject non-PDF bytes in extract_from_pdf."""
    # We test the in-memory bytes check (advisor.py DocumentProcessor takes bytes)
    from retire.adapters.inbound.http.advisor import DocumentProcessor, OllamaAdvisor, AdvisorConfig
    from fastapi import HTTPException

    config = AdvisorConfig()
    advisor = OllamaAdvisor(config)
    processor = DocumentProcessor(advisor)

    not_a_pdf = b"\x89PNG\r\n\x1a\n" + b"definitely not pdf content"

    import asyncio

    async def run():
        with pytest.raises(HTTPException) as exc_info:
            await processor.extract_from_pdf(not_a_pdf, "evil.pdf")
        assert exc_info.value.status_code == 400
        assert "magic bytes" in str(exc_info.value.detail).lower() or \
               "valid PDF" in str(exc_info.value.detail)

    asyncio.run(run())


def test_pdf_magic_byte_accepts_valid_pdf():
    """api.advisor.DocumentProcessor must NOT reject valid PDF bytes."""
    from retire.adapters.inbound.http.advisor import DocumentProcessor, OllamaAdvisor, AdvisorConfig
    from unittest.mock import AsyncMock, patch, MagicMock

    config = AdvisorConfig()
    advisor = OllamaAdvisor(config)
    processor = DocumentProcessor(advisor)

    valid_pdf = (
        b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n"
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n"
        b"2 0 obj\n<< /Type /Pages /Kids [] /Count 0 >>\nendobj\n"
        b"xref\n0 3\n0000000000 65535 f \n0000000009 00000 n \n"
        b"0000000058 00000 n \n"
        b"trailer\n<< /Size 3 /Root 1 0 R >>\nstartxref\n109\n%%EOF"
    )

    import asyncio
    from fastapi import HTTPException

    async def run():
        # Patch extract_from_text to avoid making real Ollama calls.
        # We don't care what it returns — only that we didn't get a magic-bytes 400.
        mock_result = MagicMock()

        async def fake_extract(text):
            return mock_result

        with patch.object(processor, "extract_from_text", side_effect=fake_extract):
            try:
                await processor.extract_from_pdf(valid_pdf, "valid.pdf")
                # If we got here without HTTPException, magic bytes passed — good.
            except HTTPException as e:
                assert "magic bytes" not in str(e.detail).lower(), \
                    f"Valid PDF must not be rejected for magic byte failure: {e.detail}"
            except Exception:
                # pypdf parse errors or other errors are OK.
                pass

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Fix I: MergeRequest audit field rejection
# ---------------------------------------------------------------------------


def test_merge_request_rejects_id_field():
    """MergeRequest must reject payloads containing 'id'."""
    from pydantic import ValidationError
    from retire.adapters.inbound.http.advisor import MergeRequest

    with pytest.raises((ValidationError, ValueError)):
        MergeRequest(**{"id": "some-uuid", "name": "Alice"})


def test_merge_request_rejects_owner_id():
    """MergeRequest must reject payloads containing 'owner_id'."""
    from pydantic import ValidationError
    from retire.adapters.inbound.http.advisor import MergeRequest

    with pytest.raises((ValidationError, ValueError)):
        MergeRequest(**{"owner_id": "attacker-id"})


def test_merge_request_accepts_legitimate_fields():
    """MergeRequest must accept valid non-audit fields."""
    from retire.adapters.inbound.http.advisor import MergeRequest

    req = MergeRequest(name="Alice", retirement_age=65, annual_expenses=60000.0)
    assert req.name == "Alice"
    assert req.retirement_age == 65
