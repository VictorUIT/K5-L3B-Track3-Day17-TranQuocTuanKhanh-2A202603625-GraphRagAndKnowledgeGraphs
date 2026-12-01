# Báo cáo Lab Day 17 — Agent Knowledge Base

> Sao chép tệp này thành `REPORT.md` ở gốc repo. Tối đa 4 trang. Mỗi nhận định nên dẫn về một con số hoặc một câu hỏi cụ thể (`q11`, `q14`…).

**Họ tên:** … · **MSSV:** 2A202603625 · **Provider / model:** `LLM_PROVIDER=anthropic`, `MODEL_STRONG=claude-sonnet-5-5`, `MODEL_FAST=claude-haiku-5-5`

## 0. Đọc repo (mục 0.1)

1. Vì sao benchmark công bằng giữa các hệ thống? Token của các thread song song được cộng vào đâu?
2. Metadata của một trang trong `data/raw/`; `prev/next`, `links`, `symbols` dùng ở phần nào?
3. Các loại câu hỏi trong `questions.json`; loại nào bạn đoán flat RAG sẽ thua (ghi lại để đối chiếu ở mục 7)?

## 1. Khám phá corpus

| Section | Số trang |
|---|---|
| … | … |

Trang dài nhất / ngắn nhất: … · Số cặp gần trùng: … · Top symbol: …

Nhận xét (2–4 câu): đặc điểm nào làm chunk-level retrieval khó?

## 2. Chunking, BM25, flat RAG

Chỉ đo retrieval (BM25, không embedding), top-6 chunk như `flat_rag.answer`. Ô = recall@6 (hạng của chunk gold đầu tiên). Gold page bỏ tiền tố `graph-nexus-`.

| Câu hỏi | Loại | Gold page | `fixed` top-6 có gold? | `heading` top-6 có gold? |
|---|---|---|---|---|
| q01 (đối chứng) | single_hop | integrations-webgl | 1.00 (#1) | 1.00 (#1) |
| q06 | multi_hop | features-self-links, features-graph-centrality | 1.00 (#2) | 1.00 (#1) |
| q07 | aggregation | features-graph-centrality | 1.00 (#1) | 1.00 (#2) |
| q09 | cross_component | basics-map-mode, basics-combos | 0.50 (#2) | 0.50 (#1) |
| q10 | cross_component | features-3d-view, basics-map-mode | 0.50 (#3) | 0.50 (#1) |
| q11 | conflict | features-pdf-export, about-security, integrations-third-party-libraries | 0.67 (#2) | 1.00 (#1) |
| q13 | single_hop | timeline-js-migration | 1.00 (#2) | 1.00 (#1) |
| q18 | multi_hop | about-deprecation-process, installing-upgrading | 0.50 (#2) | 0.50 (#4) |

Tổng trên 23 câu có gold (q24, q25 unanswerable bị loại); 16 câu còn lại cho kết quả giống hệt nhau ở cả hai chiến lược:

| Chiến lược | Số chunk | Trung vị (ký tự) | hit@6 | recall@6 | MRR | Số trang khác nhau trong top-6 |
|---|---:|---:|---:|---:|---:|---:|
| `fixed` (1200, overlap 200) | 499 | 1200 | 1.00 | 0.92 | 0.86 | 3.7 |
| `heading` (max 2000) | 811 | 388 | 1.00 | 0.93 | 0.95 | 3.4 |

Vì sao breadcrumb và tokenizer tách `camelCase` giúp BM25?

Dù hit@6 bằng nhau và recall gần tương đương, heading nâng MRR từ 0.86 lên 0.95. Khi generator nhận cả 6 chunk, thứ hạng cao vẫn quan trọng vì giúp bằng chứng cốt lõi xuất hiện sớm—đây là giả thuyết, sẽ kiểm chứng ở Part 7—và như ở q11, một bậc thứ hạng đã đủ đổi kết quả. Ở q11 (conflict), features-pdf-export đứng ở hạng 6 với heading nhưng rơi xuống hạng 7 (ngoài top-6) với fixed, trong khi hai trang fixed lấy được đều nói PDF export cần PDFKit, nên dễ chỉ trả lời theo phía phụ thuộc PDFKit; còn heading lấy đủ 3 trang gold.

Breadcrumb và tokenizer giải quyết các tình huống khác nhau cho BM25. Ở q10, breadcrumb giúp đẩy trang gold từ hạng 3 lên hạng 1, nhưng sang q18 thì heading tụt xuống hạng 4 (so với hạng 2 của fixed) vì từ deprecated có trong query và lặp lại hai lần trong breadcrumb của timeline-js-alpha-beta, kéo các section "Deprecated features" lên cao. Về tokenizer, tài liệu thường viết tên symbol (như setMapMode) còn người hỏi diễn đạt bằng lời thường (như "map mode"); nếu chỉ giữ token liền setmapmode, BM25 sẽ không khớp được, nhưng việc tách camelCase thành set, map, mode mới chỉ là cơ chế hỗ trợ và chưa đo được tác động trên bộ câu hỏi này.

Các câu cross_component dừng ở recall 0.50 trên cả hai chiến lược vì q09 thiếu basics-combos và q10 thiếu basics-map-mode trong top-6, cho thấy giới hạn chung của flat retrieval dẫn tới agentic/graph ở các phần sau. Ở q13, các chunk của timeline-react-migration chen vào top-6 ở cả hai chiến lược (2 chunk với fixed, 3 chunk với heading), phản ánh vấn đề trùng lặp js/react của corpus chứ không riêng một chiến lược nào; đồng thời heading có ít trang khác nhau hơn trong top-6 (3.4 so với 3.7 của fixed), tức kém đa dạng trang hơn do chunk ngắn hơn khiến nhiều chunk cùng một trang lọt vào top-6.

Đánh giá này còn giới hạn vì chỉ có 23 câu, chỉ đo retrieval chứ chưa đo accuracy, chỉ dùng BM25 không dùng embedding, và q11 nằm sát ngưỡng top-6.

## 3. Agentic loop

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| (dừng ngay bước 1) | | | |
| (phải `follow_links`) | | | |
| q24 hoặc q25 | | | |

Agentic tốn thêm bao nhiêu lời gọi LLM / token so với flat?

## 4. Compiled wiki

- Dòng `CONFLICT:` tìm được (trích nguyên văn) và kết quả kiểm tra trên trang gốc: …
- Chi phí index wiki (`out/index_costs.json`): … lời gọi, … token vào / … token ra.

## 5. Knowledge graph

| Loại node / quan hệ | Số lượng | Lớp |
|---|---|---|
| … | … | … |

- Tỉ lệ triple bị loại: sai ontology …%, sai evidence …%.
- 3 triple hữu ích nhất: …
- 1 triple sai lọt qua bộ lọc, và vì sao lọt: …

## 6. GraphRAG

- q11: trang nào lọt vào subgraph? So với top-6 của flat: …
- Bỏ hub cut-off thì sao (số node, chất lượng câu trả lời): …

## 7. Benchmark

Dán bảng chính từ `out/benchmark.md`:

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|

1. Hệ thống thắng ở từng loại câu, và vì sao (1–2 câu cụ thể làm dẫn chứng): …
2. Recall có giải thích được accuracy không? Trường hợp recall cao mà vẫn sai: …
3. Điểm hoà vốn của wiki / graph (cách tính và kết quả): …
4. Kiểm tra tay 5 câu: đồng ý với judge …/5. Thiên lệch có thể có khi judge cùng model với generator: …

Giới hạn của kết quả (cỡ mẫu, số lần chạy, giá token có thật hay placeholder): …

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn … vì …"*

(3–5 câu, dựa trên số liệu ở mục 7.)
