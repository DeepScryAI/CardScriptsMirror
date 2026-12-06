#!/usr/bin/env python3
"""Print a safe summary of the nightly reports for the public job log.

This repository is public, and the reports can hold exactly the text the
IP gate withholds: the scanner's findings carry each matched pattern and
its sources, and the generator's problem lists name upstream cards. So
this prints an ALLOWLISTED aggregate only: counts, true/false flags, list
lengths, and enum values checked against their known spellings. No string
read from a report is ever printed, and a field outside the allowlist, or
of an unexpected type, is reported as withheld.

The full reports stay on the runner. They are not uploaded anywhere: this
repository never uses GitHub Actions artifact or cache storage (owner,
December 6, 2026).
"""
import json
import re
import sys
from pathlib import Path

PATTERN_KINDS = ("full_title", "distinctive_title_word", "full_oracle_text")
SCAN_TARGETS = ("card-compiler", "deep-scry", "card-scripts-mirror")

# Pinned card-compiler scripts/scan_scryfall_ip.rs, report schema version 2.
SCANNER_COUNTS = (
    "schema_version", "policy_input_paths_skipped", "patterns_from_scryfall",
    "global_allowlisted_patterns", "configured_mirror_scope_rules",
    "local_exception_patterns", "active_patterns", "tracked_files_considered",
    "text_files_scanned", "binary_files_skipped", "non_regular_paths_skipped",
    "hit_pairs", "omitted_hit_pairs",
)
SCANNER_FLAGS = ("submodules_included", "mirror_scopes_applied")
SCANNER_KIND_COUNTS = ("patterns_by_kind", "active_patterns_by_kind", "hit_pairs_by_pattern_kind")
SCANNER_LISTS = ("pattern_hit_counts", "hits")

# scripts/generate_uuid_trie.rs GenerationReport.
GENERATOR_COUNTS = ("source_scripts", "generated_scripts", "duplicate_identical_scripts")
GENERATOR_LISTS = (
    "missing_mappings", "ambiguous_mappings", "conflicting_scripts", "unaccounted_identities",
    "unmapped_tokens", "unmapped_token_references", "carried_over_cards", "carried_over_tokens",
)

WITHHELD = "withheld (unexpected value)"
SAFE_FILE_NAME = re.compile(r"^[a-z0-9-]+\.json$")


def count(value):
    return str(value) if type(value) is int else WITHHELD


def flag(value):
    return str(value).lower() if type(value) is bool else WITHHELD


def length(value):
    return f"{len(value)} entries" if isinstance(value, list) else WITHHELD


def kind_counts(value):
    if not isinstance(value, dict):
        return WITHHELD
    shown = [f"{kind}={value[kind]}" for kind in PATTERN_KINDS if type(value.get(kind)) is int]
    other = len(value) - len(shown)
    text = ", ".join(shown) if shown else "none"
    return text + (f" (+{other} withheld)" if other else "")


def scanner_lines(data):
    target = data.get("target")
    yield f"target: {target if target in SCAN_TARGETS else WITHHELD}"
    for key in SCANNER_FLAGS:
        yield f"{key}: {flag(data.get(key))}"
    for key in SCANNER_COUNTS:
        yield f"{key}: {count(data.get(key))}"
    for key in SCANNER_KIND_COUNTS:
        yield f"{key}: {kind_counts(data.get(key))}"
    for key in SCANNER_LISTS:
        yield f"{key}: {length(data.get(key))}"


def generator_lines(data):
    for key in GENERATOR_COUNTS:
        yield f"{key}: {count(data.get(key))}"
    for key in GENERATOR_LISTS:
        yield f"{key}: {length(data.get(key))}"


SUMMARIES = {
    "nightly-ip-cards.json": scanner_lines,
    "nightly-ip-tokens.json": scanner_lines,
    "nightly-generate-report.json": generator_lines,
}


def summarize(reports: Path):
    paths = sorted(reports.glob("*.json")) if reports.is_dir() else []
    if not paths:
        yield "No reports were written."
        return
    for path in paths:
        name = path.name if SAFE_FILE_NAME.match(path.name) else "(unexpected file name)"
        summary = SUMMARIES.get(path.name)
        if summary is None:
            yield f"{name}: not an allowlisted report; withheld"
            continue
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            yield f"{name}: unreadable; withheld"
            continue
        if not isinstance(data, dict):
            yield f"{name}: unexpected shape; withheld"
            continue
        yield f"{name}:"
        for line in summary(data):
            yield f"  {line}"


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: summarize_reports.py REPORTS_DIR")
    for line in summarize(Path(sys.argv[1])):
        print(line)


if __name__ == "__main__":
    main()
