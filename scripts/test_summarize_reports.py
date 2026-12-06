"""The public job log never shows text the IP gate withholds.

A synthetic REJECTED scanner report and generator report put a sentinel
phrase in every string a real report can carry (findings, sources,
distinctive candidates, path-group keys, unknown kinds and fields, the
target, problem lists). The summary must keep the counts and never print
the sentinel.
"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).with_name("summarize_reports.py")
SENTINEL = "Zyx Withheld Oracle Phrase"


def rejected_scanner_report():
    return {
        "schema_version": 2,
        "target": "card-scripts-mirror",
        "submodules_included": False,
        "mirror_scopes_applied": True,
        "configured_mirror_scope_rules": 3,
        "text_files_scanned": 120,
        "hit_pairs": 2,
        "omitted_hit_pairs": 0,
        "hit_pairs_by_pattern_kind": {"full_oracle_text": 2, SENTINEL: 9},
        "hit_pairs_by_path_group": {f"cards/{SENTINEL}": 2},
        "pattern_hit_counts": [{"normalized_pattern": SENTINEL, "files": 2,
                                "sources": [{"kind": "full_oracle_text", "oracle_id": SENTINEL}]}],
        "hits": [{"path": f"cards/00/{SENTINEL}.txt", "normalized_pattern": SENTINEL.lower(),
                  "sources": [{"kind": "full_title", "oracle_id": SENTINEL}]}],
        "distinctive_vocabulary": {"distinctive_candidates": [SENTINEL], "dictionary_command": SENTINEL},
        SENTINEL: SENTINEL,
        "active_patterns": SENTINEL,
    }


def generator_report():
    problem = {"source": f"{SENTINEL}.txt", "name": SENTINEL}
    return {
        "source_scripts": 10, "generated_scripts": 8, "duplicate_identical_scripts": 0,
        "missing_mappings": [problem], "ambiguous_mappings": [], "conflicting_scripts": [],
        "unaccounted_identities": [], "unmapped_tokens": [SENTINEL],
        "unmapped_token_references": [problem, problem], "carried_over_cards": [1, 2, 3],
        "carried_over_tokens": [],
    }


class SummaryTests(unittest.TestCase):
    def run_summary(self, files):
        with tempfile.TemporaryDirectory() as directory:
            for name, content in files.items():
                (Path(directory) / name).write_text(content)
            result = subprocess.run([sys.executable, str(SCRIPT), directory],
                                    capture_output=True, text=True, check=True)
        return result.stdout

    def assert_no_sentinel(self, output):
        lowered = output.lower()
        for fragment in (SENTINEL, "zyx", "withheld oracle", "oracle phrase"):
            self.assertNotIn(fragment.lower(), lowered)

    def test_rejected_report_shows_counts_but_never_the_match_text(self):
        output = self.run_summary({
            "nightly-ip-cards.json": json.dumps(rejected_scanner_report()),
            "nightly-generate-report.json": json.dumps(generator_report()),
            "generate-report.json": json.dumps(generator_report()),
            f"{SENTINEL}.json": "{}",
        })
        self.assert_no_sentinel(output)
        for line in ("target: card-scripts-mirror", "hit_pairs: 2", "text_files_scanned: 120",
                     "hit_pairs_by_pattern_kind: full_oracle_text=2 (+1 withheld)", "hits: 1 entries",
                     "active_patterns: withheld (unexpected value)", "missing_mappings: 1 entries",
                     "unmapped_token_references: 2 entries", "generate-report.json: not an allowlisted report; withheld",
                     "(unexpected file name): not an allowlisted report; withheld"):
            self.assertIn(line, output)

    def test_an_unknown_target_is_withheld(self):
        report = rejected_scanner_report()
        report["target"] = SENTINEL
        output = self.run_summary({"nightly-ip-tokens.json": json.dumps(report)})
        self.assert_no_sentinel(output)
        self.assertIn("target: withheld (unexpected value)", output)

    def test_empty_and_unreadable_reports(self):
        self.assertIn("No reports were written.", self.run_summary({}))
        output = self.run_summary({"nightly-ip-cards.json": f"not json {SENTINEL}"})
        self.assert_no_sentinel(output)
        self.assertIn("unreadable; withheld", output)


if __name__ == "__main__":
    unittest.main()
