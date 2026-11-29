# Example website audit

This is a **synthetic demonstration**, generated from fictional HTML at `example.test`. It contains no customer data, measured traffic, rankings, AI citations, or sales. The raw reports use the current Product OS report language, Vietnamese. This page explains the findings in English.

![Illustrative preview of the generated findings](../../assets/sample-audit-preview.svg)

## What the scanner observed

| Page | Observation | First check |
|---|---|---|
| `/retired` | The home page links to a URL returning HTTP 404. | Restore the destination or remove or update the link. |
| `/pricing` | The response includes `X-Robots-Tag: noindex`. | Confirm whether excluding this pricing page from indexing is intentional. |
| `/` and `/pricing` | Both pages have little body text in this fixture. | Read each page and its search intent before deciding whether more content is useful. |

Read the generated [technical scan](web_scan.md) and [follow-up web review](web_review.md). The review says that GSC and AI citation data are missing, so it does not rank these findings by search demand or claim a conversion impact.

## Recreate the reports

From the Product OS repository root:

```bash
./.venv/bin/python examples/sample-audit/generate.py
```

The generator uses an in-memory fetcher and does not request `example.test` or any other website. It calls the same scanner and report builders used after onboarding, then fixes the synthetic report timestamp so the committed example remains reproducible.
