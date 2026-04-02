"""Test helper functions — realistic diff, MDX, and signature generation."""

import hashlib
import hmac


def generate_realistic_diff(size: str = "normal") -> str:
    """Generate a realistic git diff for RetailGrid code changes."""
    if size == "large":
        # >100K chars for truncation testing
        lines = [
            "diff --git a/src/columns/elasticity.py b/src/columns/elasticity.py",
            "new file mode 100644",
            "--- /dev/null",
            "+++ b/src/columns/elasticity.py",
            "@@ -0,0 +1,500 @@",
        ]
        for i in range(2000):
            lines.append(f"+    def calculate_elasticity_{i}(self, price, demand):")
            lines.append(f"+        return (demand / price) * {i}")
        return "\n".join(lines)

    return """diff --git a/src/columns/elasticity.py b/src/columns/elasticity.py
new file mode 100644
--- /dev/null
+++ b/src/columns/elasticity.py
@@ -0,0 +1,45 @@
+\"\"\"Price elasticity column for RetailGrid workbook.\"\"\"
+
+from src.columns.base import BaseColumn
+
+
+class ElasticityColumn(BaseColumn):
+    name = "price_elasticity"
+    display_name = "Price Elasticity"
+
+    def calculate(self, price_history, demand_history):
+        if not price_history or not demand_history:
+            return None
+        pct_price = (price_history[-1] - price_history[0]) / price_history[0]
+        pct_demand = (demand_history[-1] - demand_history[0]) / demand_history[0]
+        if pct_price == 0:
+            return 0
+        return round(pct_demand / pct_price, 2)

diff --git a/src/ui/components/ElasticityBadge.tsx b/src/ui/components/ElasticityBadge.tsx
new file mode 100644
--- /dev/null
+++ b/src/ui/components/ElasticityBadge.tsx
@@ -0,0 +1,20 @@
+export function ElasticityBadge({ value }: { value: number }) {
+  const color = value > 1 ? "red" : value > 0.5 ? "yellow" : "green";
+  return <Badge color={color}>{value.toFixed(2)}</Badge>;
+}
"""


def generate_realistic_mdx() -> str:
    """Generate a realistic Mintlify MDX document with RetailGrid terminology."""
    return """---
title: "How to Use Price Elasticity Columns"
description: "Add and configure price elasticity columns in your workbook"
icon: "chart-line"
---

Price elasticity helps you understand how sensitive demand is to price changes. This guide shows you how to add and use elasticity columns in your RetailGrid workbook.

## Prerequisites

- You have a workbook with at least one pricing column
- You have historical price and demand data imported

<Steps>
  <Step title="Open your workbook">
    Navigate to your workspace and open the workbook where you want to add elasticity data.
  </Step>
  <Step title="Add a new column">
    Click the **+ Add Column** button in the workbook toolbar. Select **Price Elasticity** from the column type dropdown.

    <!-- SCREENSHOT: Column type dropdown with Price Elasticity highlighted -->
  </Step>
  <Step title="Configure the column">
    Select the price column and demand column that the elasticity calculation should use. Click **Apply**.
  </Step>
  <Step title="Review results">
    The elasticity values will appear in your new column. Values greater than 1.0 indicate elastic demand (price-sensitive).
  </Step>
</Steps>

## Understanding Elasticity Values

| Value | Meaning | Action |
|-------|---------|--------|
| > 1.0 | Elastic | Price decreases may increase revenue |
| = 1.0 | Unit elastic | Revenue is maximized |
| < 1.0 | Inelastic | Price increases won't significantly reduce demand |

<Note>
Elasticity values are recalculated automatically when you update price or demand data in your workbook.
</Note>

<Tip>
Use the enrichment feature to automatically pull demand data from your connected data sources.
</Tip>

## Related Features

- [Setting Up Pricing Columns](/guides/pricing-columns)
- [Importing Historical Data](/guides/data-import)
- [Using Enrichment Columns](/guides/enrichment)
"""


def compute_webhook_signature(payload: bytes, secret: str, prefix: str = "") -> str:
    """Compute HMAC-SHA256 webhook signature."""
    sig = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    return f"{prefix}{sig}"
