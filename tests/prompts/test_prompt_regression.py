"""Prompt regression tests — REAL Claude API calls.

Run: make test-prompts (requires ANTHROPIC_API_KEY)
Skip in CI: make test (uses -m "not slow")

Each test:
1. Loads golden input from tests/prompts/golden/{pipeline}/input_NN.json
2. Loads expected assertions from output_NN.json
3. Builds the prompt message from input data
4. Calls real Claude API with the versioned system prompt
5. Validates response against Pydantic schema
6. Checks content assertions (must_contain, must_not_contain, terminology)
7. Reports any hallucination or quality regression
"""

import json
import os
from pathlib import Path

import pytest

GOLDEN_DIR = Path(__file__).parent / "golden"


def _skip_if_no_api_key():
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key or key == "test" or key.startswith("test"):
        pytest.skip("ANTHROPIC_API_KEY not configured — skipping real API test")


def _load_pairs(pipeline: str) -> list[tuple[dict, dict, str]]:
    """Load input/output golden pairs for a pipeline."""
    pipeline_dir = GOLDEN_DIR / pipeline
    if not pipeline_dir.exists():
        return []

    pairs = []
    for input_file in sorted(pipeline_dir.glob("input_*.json")):
        output_file = input_file.with_name(input_file.name.replace("input_", "output_"))
        if not output_file.exists():
            continue
        with open(input_file, encoding="utf-8") as f:
            inp = json.load(f)
        with open(output_file, encoding="utf-8") as f:
            exp = json.load(f)
        test_id = input_file.stem.replace("input_", "")
        pairs.append((inp, exp, test_id))
    return pairs


def _assert_content(content: str, expected: dict, test_id: str):
    """Run common content assertions."""
    lower = content.lower()

    for term in expected.get("must_contain", []):
        assert term.lower() in lower, f"[{test_id}] Must contain '{term}' — not found in output"

    for term in expected.get("must_not_contain", []):
        assert term.lower() not in lower, f"[{test_id}] Must NOT contain '{term}' (hallucination) — found in output"

    if "min_length" in expected:
        assert len(content) >= expected["min_length"], f"[{test_id}] Output too short: {len(content)} < {expected['min_length']}"

    if "max_length" in expected:
        assert len(content) <= expected["max_length"], f"[{test_id}] Output too long: {len(content)} > {expected['max_length']}"

    for comp in expected.get("mintlify_components", []):
        assert f"<{comp}" in content, f"[{test_id}] Mintlify component <{comp}> not found"

    for section in expected.get("required_sections", []):
        assert section in content, f"[{test_id}] Required section '{section}' not found"

    term_check = expected.get("terminology_check", {})
    for forbidden in term_check.get("forbidden", []):
        assert forbidden.lower() not in lower, f"[{test_id}] Forbidden term '{forbidden}' found (should use RetailGrid terminology)"
    for required in term_check.get("required", []):
        assert required.lower() in lower, f"[{test_id}] Required terminology '{required}' not found"


# ═══════════════════════════════════════════
# DOC-GENERATOR REGRESSION
# ═══════════════════════════════════════════

@pytest.mark.slow
@pytest.mark.regression
class TestDocGeneratorRegression:

    @pytest.mark.parametrize(
        "inp,exp,test_id",
        _load_pairs("doc-generator"),
        ids=lambda x: x if isinstance(x, str) else "",
    )
    def test_doc_generator(self, inp, exp, test_id):
        _skip_if_no_api_key()

        from src.agents.base import BaseAgent
        from src.schemas.models import DocDraft

        agent = BaseAgent()
        system_prompt = agent.load_prompt("doc-generator/v1.md")

        rag = inp.get("rag_context", "")
        diff = inp.get("code_diff", "")
        user_message = f"""{inp['feature_summary']}
"""
        if diff:
            user_message += f"\n## Code Changes\n{diff}\n"
        if rag:
            user_message += f"\n## Related Existing Documentation\n{rag}\n"
        else:
            user_message += "\n## Related Existing Documentation\nNo related documentation found.\n"
        user_message += "\n## Task\nGenerate a complete Mintlify MDX documentation page for this feature."

        result, usage = agent.call(
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=DocDraft,
        )

        # Schema validation
        assert result is not None, f"[{test_id}] DocDraft is None"
        assert result.mdx_content, f"[{test_id}] mdx_content is empty"
        assert result.title, f"[{test_id}] title is empty"
        assert result.target_path, f"[{test_id}] target_path is empty"

        # Confidence check
        if "confidence_expected" in exp:
            assert result.confidence in exp["confidence_expected"], \
                f"[{test_id}] Confidence '{result.confidence}' not in expected {exp['confidence_expected']}"

        # Content assertions
        _assert_content(result.mdx_content, exp, test_id)

        # Cost tracking
        print(f"\n  [{test_id}] tokens: {usage['input_tokens']}in/{usage['output_tokens']}out, cost: ${usage['cost']:.4f}")


# ═══════════════════════════════════════════
# CHANGELOG REGRESSION
# ═══════════════════════════════════════════

@pytest.mark.slow
@pytest.mark.regression
class TestChangelogRegression:

    @pytest.mark.parametrize(
        "inp,exp,test_id",
        _load_pairs("changelog"),
        ids=lambda x: x if isinstance(x, str) else "",
    )
    def test_changelog(self, inp, exp, test_id):
        _skip_if_no_api_key()

        from src.agents.base import BaseAgent
        from src.schemas.models import ChangelogEntry

        agent = BaseAgent()
        system_prompt = agent.load_prompt("changelog/v1.md")

        cycle = inp["cycle"]
        issues = inp["issues"]
        issues_text = "\n".join(
            f"- {i['identifier']}: {i['title']}\n  Description: {i.get('description', 'No description')[:200]}"
            for i in issues
        )

        user_message = f"""## Cycle Info
Name: {cycle['name']}
Period: {cycle['startsAt']} → {cycle['endsAt']}

## Completed Issues ({len(issues)} total)
{issues_text}

## Task
Generate a user-friendly changelog entry for this release cycle.
"""

        result, usage = agent.call(
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=ChangelogEntry,
        )

        assert result is not None
        assert result.mdx_content

        # Item count check
        if "expected_item_count_min" in exp:
            assert len(result.items) >= exp["expected_item_count_min"], \
                f"[{test_id}] Too few items: {len(result.items)} < {exp['expected_item_count_min']}"
        if "expected_item_count_max" in exp:
            assert len(result.items) <= exp["expected_item_count_max"], \
                f"[{test_id}] Too many items: {len(result.items)} > {exp['expected_item_count_max']}"

        # Category check
        if "categories_expected" in exp:
            actual_cats = {item.category.value if hasattr(item.category, "value") else item.category for item in result.items}
            for cat in exp["categories_expected"]:
                assert cat in actual_cats, f"[{test_id}] Expected category '{cat}' not found in {actual_cats}"

        # Internal changes should be skipped
        if "internal_changes_skipped" in exp:
            all_issue_ids = [item.linear_issue_id for item in result.items]
            for skip_id in exp["internal_changes_skipped"]:
                assert skip_id not in all_issue_ids, \
                    f"[{test_id}] Internal change {skip_id} should have been skipped"

        _assert_content(result.mdx_content, exp, test_id)

        print(f"\n  [{test_id}] {len(result.items)} items, cost: ${usage['cost']:.4f}")


# ═══════════════════════════════════════════
# DOC-QA REGRESSION
# ═══════════════════════════════════════════

@pytest.mark.slow
@pytest.mark.regression
class TestDocQARegression:

    @pytest.mark.parametrize(
        "inp,exp,test_id",
        _load_pairs("doc-qa"),
        ids=lambda x: x if isinstance(x, str) else "",
    )
    def test_doc_qa(self, inp, exp, test_id):
        _skip_if_no_api_key()

        from src.agents.base import BaseAgent
        from src.schemas.models import InconsistencyReport

        agent = BaseAgent(model=os.environ.get("ANTHROPIC_MODEL_QA", "claude-haiku-4-5-20251001"))
        system_prompt = agent.load_prompt("doc-qa/v1.md")

        user_message = f"""## Documentation Page
Path: {inp['doc_path']}

Content:
{inp['doc_content']}

## UI Text Strings (from app.retailgrid.io)
{inp['ui_text_strings']}

## Check this documentation against the live product UI.
"""

        result, usage = agent.call(
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=InconsistencyReport,
        )

        assert result is not None

        count = len(result.inconsistencies)

        if "min_inconsistencies" in exp:
            assert count >= exp["min_inconsistencies"], \
                f"[{test_id}] Too few inconsistencies: {count} < {exp['min_inconsistencies']}"
        if "max_inconsistencies" in exp:
            assert count <= exp["max_inconsistencies"], \
                f"[{test_id}] Too many inconsistencies: {count} > {exp['max_inconsistencies']}"

        if "expected_issue_types" in exp and exp["expected_issue_types"]:
            actual_types = {i.issue_type for i in result.inconsistencies}
            for etype in exp["expected_issue_types"]:
                assert etype in actual_types, f"[{test_id}] Expected issue type '{etype}' not found in {actual_types}"

        print(f"\n  [{test_id}] {count} inconsistencies found, cost: ${usage['cost']:.4f}")


# ═══════════════════════════════════════════
# STRUCTURE-ANALYZER REGRESSION
# ═══════════════════════════════════════════

@pytest.mark.slow
@pytest.mark.regression
class TestStructureAnalyzerRegression:

    @pytest.mark.parametrize(
        "inp,exp,test_id",
        _load_pairs("structure-analyzer"),
        ids=lambda x: x if isinstance(x, str) else "",
    )
    def test_structure_analyzer(self, inp, exp, test_id):
        _skip_if_no_api_key()

        from src.agents.base import BaseAgent
        from src.schemas.models import StructureReport

        agent = BaseAgent()
        system_prompt = agent.load_prompt("structure-analyzer/v1.md")

        nav = json.dumps(inp["navigation"], indent=2)
        files = "\n".join(f"- {f}" for f in inp["doc_files"])

        user_message = f"""## Current Navigation (mint.json)
```json
{nav}
```

## All Doc Files ({len(inp['doc_files'])} total)
{files}

## Task
Analyze this docs structure and propose improvements.
"""

        result, usage = agent.call(
            system_prompt=system_prompt,
            user_message=user_message,
            output_schema=StructureReport,
        )

        assert result is not None

        if "min_suggestions" in exp:
            assert len(result.suggestions) >= exp["min_suggestions"], \
                f"[{test_id}] Too few suggestions: {len(result.suggestions)}"
        if "max_suggestions" in exp:
            assert len(result.suggestions) <= exp["max_suggestions"]

        # Orphan page detection
        if "orphan_pages_expected" in exp:
            for orphan in exp["orphan_pages_expected"]:
                assert orphan in result.orphan_pages, \
                    f"[{test_id}] Expected orphan page '{orphan}' not detected"

        print(f"\n  [{test_id}] {len(result.suggestions)} suggestions, {len(result.orphan_pages)} orphans, cost: ${usage['cost']:.4f}")
