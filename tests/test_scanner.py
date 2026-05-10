"""Tests for document scanner."""

import pytest
from pathlib import Path
from document_integrity_layer.scanner import DocumentScanner
from document_integrity_layer.config import Config
from document_integrity_layer.models import ViolationType, SeverityLevel


def test_markdown_citation_detection(tmp_path):
    """Test detection of suspicious citations in Markdown."""
    md_file = tmp_path / "test.md"
    md_file.write_text("""
# Introduction

According to [Smith 2030], the future is bright.
Another study [Jones et al. 1850] showed different results.
    """)

    config = Config()
    scanner = DocumentScanner(config)
    violations = scanner.scan_file(md_file)

    # Should catch both unrealistic years
    assert len(violations) >= 2
    assert any("2030" in v.message for v in violations)
    assert any("1850" in v.message for v in violations)


def test_markdown_heading_hierarchy(tmp_path):
    """Test detection of heading hierarchy jumps."""
    md_file = tmp_path / "test.md"
    md_file.write_text("""
# Main Title

### Skipped H2

## Proper H2
    """)

    config = Config()
    scanner = DocumentScanner(config)
    violations = scanner.scan_file(md_file)

    # Should detect H1 -> H3 jump
    hierarchy_violations = [v for v in violations if v.violation_type == ViolationType.FORMAT_CONSISTENCY]
    assert len(hierarchy_violations) > 0


def test_broken_markdown_links(tmp_path):
    """Test detection of broken URLs."""
    md_file = tmp_path / "test.md"
    md_file.write_text("""
# Links

[Good link](https://www.google.com)
[Broken link](https://this-url-definitely-does-not-exist-12345.com)
    """)

    config = Config()
    scanner = DocumentScanner(config)
    violations = scanner.scan_file(md_file)

    # Should catch broken URL
    link_violations = [v for v in violations if "Broken link" in v.message or "inaccessible" in v.message.lower()]
    assert len(link_violations) > 0


def test_config_severity_override():
    """Test that config can override severity levels."""
    config = Config()
    config.rules["hallucinated_citations"] = SeverityLevel.WARNING

    assert config.rules["hallucinated_citations"] == SeverityLevel.WARNING


def test_should_block_logic():
    """Test commit blocking logic."""
    from document_integrity_layer.models import Violation

    config = Config()
    config.block_on_violation = True

    # Error violation should block
    violations = [
        Violation(
            file_path="test.md",
            violation_type=ViolationType.HALLUCINATED_CITATION,
            severity=SeverityLevel.ERROR,
            message="Test error",
        )
    ]
    assert config.should_block(violations) is True

    # Warning only should not block
    violations = [
        Violation(
            file_path="test.md",
            violation_type=ViolationType.FORMAT_CONSISTENCY,
            severity=SeverityLevel.WARNING,
            message="Test warning",
        )
    ]
    assert config.should_block(violations) is False
