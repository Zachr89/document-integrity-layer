"""Document scanning and integrity checking logic."""

import re
from pathlib import Path
from typing import List, Optional
from urllib.parse import urlparse
import requests

from docx import Document as DocxDocument
import fitz  # PyMuPDF
import markdown
from bs4 import BeautifulSoup

from .models import Violation, SeverityLevel, ViolationType
from .config import Config


class DocumentScanner:
    """Main scanner orchestrating integrity checks."""

    def __init__(self, config: Config):
        self.config = config

    def scan_file(self, file_path: Path) -> List[Violation]:
        """Scan a single file and return violations."""
        suffix = file_path.suffix.lower()

        if suffix == ".docx":
            return self._scan_docx(file_path)
        elif suffix == ".pdf":
            return self._scan_pdf(file_path)
        elif suffix == ".md":
            return self._scan_markdown(file_path)
        else:
            return []

    def _scan_docx(self, file_path: Path) -> List[Violation]:
        """Scan DOCX file."""
        violations = []
        try:
            doc = DocxDocument(str(file_path))
            text = "\n".join([para.text for para in doc.paragraphs])

            # Check citations
            violations.extend(self._check_citations(text, file_path))

            # Check cross-references
            violations.extend(self._check_cross_references(text, file_path))

            # Check tables
            for table_idx, table in enumerate(doc.tables):
                violations.extend(self._check_table_structure(table, file_path, table_idx))

            # Check headings
            violations.extend(self._check_heading_hierarchy(doc, file_path))

        except Exception as e:
            violations.append(
                Violation(
                    file_path=str(file_path),
                    violation_type=ViolationType.OTHER,
                    severity=SeverityLevel.ERROR,
                    message=f"Failed to parse DOCX: {str(e)}",
                )
            )

        return violations

    def _scan_pdf(self, file_path: Path) -> List[Violation]:
        """Scan PDF file."""
        violations = []
        try:
            pdf = fitz.open(str(file_path))
            text = ""
            for page in pdf:
                text += page.get_text()

            # Check citations
            violations.extend(self._check_citations(text, file_path))

            # Check cross-references
            violations.extend(self._check_cross_references(text, file_path))

            pdf.close()

        except Exception as e:
            violations.append(
                Violation(
                    file_path=str(file_path),
                    violation_type=ViolationType.OTHER,
                    severity=SeverityLevel.ERROR,
                    message=f"Failed to parse PDF: {str(e)}",
                )
            )

        return violations

    def _scan_markdown(self, file_path: Path) -> List[Violation]:
        """Scan Markdown file."""
        violations = []
        try:
            text = file_path.read_text(encoding="utf-8")
            html = markdown.markdown(text)

            # Check citations in text
            violations.extend(self._check_citations(text, file_path))

            # Check links
            violations.extend(self._check_markdown_links(text, file_path))

            # Check cross-references
            violations.extend(self._check_cross_references(text, file_path))

            # Check heading hierarchy
            violations.extend(self._check_markdown_headings(text, file_path))

        except Exception as e:
            violations.append(
                Violation(
                    file_path=str(file_path),
                    violation_type=ViolationType.OTHER,
                    severity=SeverityLevel.ERROR,
                    message=f"Failed to parse Markdown: {str(e)}",
                )
            )

        return violations

    def _check_citations(self, text: str, file_path: Path) -> List[Violation]:
        """Check for hallucinated citations."""
        violations = []
        severity = self.config.rules.get("hallucinated_citations", SeverityLevel.ERROR)

        if severity == SeverityLevel.IGNORE:
            return []

        # Pattern 1: [Author YYYY]
        pattern1 = r"\[([A-Z][a-z]+(?:\s+et\s+al\.)?)\s+(\d{4})\]"
        # Pattern 2: (Author, YYYY)
        pattern2 = r"\(([A-Z][a-z]+),\s*(\d{4})\)"
        # Pattern 3: [1], [2], etc.
        pattern3 = r"\[(\d+)\]"

        for match in re.finditer(pattern1, text):
            year = int(match.group(2))
            if year > 2026 or year < 1900:
                violations.append(
                    Violation(
                        file_path=str(file_path),
                        violation_type=ViolationType.HALLUCINATED_CITATION,
                        severity=severity,
                        message=f"Suspicious citation year: {match.group(0)}",
                        details=f"Year {year} is outside reasonable range",
                        location=f"Position {match.start()}",
                    )
                )

        # Check URLs in citations
        url_pattern = r"https?://[^\s\)\]]+"
        for match in re.finditer(url_pattern, text):
            url = match.group(0)
            if not self._validate_url(url):
                violations.append(
                    Violation(
                        file_path=str(file_path),
                        violation_type=ViolationType.HALLUCINATED_CITATION,
                        severity=severity,
                        message=f"Inaccessible citation URL: {url}",
                        details="URL returns 404 or connection error",
                        location=f"Position {match.start()}",
                    )
                )

        return violations

    def _check_cross_references(self, text: str, file_path: Path) -> List[Violation]:
        """Check for broken internal cross-references."""
        violations = []
        severity = self.config.rules.get("broken_cross_references", SeverityLevel.ERROR)

        if severity == SeverityLevel.IGNORE:
            return []

        # Find references like "Section 3.2", "Table 4", "Figure 2"
        ref_patterns = [
            r"(?:Section|Chapter)\s+(\d+(?:\.\d+)*)",
            r"Table\s+(\d+)",
            r"Figure\s+(\d+)",
        ]

        # Extract actual section/table/figure numbers from text
        actual_sections = set(re.findall(r"^#+\s+(\d+(?:\.\d+)*)", text, re.MULTILINE))
        actual_tables = set(re.findall(r"^Table\s+(\d+):", text, re.MULTILINE))
        actual_figures = set(re.findall(r"^Figure\s+(\d+):", text, re.MULTILINE))

        for pattern, actual_set, ref_type in [
            (ref_patterns[0], actual_sections, "Section"),
            (ref_patterns[1], actual_tables, "Table"),
            (ref_patterns[2], actual_figures, "Figure"),
        ]:
            for match in re.finditer(pattern, text):
                ref_number = match.group(1)
                if ref_number not in actual_set and len(actual_set) > 0:
                    violations.append(
                        Violation(
                            file_path=str(file_path),
                            violation_type=ViolationType.BROKEN_CROSS_REFERENCE,
                            severity=severity,
                            message=f"Broken reference: {match.group(0)}",
                            details=f"{ref_type} {ref_number} doesn't exist in document",
                            location=f"Position {match.start()}",
                        )
                    )

        return violations

    def _check_table_structure(self, table, file_path: Path, table_idx: int) -> List[Violation]:
        """Check DOCX table structure integrity."""
        violations = []
        severity = self.config.rules.get("table_structure", SeverityLevel.WARNING)

        if severity == SeverityLevel.IGNORE:
            return []

        if not table.rows:
            return []

        # Check consistent column count
        header_cols = len(table.rows[0].cells)
        for row_idx, row in enumerate(table.rows[1:], start=1):
            if len(row.cells) != header_cols:
                violations.append(
                    Violation(
                        file_path=str(file_path),
                        violation_type=ViolationType.TABLE_STRUCTURE,
                        severity=severity,
                        message=f"Table {table_idx + 1}, Row {row_idx + 1}: Column count mismatch",
                        details=f"Expected {header_cols} columns, found {len(row.cells)}",
                    )
                )

        return violations

    def _check_heading_hierarchy(self, doc, file_path: Path) -> List[Violation]:
        """Check DOCX heading hierarchy."""
        violations = []
        severity = self.config.rules.get("format_consistency", SeverityLevel.WARNING)

        if severity == SeverityLevel.IGNORE:
            return []

        heading_levels = []
        for para in doc.paragraphs:
            if para.style.name.startswith("Heading"):
                try:
                    level = int(para.style.name.replace("Heading ", ""))
                    heading_levels.append(level)
                except ValueError:
                    continue

        # Check for level jumps (e.g., H1 -> H3)
        for i in range(len(heading_levels) - 1):
            if heading_levels[i + 1] - heading_levels[i] > 1:
                violations.append(
                    Violation(
                        file_path=str(file_path),
                        violation_type=ViolationType.FORMAT_CONSISTENCY,
                        severity=severity,
                        message=f"Heading hierarchy jump: H{heading_levels[i]} → H{heading_levels[i+1]}",
                        details="Skipped heading levels reduce accessibility",
                    )
                )

        return violations

    def _check_markdown_links(self, text: str, file_path: Path) -> List[Violation]:
        """Check Markdown link validity."""
        violations = []
        severity = self.config.rules.get("broken_cross_references", SeverityLevel.ERROR)

        if severity == SeverityLevel.IGNORE:
            return []

        # Find [text](url) links
        link_pattern = r"\[([^\]]+)\]\(([^\)]+)\)"
        for match in re.finditer(link_pattern, text):
            url = match.group(2)

            # Skip internal anchors
            if url.startswith("#"):
                continue

            # Check external URLs
            if url.startswith("http"):
                if not self._validate_url(url):
                    violations.append(
                        Violation(
                            file_path=str(file_path),
                            violation_type=ViolationType.BROKEN_CROSS_REFERENCE,
                            severity=severity,
                            message=f"Broken link: {match.group(1)}",
                            details=f"URL {url} is inaccessible",
                            location=f"Position {match.start()}",
                        )
                    )

        return violations

    def _check_markdown_headings(self, text: str, file_path: Path) -> List[Violation]:
        """Check Markdown heading hierarchy."""
        violations = []
        severity = self.config.rules.get("format_consistency", SeverityLevel.WARNING)

        if severity == SeverityLevel.IGNORE:
            return []

        heading_pattern = r"^(#+)\s+"
        heading_levels = [len(match.group(1)) for match in re.finditer(heading_pattern, text, re.MULTILINE)]

        for i in range(len(heading_levels) - 1):
            if heading_levels[i + 1] - heading_levels[i] > 1:
                violations.append(
                    Violation(
                        file_path=str(file_path),
                        violation_type=ViolationType.FORMAT_CONSISTENCY,
                        severity=severity,
                        message=f"Heading hierarchy jump: H{heading_levels[i]} → H{heading_levels[i+1]}",
                        details="Skipped heading levels reduce accessibility",
                    )
                )

        return violations

    def _validate_url(self, url: str) -> bool:
        """Check if URL is accessible."""
        try:
            response = requests.head(url, timeout=5, allow_redirects=True)
            return response.status_code < 400
        except:
            return False
