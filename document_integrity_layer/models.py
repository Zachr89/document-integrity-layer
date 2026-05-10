"""Data models for violations and reports."""

from dataclasses import dataclass
from enum import Enum
from typing import Optional


class SeverityLevel(Enum):
    """Violation severity levels."""
    ERROR = "error"
    WARNING = "warning"
    IGNORE = "ignore"


class ViolationType(Enum):
    """Types of integrity violations."""
    HALLUCINATED_CITATION = "hallucinated_citation"
    BROKEN_CROSS_REFERENCE = "broken_cross_reference"
    TABLE_STRUCTURE = "table_structure"
    FORMAT_CONSISTENCY = "format_consistency"
    OTHER = "other"


@dataclass
class Violation:
    """Represents a document integrity violation."""
    file_path: str
    violation_type: ViolationType
    severity: SeverityLevel
    message: str
    details: Optional[str] = None
    location: Optional[str] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for JSON serialization."""
        return {
            "file_path": self.file_path,
            "type": self.violation_type.value,
            "severity": self.severity.value,
            "message": self.message,
            "details": self.details,
            "location": self.location,
        }
