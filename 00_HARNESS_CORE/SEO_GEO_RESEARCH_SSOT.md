# SEO/GEO/AEO RESEARCH SSOT

> Version: 1.1 | Cập nhật: 2026-12-01 | Vai trò: Single Source of Truth cho mọi quyết định
> technical SEO, GEO (Generative Engine Optimization), AEO (Answer Engine
> Optimization) trong product_os.
>
> Nguyên tắc dùng: mọi check trong `scripts/scan_web.py`, framework trong
> `packs/web-analytics/seo_geo_review.md` và skills `seo-*` phải truy được
> về nguồn trong file này. Không đưa khuyến nghị không có nguồn.
> Nguồn web cần verify lại định kỳ (quý) vì search landscape đổi nhanh.

---

## 1. NGUỒN CHÍNH THỐNG (ưu tiên cao nhất)

| Nguồn | URL | Phạm vi |
|---|---|---|
| Google Search Central - Core Updates | https://developers.google.com/search/docs/appearance/core-updates | Cơ chế core update, cách đánh giá traffic drop |
| Google Search Central - AI Features | https://developers.google.com/search/docs/appearance/ai-features | AI Overviews, AI Mode, query fan-out, không yêu cầu tối ưu riêng |
| Google Search Central - Gen AI Controls | https://developers.google.com/search/docs/fundamentals/gen-ai-controls | Phân biệt training vs grounding, nosnippet/data-nosnippet |
| Google Search Central Blog | https://developers.google.com/search/blog/2025/05/succeeding-in-ai-search | Best practices cho AI search (5/2025) |
| Google Search Status Dashboard | https://status.search.google.com | Xác nhận rollout update theo thời gian thực |
| Search Engine Land - 2025 updates review | https://searchengineland.com/google-algorithm-updates-2025-in-review-3-core-updates-and-1-spam-update-466450 | Timeline update 2025 |
| SISTRIX Core Update analysis | https://www.sistrix.com/blog/google-december-2025-core-update-information-and-analysis/ | Winners/losers theo domain |

---

## 2. TIMELINE GOOGLE ALGORITHM UPDATES 2025

- **March 2025 core update** (13/3 - 27/3, 14 ngày): core update "regular".
  Volatility tương đương Dec 2024.
- **June 2025 core update** (30/6 - 17/7, 16 ngày): core update lớn hơn;
  một số site phục hồi sau helpful content và review updates.
- **August 2025 spam update** (26/8 - 22/9, 27 ngày): spam system update,
  rollout dài nhất năm.
- **December 2025 core update** (11/12 - 29/12, 18 ngày): core update
  "regular", winners/losers rải đều reference, informative, ecommerce.
- Xu hướng: Google confirm ít update hơn 2024 (4 vs 7) nhưng tự khẳng định
  vẫn có update không công bố. Season 2025 ít biến động hơn 2023-2024.

**Hàm ý cho product_os:** khi traffic/GSC sụt giảm, đầu tiên đối chiếu
Search Status Dashboard xem có core update đang rollout không - trước khi
đổ lỗi cho technical debt hay content. GSC Performance report có annotation
cho core update.

---

## 3. AI SEARCH IMPACT - SỐ LIỆU ĐÃ KIỂM CHỨNG

| Phát hiện | Nguồn | Ngữ cảnh |
|---|---|---|
| AI Overview giảm CTR top-1 khoảng 34.5% so với keyword informational không AIO | Ahrefs, 300k keywords, GSC data Mar 2024 vs Mar 2025 | https://ahrefs.com/blog/ai-overviews-reduce-clicks/ |
| Users rất hiếm khi click link nguồn trong AI summary | Pew Research, 900 US adults, 68.879 searches, Mar 2025 | https://www.pewresearch.org/short-reads/2025/07/22/ |
| Zero-click rate của keyword có AIO KHÔNG tăng theo thời gian; keyword AIO vốn là informational intent vốn đã ít click | Semrush x Datos, 200k keywords, Jan-Oct 2025 | https://www.semrush.com/blog/semrush-ai-overviews-study/ |
| AIO chỉ hiện khi hệ thống đánh giá additive cho classic Search | Google Search Central AI Features doc | https://developers.google.com/search/docs/appearance/ai-features |
| Google phủ nhận claim rằng nội dung trong AIO được click cao hơn ngoài AIO | Ahrefs (Google statement) | cùng nguồn Ahrefs |
| 99.2% keyword trigger AIO là informational intent | Ahrefs | cùng nguồn Ahrefs |

**Kết luận rút ra:**
- AIO đánh vào informational queries - đúng nhóm content blog/tin tức.
- Click loss là thật nhưng chủ yếu trên nhóm query vốn zero-click cao;
  không phải "SEO chết" mà là phân phối lại: brand/navigational/transactional
  ít bị ảnh hưởng hơn informational.
- Citation trong AIO = visibility mới, nhưng traffic trực tiếp thấp.
  Giá trị nằm ở brand authority + nguồn cho follow-up research.
- Không có "AEO trick" riêng: Google nói rõ AI features dùng cùng
  SEO fundamentals, không yêu cầu markup hay kỹ thuật bổ sung.

---

## 4. GEO/AEO RESEARCH PAPERS (2025)

| Paper | arXiv | Phát hiện chính |
|---|---|---|
| Generative Engine Optimization: How to Dominate AI Search | 2509.08919 | AI Search thiên lệch mạnh về **earned media** (third-party authoritative) so với brand-owned và social content - ngược với Google vốn cân bằng hơn. GEO cần chiến lược theo từng engine + ngôn ngữ. |
| AutoGEO - What Generative Search Engines Like | 2510.11438 (CMU) | Học preference rules của từng engine rồi rewrite content theo; framework optimize traction cho GSE, có benchmark GEO-Bench + E-commerce + Researchy-GEO. |
| Beyond Keywords: Content-Centric Agents | 2509.05607 | Benchmark CC-GSEO-Bench + multi-agent analyze-revise-evaluate; đánh giá semantic impact thay vì attribution bề mặt. |
| E-GEO: Testbed for GEO in E-Commerce | 2511.20867 | 13.746 product queries, 5 engines, 15 rewriting heuristics; GEO optimization converge về pattern chung (transferable); red-team cho thấy gain đến từ cải thiện content thật, không phải gaming. |
| Role-Augmented Intent-Driven G-SEO | 2508.11158 | Search intent là tín hiệu hiệu quả để guide content optimization cho generative retrieval; G-EVAL 2.0 rubric 6 mức. |

**Hàm ý cho product_os:**
- GEO tối ưu content thật có cấu trúc tốt - không phải schema trick.
- Earned media (review, báo chí, so sánh bên thứ ba) quan trọng hơn
  brand-owned content trong AI answers -> off-page strategy ảnh hưởng GEO.
- Intent-driven rewrite (phân tích role của query rồi viết lại) là
  hướng paper-backed, khớp với framework `seo-content-review` hiện có.

---

## 5. AI CRAWLERS & ACCESS CONTROL

### 5.1 Phân loại crawler (quan trọng cho robots.txt policy)

| User-Agent | Vai trò | Tuân thủ robots.txt |
|---|---|---|
| Googlebot | Search + AI Overviews + AI Mode (grounding) | Có |
| Bingbot | Bing search + Copilot grounding | Có |
| OAI-SearchBot | ChatGPT search indexing | Có |
| GPTBot | OpenAI training crawl | Có (khác với search) |
| ClaudeBot | Anthropic training crawl | Có |
| Claude-SearchBot / Claude-User | Anthropic search / user-initiated fetch | SearchBot có, User fetch không cần robots |
| PerplexityBot | Perplexity search indexing | Có - KHÔNG dùng cho training |
| Perplexity-User | User-initiated fetch trong Perplexity | Không (giống user bấm link) |
| Google-Extended | Control riêng cho Gemini training | Riêng, không ảnh hưởng Search |

Nguồn: Perplexity docs https://docs.perplexity.ai/docs/resources/perplexity-crawlers,
Google gen-ai-controls doc, Semrush KB.

### 5.2 Sự cố Perplexity stealth crawling (Cloudflare, 4/8/2025)

Cloudflare phát hiện Perplexity dùng **undeclared crawlers** (đổi UA, đổi
ASN) để lách robots.txt và WAF rules chặn `PerplexityBot`/`Perplexity-User`.
Cloudflare đã de-list Perplexity khỏi verified bots và thêm heuristics block.
Perplexity sau đó khẳng định tôn trọng robots.txt.

**Hàm ý:** check `robots.txt` trong scan_web.py chỉ phát hiện khai báo tường
minh. Site muốn chặn triệt để cần WAF-level rules (User-Agent + ASN/IP
published), không chỉ robots.txt.

### 5.3 Google Gen AI controls - training vs grounding

- **Training**: dạy model foundation (Gemini). Control qua Google-Extended
  robots token.
- **Grounding**: RAG lookup từ Search index khi trả lời (AI Overviews,
  AI Mode, Gemini app). Cho phép -> có thể hiện link về site.
- Page-level: `nosnippet`, `data-nosnippet`, `max-snippet` kiểm soát
  việc content làm "direct input" cho AI features.
- Google nhấn mạnh: content cho AI features không cần tối ưu riêng,
  chỉ cần thỏa technical requirements + helpful content.

---

## 6. LLMS.TXT - TRẠNG THÁI BẰNG CHỨNG

| Nguồn | Phát hiện |
|---|---|
| Web Almanac 2025 (HTTP Archive) | Adoption ~2.1% desktop/mobile sites; đa số không implement |
| SE Ranking, ~300k domains (11/2025) | Không tương quan giữa có llms.txt và AI citation frequency; XGBoost bỏ feature này còn chính xác hơn |
| Chris Green crawl Majestic Million | 0.015% valid file (2/2025); tăng 600% nhưng vẫn ~0.011% |
| Google | Không dùng llms.txt làm signal; AI features dựa trên Search systems hiện có |
| Anthropic | Có dùng cho docs subdomain - sớm nhất trong majors |

**Kết luận SSOT:** llms.txt là **low-cost experiment**, KHÔNG phải
requirement. Scan check `missing_llms_txt` nên severity thấp - không đưa
vào top-3 fixes nếu site chưa có GEO content strategy rõ ràng.
Nên revisit sau 6-12 tháng khi có data mới.

---

## 7. STRUCTURED DATA - GIỚI HẠN THỰC TẾ

- Google không guarantee rich result kể cả markup đúng - algorithm chọn
  feature phù hợp; structured data không đại diện main content hoặc gây
  hiểu nhầm có thể bị manual action (mất rich result, không mất ranking).
- Rich Results Test + URL Inspection bắt hầu hết lỗi kỹ thuật.
- Với AI features: cùng nguyên tắc - schema giúp machine readability
  nhưng không có "AI schema" riêng.
- Hàm ý cho scan: `invalid_jsonld` là check kỹ thuật đúng; nhưng KHÔNG
  suy diễn "có schema = được AI cite". Schema đúng + content thật mới là
  điều kiện cần.

---

## 8. ÁNH XẠ TỚI PRODUCT_OS IMPLEMENTATION

| Check/code trong product_os | Căn cứ SSOT |
|---|---|
| `ai_bot_blocked`, robots.txt AI crawler rules | Mục 5.1-5.2: phân biệt training vs search vs user-fetch; block training bot không ảnh hưởng Search citations nhưng ảnh hưởng Gemini training visibility |
| `missing_llms_txt` | Mục 6: severity thấp, không blocker |
| `invalid_jsonld` | Mục 7: syntax check đúng, không overclaim |
| `seo_geo_review.md` framework 7 nhánh | Mục 3-4: content/E-E-A-T/topical map khớp intent-driven GEO research |
| GSC page join trong web_review | Mục 2: GSC Performance + Search Status Dashboard là nguồn truth cho update correlation |
| CWV gates (LCP<2.5s, INP<200ms, CLS<0.1) | Khớp Search Essentials/Core Web Vitals của Google, giữ nguyên |

**Cập nhật cần làm (đề xuất):**
1. `scan_web.py` - check AI bot rules nên phân nhóm: search bots
   (Googlebot, Bingbot, OAI-SearchBot, Claude-SearchBot, PerplexityBot)
   vs training bots (GPTBot, ClaudeBot, Google-Extended) vs user-fetch.
   Block search bot = critical; block training bot = decision cần ghi log.
2. Severity map: `missing_llms_txt` -> info; `ai_bot_blocked` với search
   bot -> high.
3. `seo_geo_review.md` - bổ sung note: ưu tiên earned media/off-page cho
   GEO theo paper 2509.08919.

---

## 9. LỊCH REVIEW SSOT NÀY

- **Hàng quý:** check Search Status Dashboard 3 tháng gần nhất, cập nhật
  mục 2 timeline.
- **Hàng quý:** verify số liệu Ahrefs/Pew/Semrush có study mới hơn.
- **Khi có paper GEO mới đáng chú ý** (benchmark hoặc method mới): thêm
  vào mục 4.
- **Mỗi lần update:** tăng version + ghi ngày, giữ lịch sử thay đổi
  trong git history.

## 10. NGUỒN THỨ CẤP (dùng khi cần context, không làm căn cứ chính)

- Search Engine Roundtable - tin update chưa confirm
- Search Engine Journal - tin SEO industry
- SISTRIX blog - data-driven update analysis
- Web Almanac by HTTP Archive - crawl-scale adoption data
- Cloudflare Blog - bot/crawler infrastructure
