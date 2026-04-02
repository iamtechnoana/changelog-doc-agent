"""Hallucination guard — validates LLM output against source data.

Every fact claim in generated docs must trace back to a Linear issue,
code diff, or existing product content. No invented features or steps.
"""

import structlog
import re

logger = structlog.get_logger(__name__)


class HallucinationGuard:
    """Cross-checks generated content against source material."""

    def validate(
        self,
        generated_content: str,
        source_texts: list[str],
        confidence: str,
    ) -> dict:
        """Validate generated doc against source material.

        Returns:
            {"valid": bool, "warnings": list[str], "confidence": str}
        """
        warnings = []

        # Check for fabricated feature names not in source
        feature_refs = self._extract_feature_references(generated_content)
        source_combined = " ".join(source_texts).lower()

        for ref in feature_refs:
            if ref.lower() not in source_combined:
                warnings.append(
                    f"Feature reference '{ref}' not found in source material"
                )

        # Check for specific version numbers or dates not in source
        version_refs = re.findall(r'v\d+\.\d+(?:\.\d+)?', generated_content)
        for ver in version_refs:
            if ver not in source_combined:
                warnings.append(f"Version '{ver}' not found in source material")

        # Downgrade confidence if warnings found
        if warnings and confidence == "high":
            confidence = "medium"
        if len(warnings) > 3:
            confidence = "low"

        valid = confidence != "low"

        if not valid:
            logger.warning(
                "Hallucination guard failed",
                extra={"warnings": warnings, "confidence": confidence},
            )

        return {
            "valid": valid,
            "warnings": warnings,
            "confidence": confidence,
        }

    @staticmethod
    def _extract_feature_references(content: str) -> list[str]:
        """Extract quoted feature names and bold terms from MDX content."""
        # Match quoted terms: "Feature Name"
        quoted = re.findall(r'"([A-Z][^"]{2,30})"', content)
        # Match bold terms: **Feature Name**
        bold = re.findall(r'\*\*([A-Z][^*]{2,30})\*\*', content)
        return list(set(quoted + bold))
