"""Tests for hallucination guard validation."""

from src.validators.hallucination import HallucinationGuard


class TestHallucinationGuard:
    def setup_method(self):
        self.guard = HallucinationGuard()

    def test_valid_content_passes(self):
        result = self.guard.validate(
            generated_content='Use the **Batch Update** feature to update prices.',
            source_texts=["Batch Update feature allows bulk price changes"],
            confidence="high",
        )
        assert result["valid"] is True
        assert result["confidence"] == "high"

    def test_fabricated_feature_warns(self):
        result = self.guard.validate(
            generated_content='The **AI Auto-Optimizer** will automatically adjust prices.',
            source_texts=["Manual price update feature"],
            confidence="high",
        )
        assert len(result["warnings"]) > 0
        assert result["confidence"] == "medium"

    def test_multiple_fabrications_lower_confidence(self):
        result = self.guard.validate(
            generated_content='''
            Use "Smart Pricing Engine" to optimize.
            The "Revenue Maximizer" will help.
            Check "Demand Predictor" results.
            The "Competitor Tracker" shows data.
            ''',
            source_texts=["Basic pricing feature"],
            confidence="high",
        )
        assert result["confidence"] == "low"
        assert result["valid"] is False

    def test_fabricated_version_warns(self):
        result = self.guard.validate(
            generated_content="This feature was added in v3.5.0 release.",
            source_texts=["New pricing feature added"],
            confidence="high",
        )
        assert any("v3.5.0" in w for w in result["warnings"])

    def test_empty_content_passes(self):
        result = self.guard.validate(
            generated_content="Simple content without bold terms.",
            source_texts=["Simple content"],
            confidence="high",
        )
        assert result["valid"] is True
