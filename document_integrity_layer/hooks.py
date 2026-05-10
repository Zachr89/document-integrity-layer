"""Git hook installation and management."""

from pathlib import Path
import subprocess


HOOK_SCRIPT = """#!/bin/sh
# Document Integrity Layer pre-commit hook
# Auto-generated - do not edit manually

dil hook
"""


def install_git_hook(uninstall: bool = False) -> bool:
    """Install or uninstall Git pre-commit hook."""
    try:
        # Find .git directory
        result = subprocess.run(
            ["git", "rev-parse", "--git-dir"],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            return False

        git_dir = Path(result.stdout.strip())
        hooks_dir = git_dir / "hooks"
        hook_path = hooks_dir / "pre-commit"

        if uninstall:
            if hook_path.exists():
                hook_path.unlink()
            return True

        # Create hooks directory if it doesn't exist
        hooks_dir.mkdir(parents=True, exist_ok=True)

        # Write hook script
        hook_path.write_text(HOOK_SCRIPT)
        hook_path.chmod(0o755)  # Make executable

        return True

    except Exception:
        return False
