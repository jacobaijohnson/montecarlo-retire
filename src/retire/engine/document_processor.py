"""Document processing module for automatic data extraction from financial documents.

This module provides functionality to extract retirement-related data from various
document types including brokerage statements, bank statements, tax returns, and
Social Security statements.
"""

import re
from enum import Enum
from typing import Any, Optional, Protocol

from pydantic import BaseModel, Field

from retire.models.account import Account, AccountType
from retire.models.scenario import Scenario


class DocumentType(str, Enum):
    """Types of financial documents that can be processed."""

    BROKERAGE_STATEMENT = "brokerage_statement"
    BANK_STATEMENT = "bank_statement"
    TAX_RETURN = "tax_return"
    SOCIAL_SECURITY_STATEMENT = "social_security_statement"
    PENSION_STATEMENT = "pension_statement"
    PAY_STUB = "pay_stub"
    UNKNOWN = "unknown"


class AIAdvisorProtocol(Protocol):
    """Protocol for AI advisor integration.

    This defines the interface that any AI advisor must implement
    to be used with the DocumentProcessor. Supports both sync and async
    advisors through simple generate method.
    """

    def generate(self, prompt: str) -> str:
        """Generate a response from the AI model (sync version)."""
        ...


class ExtractedData(BaseModel):
    """Data extracted from a financial document."""

    document_type: DocumentType = DocumentType.UNKNOWN
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    accounts: list[dict[str, Any]] = Field(default_factory=list)
    income: Optional[float] = None
    balances: dict[str, float] = Field(default_factory=dict)
    contributions: dict[str, float] = Field(default_factory=dict)
    raw_text: str = ""
    extraction_notes: list[str] = Field(default_factory=list)


class StatementPatterns:
    """Common patterns for financial statement parsing."""

    # Institution identifiers
    INSTITUTION_PATTERNS: dict[str, list[str]] = {
        "fidelity": [
            r"fidelity\s+investments",
            r"fidelity\.com",
            r"fidelity\s+brokerage",
            r"netbenefits\.fidelity\.com",
        ],
        "vanguard": [
            r"vanguard",
            r"vanguard\.com",
            r"the\s+vanguard\s+group",
        ],
        "schwab": [
            r"charles\s+schwab",
            r"schwab\.com",
            r"schwab\s+brokerage",
        ],
        "ssa": [
            r"social\s+security\s+administration",
            r"ssa\.gov",
            r"your\s+social\s+security\s+statement",
        ],
        "irs": [
            r"internal\s+revenue\s+service",
            r"irs\.gov",
            r"form\s+1040",
            r"form\s+w-2",
        ],
    }

    # Account type patterns
    ACCOUNT_TYPE_PATTERNS: dict[AccountType, list[str]] = {
        AccountType.TRADITIONAL_401K: [
            r"401\s*\(\s*k\s*\)",
            r"traditional\s+401k",
            r"pre-?tax\s+401k",
            r"employer\s+401k",
        ],
        AccountType.ROTH_401K: [
            r"roth\s+401\s*\(\s*k\s*\)",
            r"roth\s+401k",
            r"designated\s+roth",
        ],
        AccountType.TRADITIONAL_IRA: [
            r"traditional\s+ira",
            r"rollover\s+ira",
            r"sep\s*-?\s*ira",
            r"simple\s+ira",
        ],
        AccountType.ROTH_IRA: [
            r"roth\s+ira",
        ],
        AccountType.TAXABLE_BROKERAGE: [
            r"individual\s+brokerage",
            r"taxable\s+account",
            r"brokerage\s+account",
            r"investment\s+account",
            r"joint\s+brokerage",
        ],
        AccountType.HSA: [
            r"health\s+savings\s+account",
            r"hsa",
        ],
    }

    # Balance extraction patterns
    BALANCE_PATTERNS: list[str] = [
        r"(?:total|ending|current|account)\s+(?:balance|value)[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"(?:market|portfolio)\s+value[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"\$\s*([\d,]+\.?\d*)\s*(?:total|balance)",
        r"balance[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"value[:\s]*\$?\s*([\d,]+\.?\d*)",
    ]

    # Contribution patterns
    CONTRIBUTION_PATTERNS: list[str] = [
        r"(?:ytd|year.to.date)\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"employee\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"your\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"total\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"employer\s+(?:match|contributions?)[:\s]*\$?\s*([\d,]+\.?\d*)",
    ]

    # Social Security benefit patterns
    SS_BENEFIT_PATTERNS: list[str] = [
        r"(?:estimated\s+)?(?:monthly\s+)?benefit\s+(?:at\s+)?(?:age\s+)?(?:67|fra|full\s+retirement)[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"at\s+(?:age\s+)?67[,\s]+(?:your\s+)?(?:estimated\s+)?(?:monthly\s+)?benefit[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"full\s+retirement\s+age[:\s]*\$?\s*([\d,]+\.?\d*)\s*(?:per\s+)?(?:month)?",
        r"(?:monthly\s+)?retirement\s+benefit[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"\$?\s*([\d,]+\.?\d*)\s*(?:per\s+)?month\s+(?:at|if)",
    ]

    # Income patterns
    INCOME_PATTERNS: list[str] = [
        r"(?:gross|total|annual)\s+(?:wages?|income|salary|compensation)[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"wages?,?\s+tips?,?\s+(?:other\s+)?compensation[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"box\s+1[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"taxable\s+income[:\s]*\$?\s*([\d,]+\.?\d*)",
        r"adjusted\s+gross\s+income[:\s]*\$?\s*([\d,]+\.?\d*)",
    ]


class DocumentProcessor:
    """Processes financial documents to extract retirement-related data.

    This class provides methods to detect document types and extract relevant
    financial information from various document formats including text, PDF,
    and images (placeholder for OCR).

    Example:
        >>> processor = DocumentProcessor()
        >>> data = processor.extract_from_text(statement_text)
        >>> print(data.document_type, data.balances)
    """

    def __init__(self, ollama_advisor: Optional[AIAdvisorProtocol] = None) -> None:
        """Initialize the document processor.

        Args:
            ollama_advisor: Optional AI advisor for enhanced extraction.
                           If provided, AI-assisted extraction will be used
                           for complex documents or when pattern matching fails.
        """
        self.ollama_advisor = ollama_advisor
        self._patterns = StatementPatterns()

    def detect_document_type(self, text: str) -> DocumentType:
        """Detect the type of financial document from its text content.

        Args:
            text: The text content of the document.

        Returns:
            The detected DocumentType enum value.
        """
        text_lower = text.lower()

        # Check for Social Security statement
        if any(
            re.search(pattern, text_lower)
            for pattern in self._patterns.INSTITUTION_PATTERNS["ssa"]
        ):
            return DocumentType.SOCIAL_SECURITY_STATEMENT

        # Check for tax return
        if any(
            re.search(pattern, text_lower)
            for pattern in self._patterns.INSTITUTION_PATTERNS["irs"]
        ):
            if re.search(r"form\s+w-?2", text_lower):
                return DocumentType.PAY_STUB
            return DocumentType.TAX_RETURN

        # Check for pension statement
        if re.search(r"pension|defined\s+benefit|annuity\s+payment", text_lower):
            return DocumentType.PENSION_STATEMENT

        # Check for brokerage statement (most common)
        brokerage_indicators = [
            r"401\s*\(\s*k\s*\)",
            r"ira",
            r"brokerage",
            r"investment\s+account",
            r"mutual\s+fund",
            r"stock",
            r"portfolio",
        ]
        if any(re.search(pattern, text_lower) for pattern in brokerage_indicators):
            return DocumentType.BROKERAGE_STATEMENT

        # Check for bank statement
        bank_indicators = [
            r"checking\s+account",
            r"savings\s+account",
            r"bank\s+statement",
            r"deposit",
            r"withdrawal",
            r"fdic",
        ]
        if any(re.search(pattern, text_lower) for pattern in bank_indicators):
            return DocumentType.BANK_STATEMENT

        return DocumentType.UNKNOWN

    def extract_from_text(self, text: str) -> ExtractedData:
        """Extract financial data from text content.

        Args:
            text: The text content to extract data from.

        Returns:
            ExtractedData object containing extracted information.
        """
        doc_type = self.detect_document_type(text)
        extraction_notes: list[str] = []

        # Extract data based on document type
        balances = self._extract_account_balances(text)
        contributions = self._extract_contributions(text)
        income = self._extract_income(text)
        ss_benefit = self._extract_ss_benefit(text)
        accounts = self._extract_account_info(text)

        # Calculate confidence based on extraction success
        confidence = self._calculate_confidence(
            doc_type, balances, contributions, income, ss_benefit
        )

        # Add SS benefit to income if detected
        if ss_benefit is not None:
            extraction_notes.append(
                f"Extracted Social Security benefit: ${ss_benefit:,.2f}/month"
            )
            if income is None:
                income = ss_benefit * 12  # Annualize monthly SS benefit

        if balances:
            extraction_notes.append(
                f"Found {len(balances)} account balance(s)"
            )
        if contributions:
            extraction_notes.append(
                f"Found {len(contributions)} contribution record(s)"
            )

        # Use AI extraction if available and confidence is low
        if self.ollama_advisor and confidence < 0.5:
            extraction_notes.append("Using AI-assisted extraction for better results")
            return self._use_ai_extraction(text, doc_type)

        return ExtractedData(
            document_type=doc_type,
            confidence=confidence,
            accounts=accounts,
            income=income,
            balances=balances,
            contributions=contributions,
            raw_text=text,
            extraction_notes=extraction_notes,
        )

    def extract_from_pdf(self, file_path: str) -> ExtractedData:
        """Extract financial data from a PDF file.

        Args:
            file_path: Path to the PDF file.

        Returns:
            ExtractedData object containing extracted information.

        Note:
            Requires pypdf library to be installed.
        """
        try:
            from pypdf import PdfReader
        except ImportError:
            return ExtractedData(
                document_type=DocumentType.UNKNOWN,
                confidence=0.0,
                raw_text="",
                extraction_notes=[
                    "PDF extraction requires pypdf library. "
                    "Install with: pip install pypdf"
                ],
            )

        try:
            from pathlib import Path

            # Fix E: resolve path once and use only the resolved path throughout
            import tempfile
            safe_path = Path(file_path).resolve()
            if not safe_path.is_file():
                raise FileNotFoundError(f"File not found: {file_path}")

            # Fix G/F: verify PDF magic bytes before any further processing
            with safe_path.open("rb") as _hdr:
                header = _hdr.read(5)
            if header != b"%PDF-":
                raise ValueError(
                    f"File does not appear to be a valid PDF (magic bytes check failed): {file_path}"
                )

            # Fix E: use Path.is_relative_to() (Python 3.9+) instead of str.startswith
            allowed_dir = Path(tempfile.gettempdir()).resolve()
            if not safe_path.is_relative_to(allowed_dir):
                raise ValueError("File path outside allowed directory")

            # Fix E: size check BEFORE reading content
            _MAX_PDF_BYTES = 25 * 1024 * 1024  # 25 MB
            if safe_path.stat().st_size > _MAX_PDF_BYTES:
                raise ValueError(
                    f"PDF exceeds maximum allowed size of 25 MB"
                )

            reader = PdfReader(safe_path)  # Fix E: open resolved path, not original
            text_parts: list[str] = []
            for page in reader.pages:
                page_text = page.extract_text()
                if page_text:
                    text_parts.append(page_text)

            full_text = "\n".join(text_parts)

            if not full_text.strip():
                return ExtractedData(
                    document_type=DocumentType.UNKNOWN,
                    confidence=0.0,
                    raw_text="",
                    extraction_notes=[
                        "PDF appears to be image-based or has no extractable text. "
                        "Try using extract_from_image() with OCR support."
                    ],
                )

            result = self.extract_from_text(full_text)
            result.extraction_notes.insert(
                0, f"Extracted text from {len(reader.pages)} PDF page(s)"
            )
            return result

        except (FileNotFoundError, ValueError):
            raise
        except (OSError, PermissionError) as e:
            return ExtractedData(
                document_type=DocumentType.UNKNOWN,
                confidence=0.0,
                raw_text="",
                extraction_notes=[f"Error reading PDF: {str(e)}"],
            )

    def extract_from_image(self, file_path: str) -> ExtractedData:
        """Extract financial data from an image file.

        Args:
            file_path: Path to the image file.

        Raises:
            NotImplementedError: Always. Image extraction requires OCR integration.
        """
        raise NotImplementedError(
            "Image extraction requires OCR integration (e.g., pytesseract). "
            "Upload PDF documents instead."
        )

    def _extract_account_balances(self, text: str) -> dict[str, float]:
        """Extract account balances from text.

        Args:
            text: Document text to parse.

        Returns:
            Dictionary mapping account names/types to balances.
        """
        balances: dict[str, float] = {}
        text_lower = text.lower()

        # First, try to identify specific account types
        for account_type, patterns in self._patterns.ACCOUNT_TYPE_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, text_lower):
                    # Look for balance near the account type mention
                    context_pattern = (
                        pattern + r"[^$]*?\$?\s*([\d,]+\.?\d*)"
                    )
                    match = re.search(context_pattern, text_lower)
                    if match:
                        try:
                            value = float(match.group(1).replace(",", ""))
                            if value > 0:
                                balances[account_type.value] = value
                        except (ValueError, IndexError):
                            continue

        # If no specific accounts found, look for general balance patterns
        if not balances:
            for pattern in self._patterns.BALANCE_PATTERNS:
                matches = re.findall(pattern, text_lower)
                for i, match in enumerate(matches):
                    try:
                        value = float(match.replace(",", ""))
                        if value > 0:
                            key = f"account_{i + 1}" if i > 0 else "total"
                            balances[key] = value
                    except ValueError:
                        continue

        return balances

    def _extract_contributions(self, text: str) -> dict[str, float]:
        """Extract contribution amounts from text.

        Args:
            text: Document text to parse.

        Returns:
            Dictionary mapping contribution types to amounts.
        """
        contributions: dict[str, float] = {}
        text_lower = text.lower()

        contribution_types = [
            ("employee", r"employee\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)"),
            ("employer", r"employer\s+(?:match|contributions?)[:\s]*\$?\s*([\d,]+\.?\d*)"),
            ("total", r"total\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)"),
            ("ytd", r"(?:ytd|year.to.date)\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)"),
            ("catch_up", r"catch.?up\s+contributions?[:\s]*\$?\s*([\d,]+\.?\d*)"),
        ]

        for contrib_type, pattern in contribution_types:
            match = re.search(pattern, text_lower)
            if match:
                try:
                    value = float(match.group(1).replace(",", ""))
                    if value > 0:
                        contributions[contrib_type] = value
                except (ValueError, IndexError):
                    continue

        return contributions

    def _extract_ss_benefit(self, text: str) -> Optional[float]:
        """Extract Social Security benefit amount from text.

        Args:
            text: Document text to parse.

        Returns:
            Monthly SS benefit amount if found, None otherwise.
        """
        text_lower = text.lower()

        for pattern in self._patterns.SS_BENEFIT_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                try:
                    value = float(match.group(1).replace(",", ""))
                    # SS benefits typically range from $500-$4,500/month
                    if 100 <= value <= 10000:
                        return value
                except (ValueError, IndexError):
                    continue

        return None

    def _extract_income(self, text: str) -> Optional[float]:
        """Extract income information from text.

        Args:
            text: Document text to parse.

        Returns:
            Annual income amount if found, None otherwise.
        """
        text_lower = text.lower()

        for pattern in self._patterns.INCOME_PATTERNS:
            match = re.search(pattern, text_lower)
            if match:
                try:
                    value = float(match.group(1).replace(",", ""))
                    # Annual income typically ranges from $10k-$10M
                    if 1000 <= value <= 10000000:
                        return value
                except (ValueError, IndexError):
                    continue

        return None

    def _extract_account_info(self, text: str) -> list[dict[str, Any]]:
        """Extract detailed account information from text.

        Args:
            text: Document text to parse.

        Returns:
            List of account information dictionaries.
        """
        accounts: list[dict[str, Any]] = []
        text_lower = text.lower()

        # Detect institution
        institution = "unknown"
        for inst, patterns in self._patterns.INSTITUTION_PATTERNS.items():
            if any(re.search(p, text_lower) for p in patterns):
                institution = inst
                break

        # Extract accounts by type
        for account_type, patterns in self._patterns.ACCOUNT_TYPE_PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, text_lower):
                    # Try to find balance for this account type
                    balance = None
                    context_pattern = pattern + r"[^$]*?\$?\s*([\d,]+\.?\d*)"
                    match = re.search(context_pattern, text_lower)
                    if match:
                        try:
                            balance = float(match.group(1).replace(",", ""))
                        except (ValueError, IndexError):
                            pass

                    account_info = {
                        "account_type": account_type.value,
                        "institution": institution,
                        "balance": balance,
                    }

                    # Avoid duplicates
                    if not any(
                        a["account_type"] == account_info["account_type"]
                        for a in accounts
                    ):
                        accounts.append(account_info)
                    break

        return accounts

    def _calculate_confidence(
        self,
        doc_type: DocumentType,
        balances: dict[str, float],
        contributions: dict[str, float],
        income: Optional[float],
        ss_benefit: Optional[float],
    ) -> float:
        """Calculate confidence score for extraction results.

        Args:
            doc_type: Detected document type.
            balances: Extracted balances.
            contributions: Extracted contributions.
            income: Extracted income.
            ss_benefit: Extracted SS benefit.

        Returns:
            Confidence score between 0.0 and 1.0.
        """
        score = 0.0

        # Document type detection
        if doc_type != DocumentType.UNKNOWN:
            score += 0.3

        # Balance extraction (most important)
        if balances:
            score += min(0.3, len(balances) * 0.1)

        # Contributions
        if contributions:
            score += min(0.15, len(contributions) * 0.05)

        # Income/SS benefit
        if income is not None or ss_benefit is not None:
            score += 0.15

        # Cap at 1.0
        return min(1.0, score)

    def _use_ai_extraction(
        self, text: str, doc_type: DocumentType
    ) -> ExtractedData:
        """Use AI for enhanced extraction when pattern matching fails.

        Args:
            text: Document text to extract from.
            doc_type: Previously detected document type.

        Returns:
            ExtractedData with AI-enhanced extraction.
        """
        if not self.ollama_advisor:
            return ExtractedData(
                document_type=doc_type,
                confidence=0.1,
                raw_text=text,
                extraction_notes=["AI extraction requested but no advisor available"],
            )

        def _sanitize_for_prompt(text: str, max_length: int = 10000) -> str:
            """Strip control characters and limit length before LLM prompt inclusion."""
            import re
            text = text[:max_length]
            text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', text)
            return text

        sanitized_text = _sanitize_for_prompt(text, max_length=4000)

        # Fix C: wrap document text in untrusted-input fence to prevent prompt injection
        try:
            from retire.engine.ollama_advisor import USER_INPUT_FENCE, SYSTEM_PROMPT_GUARDRAIL
            fenced_text = USER_INPUT_FENCE.format(sanitized_text)
        except ImportError:
            fenced_text = "\n" + sanitized_text + "\n"

        prompt = f"""Analyze this financial document and extract the following information in JSON format:
- document_type: One of [brokerage_statement, bank_statement, tax_return, social_security_statement, pension_statement, pay_stub, unknown]
- accounts: List of accounts with type, balance, and institution
- income: Annual income if present
- contributions: Any retirement contributions (employee, employer, total)
- ss_benefit: Social Security monthly benefit if present

Document text:{fenced_text}Respond with only valid JSON, no explanation."""

        try:
            response = self.ollama_advisor.generate(prompt)
            # Parse AI response (simplified - real implementation would validate JSON)
            import json
            data = json.loads(response)

            return ExtractedData(
                document_type=DocumentType(data.get("document_type", "unknown")),
                confidence=0.7,  # AI extraction gets moderate confidence
                accounts=data.get("accounts", []),
                income=data.get("income"),
                balances={
                    acc.get("type", "unknown"): acc.get("balance", 0)
                    for acc in data.get("accounts", [])
                    if acc.get("balance")
                },
                contributions=data.get("contributions", {}),
                raw_text=text,
                extraction_notes=["Extracted using AI assistant"],
            )
        except Exception as e:
            return ExtractedData(
                document_type=doc_type,
                confidence=0.2,
                raw_text=text,
                extraction_notes=[f"AI extraction failed: {str(e)}"],
            )


def merge_extracted_data(existing: Scenario, extracted: ExtractedData) -> Scenario:
    """Intelligently merge extracted data into an existing scenario.

    This function merges extracted document data into an existing scenario
    without overwriting manually entered data. It adds new accounts and
    updates empty or default values while preserving user customizations.

    Args:
        existing: The existing scenario to update.
        extracted: The extracted data to merge.

    Returns:
        Updated scenario with merged data.

    Example:
        >>> scenario = load_scenario(scenario_id)
        >>> extracted = processor.extract_from_text(document_text)
        >>> updated = merge_extracted_data(scenario, extracted)
    """
    # Create a copy of the existing scenario data
    scenario_data = existing.model_dump()
    merge_notes: list[str] = []

    # Merge accounts
    existing_account_keys = {
        (a.account_type.value, a.owner) for a in existing.accounts
    }

    for extracted_account in extracted.accounts:
        account_type_str = extracted_account.get("account_type")
        balance = extracted_account.get("balance")

        if not account_type_str or balance is None:
            continue

        # Check if this account type already exists
        try:
            account_type = AccountType(account_type_str)
        except ValueError:
            merge_notes.append(f"Unknown account type: {account_type_str}")
            continue

        # Only add if account doesn't already exist
        if (account_type.value, "primary") not in existing_account_keys:
            new_account = Account(
                name=f"Imported {account_type.value.replace('_', ' ').title()}",
                account_type=account_type,
                owner="primary",
                balance=balance,
            )
            scenario_data["accounts"].append(new_account.model_dump())
            merge_notes.append(
                f"Added {account_type.value} account with balance ${balance:,.2f}"
            )
        else:
            # Account exists - check if we should update balance
            for i, acc in enumerate(scenario_data["accounts"]):
                if acc["account_type"] == account_type.value and acc["owner"] == "primary":
                    # Only update if existing balance is 0 (default/unset)
                    if acc["balance"] == 0:
                        scenario_data["accounts"][i]["balance"] = balance
                        merge_notes.append(
                            f"Updated {account_type.value} balance to ${balance:,.2f}"
                        )
                    break

    # Merge contributions
    for contrib_type, amount in extracted.contributions.items():
        if amount <= 0:
            continue

        # Find matching account and update contribution if not set
        for i, acc in enumerate(scenario_data["accounts"]):
            if contrib_type == "employee" and acc.get("annual_contribution", 0) == 0:
                # Apply employee contributions to retirement accounts
                if acc["account_type"] in [
                    AccountType.TRADITIONAL_401K.value,
                    AccountType.ROTH_401K.value,
                ]:
                    scenario_data["accounts"][i]["annual_contribution"] = amount
                    merge_notes.append(
                        f"Updated annual contribution to ${amount:,.2f}"
                    )
                    break

    # Merge Social Security benefit (only if not already set)
    if (
        extracted.document_type == DocumentType.SOCIAL_SECURITY_STATEMENT
        and extracted.income is not None
    ):
        primary = scenario_data.get("primary", {})
        if primary.get("estimated_ss_benefit") is None:
            # Income field contains annualized SS benefit
            monthly_benefit = extracted.income / 12
            scenario_data["primary"]["estimated_ss_benefit"] = monthly_benefit
            merge_notes.append(
                f"Set estimated SS benefit to ${monthly_benefit:,.2f}/month"
            )

    # Log merge notes
    if merge_notes:
        for note in merge_notes:
            extracted.extraction_notes.append(f"Merge: {note}")

    # Create and return updated scenario
    return Scenario(**scenario_data)
