"""Prompt schema validation tests — NO API calls, runs fast.

Validates that:
1. Golden data files are well-formed and complete
2. Factory-generated data passes Pydantic schemas
3. Content rules are internally consistent
4. Prompt files exist and are non-empty

Runs with `make test` (always, no API key needed).
"""

import json
from pathlib import Path

import pytest

from src.schemas.models import (
    ChangelogEntry,
    DocDraft,
    InconsistencyReport,
    StructureReport,
)
from tests.factories import (
    ChangelogResponseFactory,
    DocDraftResponseFactory,
)

GOLDEN_DIR = Path(__file__).parent / "golden"
PROMPTS_DIR = Path(__file__).parent.parent.parent / "src" / "prompts"


def _load_pairs(pipeline: str) -> list[tuple[dict, dict, str]]:
    pipeline_dir = GOLDEN_DIR / pipeline
    if not pipeline_dir.exists():
        return []
    pairs = []
    for inp_file in sorted(pipeline_dir.glob("input_*.json")):
        out_file = inp_file.with_name(inp_file.name.replace("input_", "output_"))
        if not out_file.exists():
            continue
        with open(inp_file, encoding="utf-8") as f:
            inp = json.load(f)
        with open(out_file, encoding="utf-8") as f:
            out = json.load(f)
        pairs.append((inp, out, inp_file.stem.replace("input_", "")))
    return pairs


# ═══════════════════════════════════════════
# GOLDEN DATA FORMAT VALIDATION
# ═══════════════════════════════════════════

class TestGoldenDataIntegrity:
    """Verify golden data files are well-formed."""

    @pytest.mark.parametrize("inp,exp,tid", _load_pairs("doc-generator"), ids=lambda x: x if isinstance(x, str) else "")
    def test_doc_generator_golden_format(self, inp, exp, tid):
        assert "feature_summary" in inp, f"[{tid}] Missing feature_summary in input"
        assert "schema_valid" in exp, f"[{tid}] Missing schema_valid in output"
        assert "must_contain" in exp, f"[{tid}] Missing must_contain in output"
        if "min_length" in exp and "max_length" in exp:
            assert exp["min_length"] <= exp["max_length"], f"[{tid}] min > max length"

    @pytest.mark.parametrize("inp,exp,tid", _load_pairs("changelog"), ids=lambda x: x if isinstance(x, str) else "")
    def test_changelog_golden_format(self, inp, exp, tid):
        assert "cycle" in inp, f"[{tid}] Missing cycle in input"
        assert "issues" in inp, f"[{tid}] Missing issues in input"
        assert len(inp["issues"]) > 0, f"[{tid}] Empty issues list"
        assert "schema_valid" in exp

    @pytest.mark.parametrize("inp,exp,tid", _load_pairs("doc-qa"), ids=lambda x: x if isinstance(x, str) else "")
    def test_doc_qa_golden_format(self, inp, exp, tid):
        assert "doc_content" in inp, f"[{tid}] Missing doc_content"
        assert "ui_text_strings" in inp, f"[{tid}] Missing ui_text_strings"
        assert "schema_valid" in exp

    @pytest.mark.parametrize("inp,exp,tid", _load_pairs("structure-analyzer"), ids=lambda x: x if isinstance(x, str) else "")
    def test_structure_golden_format(self, inp, exp, tid):
        assert "navigation" in inp, f"[{tid}] Missing navigation"
        assert "doc_files" in inp, f"[{tid}] Missing doc_files"


# ═══════════════════════════════════════════
# FACTORY → SCHEMA VALIDATION
# ═══════════════════════════════════════════

class TestFactorySchemaCompat:
    """Factory output matches Pydantic schemas."""

    def test_doc_draft_factory_valid(self):
        data = DocDraftResponseFactory()
        parsed = DocDraft.model_validate(data)
        assert parsed.title
        assert parsed.mdx_content
        assert parsed.confidence in ("high", "medium", "low")

    def test_doc_draft_invalid_fails(self):
        data = DocDraftResponseFactory(invalid_schema=True)
        with pytest.raises(Exception):
            DocDraft.model_validate(data)

    def test_changelog_factory_valid(self):
        data = ChangelogResponseFactory()
        parsed = ChangelogEntry.model_validate(data)
        assert parsed.version
        assert len(parsed.items) > 0

    def test_doc_draft_has_retailgrid_terms(self):
        data = DocDraftResponseFactory()
        assert "workbook" in data["mdx_content"].lower()

    def test_doc_draft_no_developer_jargon(self):
        data = DocDraftResponseFactory()
        content = data["mdx_content"].lower()
        assert "api endpoint" not in content
        assert "curl" not in content


# ═══════════════════════════════════════════
# PROMPT FILE EXISTENCE
# ═══════════════════════════════════════════

class TestPromptFilesExist:
    """Verify all prompt files exist and are non-empty."""

    @pytest.mark.parametrize("prompt_path", [
        "doc-generator/v1.md",
        "changelog/v1.md",
        "doc-qa/v1.md",
        "structure-analyzer/v1.md",
    ])
    def test_prompt_file_exists_and_nonempty(self, prompt_path):
        full = PROMPTS_DIR / prompt_path
        assert full.exists(), f"Prompt file missing: {prompt_path}"
        content = full.read_text(encoding="utf-8")
        assert len(content) > 100, f"Prompt file too short: {prompt_path} ({len(content)} chars)"

    @pytest.mark.parametrize("prompt_path", [
        "doc-generator/v1.md",
        "changelog/v1.md",
        "doc-qa/v1.md",
        "structure-analyzer/v1.md",
    ])
    def test_prompt_has_output_format(self, prompt_path):
        """Every prompt must define an output format section."""
        content = (PROMPTS_DIR / prompt_path).read_text(encoding="utf-8")
        assert "Output Format" in content or "output format" in content.lower(), \
            f"{prompt_path} missing Output Format section"

    @pytest.mark.parametrize("prompt_path", [
        "doc-generator/v1.md",
        "changelog/v1.md",
        "doc-qa/v1.md",
        "structure-analyzer/v1.md",
    ])
    def test_prompt_has_hallucination_guard(self, prompt_path):
        """Every prompt must have hallucination prevention rules."""
        content = (PROMPTS_DIR / prompt_path).read_text(encoding="utf-8")
        assert "hallucination" in content.lower(), \
            f"{prompt_path} missing Hallucination Prevention section"

    @pytest.mark.parametrize("prompt_path", [
        "doc-generator/v1.md",
        "changelog/v1.md",
        "doc-qa/v1.md",
        "structure-analyzer/v1.md",
    ])
    def test_prompt_has_terminology(self, prompt_path):
        """Every prompt must include RetailGrid terminology section."""
        content = (PROMPTS_DIR / prompt_path).read_text(encoding="utf-8")
        assert "workbook" in content.lower(), \
            f"{prompt_path} missing RetailGrid terminology (workbook)"


# ═══════════════════════════════════════════
# GOLDEN PAIR COUNT
# ═══════════════════════════════════════════

class TestGoldenPairCoverage:
    """Ensure minimum golden data coverage per pipeline."""

    @pytest.mark.parametrize("pipeline,min_pairs", [
        ("doc-generator", 3),
        ("changelog", 3),
        ("doc-qa", 3),
        ("structure-analyzer", 1),
    ])
    def test_minimum_golden_pairs(self, pipeline, min_pairs):
        pairs = _load_pairs(pipeline)
        assert len(pairs) >= min_pairs, \
            f"{pipeline} has only {len(pairs)} golden pairs, need at least {min_pairs}"
