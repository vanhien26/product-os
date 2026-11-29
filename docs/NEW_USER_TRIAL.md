# First-use trial for Product OS

This is a test plan, not a claim that external users have completed onboarding.

## Goal

Find where a new SEO or web growth practitioner gets stuck between opening the GitHub repository and reading their first audit. Observe 3-5 people who have not used Product OS before. Do not coach them through a step unless they cannot continue.

## Task

Give each person the repository URL and ask them to:

1. Explain what Product OS produces after onboarding.
2. Install it, add it to a disposable project, and run a scan of a public site they are allowed to inspect.
3. Find the affected URL for one technical issue and explain which extra data they would need before claiming a traffic or sales impact.

Record whether each person completes the task, where they pause, any error message, and the time from opening the README to finding a report. Do not record credentials or private analytics data. If no suitable public site is available, ask them to inspect the [synthetic sample audit](../examples/sample-audit/README.md) and mark the live scan step as untested.

## Baseline from an internal dry run

On 2026-11-29, a clean temporary installation completed `uv tool install`, `product-os init`, `product-os setup`, `product-os verify`, and MCP startup on macOS. All 15 verification checks passed. This confirms the commands ran in one environment; it does not measure a new user's understanding or success rate.

## Review decision

After the external trials, fix the most repeated blocker before promoting the repository. Track completed first audits as the main usability outcome. Track GitHub visitors, clones, issues, and stars as separate discovery and engagement signals; clone counts alone do not identify unique users.
