# Prompt Regression Test Setup

**Tarih:** 2026-04-02

---

## Yapı

```
tests/prompts/
├── golden/                              # Input/output golden data çiftleri
│   ├── doc-generator/
│   │   ├── input_01_standard.json       # Standard feature — price elasticity
│   │   ├── output_01_standard.json      # Assertions: must_contain, terminology, length
│   │   ├── input_02_minimal.json        # Edge: title only, no description
│   │   ├── output_02_minimal.json
│   │   ├── input_03_large_diff.json     # Edge: truncated 120K diff
│   │   └── output_03_large_diff.json
│   ├── changelog/
│   │   ├── input_01_standard.json       # Mix: features + improvements + bugs
│   │   ├── output_01_standard.json      # Checks: categories, internal skip
│   │   ├── input_02_all_bugs.json       # Edge: bugfix-only cycle
│   │   ├── output_02_all_bugs.json
│   │   ├── input_03_no_descriptions.json # Edge: issues without descriptions
│   │   └── output_03_no_descriptions.json
│   ├── doc-qa/
│   │   ├── input_01_terminology.json    # "spreadsheet" vs "workbook" conflict
│   │   ├── output_01_terminology.json
│   │   ├── input_02_perfect_match.json  # No inconsistencies expected
│   │   ├── output_02_perfect_match.json
│   │   ├── input_03_ui_unavailable.json # Playwright failed — UI text unavailable
│   │   └── output_03_ui_unavailable.json
│   └── structure-analyzer/
│       ├── input_01_standard.json       # Structure with orphans and gaps
│       └── output_01_standard.json
├── test_prompt_schema_only.py           # FAST — no API, schema + golden format checks
└── test_prompt_regression.py            # SLOW — real Claude API calls
```

## Komutlar

```bash
make test                    # 146 tests (schema-only dahil, slow hariç)
make test-prompts            # Gerçek Claude API çağrısı (ANTHROPIC_API_KEY gerekli)
make test-prompts-regression # Sadece regression marker'lı testler
```

## Golden Data Formatı

**Input dosyası** (`input_NN_name.json`):
- Pipeline'a özgü gerçekçi veriler
- Edge case'ler: boş description, büyük diff, UI unavailable

**Output dosyası** (`output_NN_name.json`):
```json
{
  "schema_valid": true,
  "must_contain": ["workbook", "elasticity"],
  "must_not_contain": ["spreadsheet", "API"],
  "min_length": 400,
  "max_length": 5000,
  "mintlify_components": ["Steps"],
  "required_sections": ["title:", "description:"],
  "confidence_expected": ["high", "medium"],
  "terminology_check": {
    "forbidden": ["spreadsheet", "table"],
    "required": ["workbook", "column"]
  }
}
```

## Test Tipleri

| Tip | Marker | API Call | Ne Test Eder |
|-----|--------|---------|-------------|
| Schema-only | *(yok)* | Hayır | Golden data formatı, factory uyumu, prompt dosya varlığı |
| Regression | `@slow` `@regression` | Evet | Gerçek Claude çıktısı schema'ya uyuyor mu, terminoloji doğru mu, hallucination var mı |

## Golden Pair Sayıları

| Pipeline | Pair Sayısı | Edge Case'ler |
|----------|------------|--------------|
| doc-generator | 3 | Minimal input, large diff |
| changelog | 3 | All bugs, no descriptions |
| doc-qa | 3 | Perfect match, UI unavailable |
| structure-analyzer | 1 | Orphan pages, missing modules |
| **Toplam** | **10** | |

## Schema-Only Test Kontrolleri (her `make test`'te çalışır)

- Golden data formatı doğru mu (gerekli alanlar var mı)
- Factory output Pydantic schema'ya uyuyor mu
- Prompt dosyaları var ve boş değil mi
- Her prompt Output Format bölümü içeriyor mu
- Her prompt Hallucination Prevention bölümü içeriyor mu
- Her prompt RetailGrid terminolojisi içeriyor mu
- Her pipeline en az N golden pair'e sahip mi
