"""Configuration management."""

import tomli
from pathlib import Path
from typing import Dict, List
from .models import SeverityLevel, Violation


class Config:
    """Configuration for document integrity checks."""

    def __init__(self):
        self.block_on_violation = True
        self.rules: Dict[str, SeverityLevel] = {
            "hallucinated_citations": SeverityLevel.ERROR,
            "broken_cross_references": SeverityLevel.ERROR,
            "table_structure": SeverityLevel.WARNING,
            "format_consistency": SeverityLevel.WARNING,
        }
        self.custom_rules = {}
        self.webhooks = {}

    @classmethod
    def load(cls, config_path: str = None) -> "Config":
        """Load configuration from .dil.toml file."""
        config = cls()

        if config_path:
            path = Path(config_path)
        else:
            # Look for .dil.toml in current directory or parent directories
            path = Path.cwd() / ".dil.toml"
            if not path.exists():
                return config

        if not path.exists():
            return config

        try:
            with open(path, "rb") as f:
                data = tomli.load(f)

            # Load basic settings
            if "rules" in data:
                config.block_on_violation = data["rules"].get("block_on_violation", True)

                # Load severity levels
                for rule_name in ["hallucinated_citations", "broken_cross_references",
                                  "table_structure", "format_consistency"]:
                    if rule_name in data["rules"]:
                        try:
                            config.rules[rule_name] = SeverityLevel(data["rules"][rule_name])
                        except ValueError:
                            pass

                # Load custom rules
                if "custom" in data["rules"]:
                    config.custom_rules = data["rules"]["custom"]

            # Load integrations
            if "integrations" in data:
                config.webhooks = data["integrations"]

        except Exception:
            pass  # Use defaults on any error

        return config

    def should_block(self, violations: List[Violation]) -> bool:
        """Determine if violations should block a commit."""
        if not self.block_on_violation:
            return False

        return any(v.severity == SeverityLevel.ERROR for v in violations)
