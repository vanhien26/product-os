# Product OS

[![Python](https://img.shields.io/badge/python-%E2%89%A53.10-blue)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-12%20tools-6f42c1)](#work-with-an-ai-agent)
[![Verify](https://img.shields.io/badge/verify-15%20checks-brightgreen)](scripts/verify.sh)

![Product OS operating loop](assets/product-os-overview-v2.png)

**A toolkit for technical SEO audits, GEO research, AI citation tracking, and web growth reviews.** Product OS helps SEO specialists, content teams, and web growth teams inspect a website, identify pages worth improving, connect search and conversion data, and revisit the results after changes ship.

It runs inside a project repository. After onboarding, it scans the public website and produces a technical report plus a web review. When you connect data sources, it can add search demand, AI citations, funnel events, ad spend, and actual commerce data to the picture. It does not promise rankings, citations, brand growth, or sales from a scan alone.

**Useful if you own:** an ecommerce site, a content site, or a product website and need to connect SEO work with brand visibility and conversion outcomes. Start with a public URL; add GA4, Google Search Console, Bing, Clarity, or commerce data as those sources become available.

**What you get after the first scan:** `reports/web_scan.md` lists observed technical issues and affected URLs; `reports/web_review.md` organizes follow-up work across technical SEO, content, topical authority, trust, and CRO. The reports explicitly state scan coverage and missing data. See [how to run the first scan](#start-with-a-website).

## The problems it helps solve

| Your question | What Product OS can contribute | What you decide |
|---|---|---|
| Why are important pages hard to discover? | Scan HTTP status, robots rules, `noindex`, canonical hints, sitemap coverage, internal links, and selected on-page signals. Add GSC URL Inspection and PageSpeed Insights when configured. | Which template, URL, or deployment rule to fix first. |
| Which content should we improve? | Match scanned URLs with GSC page data and show the affected pages. The review protocol guides checks for search intent, topical coverage, and content evidence. | Whether to update, consolidate, create, or leave a page alone after reading it and checking demand. |
| Is our brand visible in AI answers? | Store Bing AI Performance and Clarity AI Visibility citations by source, page or query view, and period after a normalized import. | Whether a change in citation activity is meaningful after checking the source's scope and comparable periods. |
| Does search traffic create business value? | Bring GA4 funnel data and optional backend commerce data into a local data mart. Compare them with search and paid media signals. | Which journey or CTA deserves a conversion experiment, and how to measure its outcome. |
| Did the work help? | Record a baseline, target, owner, and review date in the decision log; rerun scans and refresh source data. | Keep, revise, or stop the change based on verified results. |

**For brand growth:** Make useful pages discoverable, check whether key claims have credible evidence and clear ownership, review gaps in the topics your audience actually searches for, and observe citations where data is available. Content quality and E-E-A-T require human review; the scanner cannot certify them.

**For sales growth:** Connect landing page intent to the next user action, inspect funnel measurement, and reconcile reported conversions with backend orders where available. Product OS supports a measurable CRO workflow; it does not automatically attribute revenue to an SEO fix.

## How the workflow works

```mermaid
flowchart LR
    A["Onboard project<br/>inspect codebase"] --> B["Scan website<br/>find page issues"]
    B --> C["Connect search,<br/>citation and funnel data"]
    C --> D["Review content,<br/>trust and conversion"]
    D --> E["Fix and record<br/>a decision"]
    E --> F["Measure the result<br/>against baseline"]
    F --> B
```

The scan gives you evidence from public HTML and HTTP. The generated `reports/web_review.md` groups issues and points to technical SEO, content, topical authority, E-E-A-T, and CRO checks. A reviewer must inspect the actual pages before approving content or brand recommendations. The [SEO/GEO review protocol](packs/web-analytics/seo_geo_review.md) explains the evidence needed for each decision.

## Start with a website

Install the CLI with [uv](https://docs.astral.sh/uv/):

```bash
uv tool install git+https://github.com/vanhien26/product-os.git
```

Run these commands from the repository that owns the website:

```bash
cd my-website
product-os init       # Add ./product-os/ to the repository
product-os setup      # Create the Python environment and local data mart
product-os probe      # Inspect the host codebase and analytics SDKs
product-os intake     # Enter project details, then scan the public website
product-os verify     # Check the workspace
```

`intake` asks for the project name, website URL, goals, funnel, and available data sources. Provide actual values; the template does not invent them. Once onboarding finishes, inspect `product-os/reports/web_scan.md` and `product-os/reports/web_review.md`.

To scan later or limit scope:

```bash
product-os scan --url https://example.com --max-pages 30
product-os review-web
```

The scan is bounded and covers publicly accessible HTML and HTTP. It cannot inspect logged-in journeys or JavaScript rendered content. Use `product-os cwv --url https://example.com` for a separate PageSpeed Insights check when `PSI_API_KEY` is configured. Run `product-os intake --skip-scan` if the site is not ready to scan.

## Add evidence for SEO, GEO, and conversion decisions

Connect only the sources your project has access to. Examples:

```bash
product-os ingest gtm /path/to/gtm-export.json
product-os ingest ga4 --days 30
product-os ingest gsc --days 90
product-os ingest gsc-inspect --from-scan
product-os ingest ai-citations-csv /path/to/normalized-citations.csv
product-os ingest commerce-csv /path/to/orders.csv
product-os ingest meta-ads-csv /path/to/meta-ads-export.csv
product-os query --check-dataset
product-os dashboard
```

| Source | The question it helps answer | Access needed |
|---|---|---|
| Google Search Console | Which queries and pages get search exposure? Are selected URLs indexed? | Verified property; API access or CSV for search data. |
| GA4 and GTM | Do visitors take the intended next step? Are events defined correctly? | Configured property, event map, and API access or exports. |
| Bing Webmaster Tools | Which pages appear as citations in supported AI answers? | Verified site and an AI Performance export normalized to the citation CSV format. |
| Microsoft Clarity | What citation activity appears in AI Visibility? How do identified AI referrals behave after a click? | Verified AI Visibility domain for citation data; Clarity access for referral analysis. |
| Backend or CMS | Did a measured journey produce real orders or revenue? | Project specific adapter or supported commerce CSV. |
| Meta Ads | How does paid spend compare with business outcomes? | Read-only Insights access or CSV export. |

The current Product OS citation importer reads a **normalized CSV**. Bing AI Performance and Clarity AI Visibility are not authenticated directly by this repository. Citation counts do not equal clicks or sales, and the two sources may overlap. Keep source, view, and reporting period separate. See the [AI citation data contract](packs/web-analytics/ai_citations.md).

Run `product-os doctor` to inspect connection readiness. Check `dataset_mode` before interpreting reports: `sample` means demonstration data, not real business performance. The static dashboard is a local summary of available data, not a live analytics connection.

## Turn findings into work

1. **Fix access and indexing blockers.** Start with affected URLs, the exact HTTP or HTML evidence, and a way to verify the repair. Check GSC and Core Web Vitals separately when available.
2. **Improve the answer on the page.** Compare queries, page intent, claims, sources, authorship, and links to relevant next steps. Use the content review protocol to decide whether a rewrite or new page is justified.
3. **Improve the path to conversion.** Inspect CTA placement, form or checkout steps, event coverage, and actual orders. Choose a small test with a baseline and guardrails.
4. **Review the outcome.** Record the decision and review date, rerun the scan, and compare like-for-like GSC, citation, funnel, and revenue periods. Use `product-os loop` to run selected recurring checks.

Google's [guidance for AI features](https://developers.google.com/search/docs/appearance/ai-features) keeps foundational SEO practices relevant. Its [people-first content guidance](https://developers.google.com/search/docs/fundamentals/creating-helpful-content) supports the human content review step. [Bing AI Performance](https://www.bing.com/webmasters/help/ai-performance-9f8e7d6c) reports citation activity, but says that trends alone do not establish why they changed.

## Work with an AI agent

Product OS exposes 12 MCP tools for dataset checks, funnel and search queries, ad and commerce queries, decision logging, project context, and knowledge search. Configure your MCP client:

```json
{
  "mcpServers": {
    "product-os": {
      "command": "product-os",
      "args": ["mcp"],
      "env": { "PRODUCT_OS_ROOT": "/path/to/my-website/product-os" }
    }
  }
}
```

The tools are `product_os_status`, `check_dataset`, `query_funnel`, `query_funnel_summary`, `query_search`, `query_commerce`, `query_ads`, `check_ads_action_guard`, `list_decisions`, `log_decision`, `get_project_profile`, and `search_knowledge`.

## Project rules and documentation

- Compare business metrics with a target, baseline, benchmark, or comparable period.
- Keep data source, reporting period, and freshness with every conclusion.
- Keep credentials outside Git. Use environment variables or the supported local encrypted vault.
- Record a review date for decisions so the team can check outcomes.

Read [Onboarding](ONBOARDING.md) for setup details, [Operating Loop](00_HARNESS_CORE/OPERATING_LOOP.md) for the recurring workflow, [web analytics](packs/web-analytics/README.md) for source adapters, [Meta Ads](packs/meta-ads/README.md) for paid media boundaries, and the [backend adapter contract](packs/backend-mcp/README.md) for commerce data.

Requires Python 3.10 or newer. `product-os setup` installs workspace dependencies.

For questions or reproducible bugs, [open an issue](https://github.com/vanhien26/product-os/issues). This public repository is currently marked `Proprietary` in `pyproject.toml`; its public visibility does not grant an open-source license.
