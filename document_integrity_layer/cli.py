"""CLI interface for Document Integrity Layer."""

import click
import sys
from pathlib import Path
from typing import List
from rich.console import Console
from rich.table import Table

from .scanner import DocumentScanner
from .models import Violation, SeverityLevel
from .config import Config
from .hooks import install_git_hook

console = Console()


@click.group()
@click.version_option()
def main():
    """Document Integrity Layer - Detect LLM-induced document corruption."""
    pass


@main.command()
@click.argument("files", nargs=-1, type=click.Path(exists=True))
@click.option("--output", "-o", type=click.Path(), help="Write report to file")
@click.option("--format", "-f", type=click.Choice(["text", "json"]), default="text")
@click.option("--config", "-c", type=click.Path(exists=True), help="Config file path")
def scan(files: tuple, output: str, format: str, config: str):
    """Scan documents for integrity violations."""
    if not files:
        console.print("[red]Error: No files specified[/red]")
        sys.exit(1)

    cfg = Config.load(config) if config else Config.load()
    scanner = DocumentScanner(cfg)

    all_violations: List[Violation] = []

    with console.status("[bold green]Scanning documents..."):
        for file_path in files:
            violations = scanner.scan_file(Path(file_path))
            all_violations.extend(violations)

    if not all_violations:
        console.print("[green]✓ No violations found[/green]")
        sys.exit(0)

    # Display results
    if format == "text":
        display_violations_text(all_violations, cfg)
    else:
        import json
        print(json.dumps([v.to_dict() for v in all_violations], indent=2))

    # Write to file if specified
    if output:
        Path(output).write_text(format_violations_text(all_violations))
        console.print(f"[green]Report saved to {output}[/green]")

    # Exit with error if blocking violations found
    if cfg.should_block(all_violations):
        sys.exit(1)


@main.command()
@click.option("--uninstall", is_flag=True, help="Remove the Git hook")
def install(uninstall: bool):
    """Install Git pre-commit hook in current repository."""
    if uninstall:
        if install_git_hook(uninstall=True):
            console.print("[green]✓ Git hook uninstalled[/green]")
        else:
            console.print("[red]✗ Failed to uninstall Git hook[/red]")
            sys.exit(1)
    else:
        if install_git_hook():
            console.print("[green]✓ Git hook installed[/green]")
            console.print("[dim]Documents will be scanned automatically on commit[/dim]")
        else:
            console.print("[red]✗ Failed to install Git hook[/red]")
            sys.exit(1)


@main.command()
def hook():
    """Run as a Git pre-commit hook (internal use)."""
    import subprocess

    # Get staged files
    result = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "--diff-filter=ACM"],
        capture_output=True,
        text=True,
    )

    if result.returncode != 0:
        console.print("[red]Error: Failed to get staged files[/red]")
        sys.exit(1)

    staged_files = result.stdout.strip().split("\n")
    doc_files = [
        f for f in staged_files 
        if f and any(f.endswith(ext) for ext in [".docx", ".pdf", ".md"])
    ]

    if not doc_files:
        sys.exit(0)  # No documents to scan

    cfg = Config.load()
    scanner = DocumentScanner(cfg)
    all_violations: List[Violation] = []

    console.print(f"[bold]Scanning {len(doc_files)} documents...[/bold]")

    for file_path in doc_files:
        if not Path(file_path).exists():
            continue
        violations = scanner.scan_file(Path(file_path))
        all_violations.extend(violations)

    if not all_violations:
        console.print("[green]✓ No violations found[/green]")
        sys.exit(0)

    console.print("\n[red bold]🚨 DOCUMENT INTEGRITY VIOLATIONS FOUND[/red bold]\n")
    display_violations_text(all_violations, cfg)

    if cfg.should_block(all_violations):
        console.print("\n[red]COMMIT BLOCKED. Fix violations or use --no-verify to bypass.[/red]")
        sys.exit(1)
    else:
        console.print("\n[yellow]Warnings found but commit allowed.[/yellow]")
        sys.exit(0)


def display_violations_text(violations: List[Violation], config: Config):
    """Display violations in a formatted table."""
    by_file = {}
    for v in violations:
        by_file.setdefault(v.file_path, []).append(v)

    for file_path, file_violations in by_file.items():
        console.print(f"\n[bold]{file_path}[/bold]:")
        for v in file_violations:
            icon = "❌" if v.severity == SeverityLevel.ERROR else "⚠️"
            color = "red" if v.severity == SeverityLevel.ERROR else "yellow"
            console.print(f"  {icon} [{color}]{v.message}[/{color}]")
            if v.details:
                console.print(f"     [dim]{v.details}[/dim]")


def format_violations_text(violations: List[Violation]) -> str:
    """Format violations as plain text for file output."""
    lines = ["DOCUMENT INTEGRITY VIOLATIONS\n", "=" * 50, "\n"]

    by_file = {}
    for v in violations:
        by_file.setdefault(v.file_path, []).append(v)

    for file_path, file_violations in by_file.items():
        lines.append(f"\n{file_path}:\n")
        for v in file_violations:
            lines.append(f"  [{v.severity.value}] {v.message}\n")
            if v.details:
                lines.append(f"    Details: {v.details}\n")

    return "".join(lines)


if __name__ == "__main__":
    main()
