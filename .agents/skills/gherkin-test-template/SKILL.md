---
name: gherkin-test-template
description: Create Gherkin test templates and data-driven .feature scenarios with Feature, Scenario Outline, and Examples sections.
---

# Gherkin Test Template

Use [scenario-outline.feature](assets/scenario-outline.feature) as the starting point. Return the template as-is when the user asks for a blank scaffold.

When the user supplies a behavior, replace the bracketed text with the feature, scenario, steps, and test data. Write the `Given` as the starting state, the `When` as the action, and the `Then` as an observable outcome. Reuse matching step wording and formatting from the project when available.

Match every `<parameter>` in the outline to an `Examples` column with the same name. Use one row per case with concrete inputs and expected outcomes.
