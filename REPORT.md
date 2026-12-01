# Báo cáo Lab Day 17 — Agent Knowledge Base

> Sao chép tệp này thành `REPORT.md` ở gốc repo. Tối đa 4 trang. Mỗi nhận định nên dẫn về một con số hoặc một câu hỏi cụ thể (`q11`, `q14`…).

**Họ tên:** Trần Quốc Tuấn Khanh · **MSSV:** 2A202603625 · **Provider / model:** `LLM_PROVIDER=anthropic`, `MODEL_STRONG=claude-sonnet-5-5`, `MODEL_FAST=claude-haiku-5-5`

## 0. Đọc repo (mục 0.1)

1. Vì sao benchmark công bằng giữa các hệ thống? Token của các thread song song được cộng vào đâu?
2. Metadata của một trang trong `data/raw/`; `prev/next`, `links`, `symbols` dùng ở phần nào?
3. Các loại câu hỏi trong `questions.json`; loại nào bạn đoán flat RAG sẽ thua (ghi lại để đối chiếu ở mục 7)?

## 1. Khám phá corpus

| Section | Số trang | Số từ TB |
|---|---:|---:|
| timeline-js | 24 | 640 |
| timeline-react | 21 | 626 |
| examples | 13 | 97 |
| features | 12 | 890 |
| installing | 10 | 593 |
| basics | 8 | 1022 |
| best-practices | 7 | 609 |
| integrations | 6 | 500 |
| about | 5 | 424 |
| graph-nexus | 3 | 1443 |
| site | 1 | 633 |
| **Tổng** | **110** | TB 626, trung vị 446 |

**Trang dài nhất / ngắn nhất:** dài nhất `graph-nexus-timeline-js-api` (6357 từ, 41 246 ký tự), tiếp theo `graph-nexus-timeline-react-api` (5315 từ); ngắn nhất `examples-teammessages` (19 từ, 105 ký tự), các trang `examples-*` khác cũng chỉ 20–30 từ.

**Số cặp gần trùng** (Jaccard trên shingle 5 từ, so mọi cặp trong 110 trang): 16 cặp ≥ 0.5, 7 cặp ≥ 0.7, 2 cặp ≥ 0.9. 15/16 cặp là `timeline-js-*` ↔ `timeline-react-*` cùng đuôi slug (cao nhất `handling-time` 0.979, `time-zones` 0.924); cặp còn lại cùng section: `installing-using-graph-nexus-with-react` ↔ `…-with-vue` (0.555). Ghép theo đuôi slug: 19 cặp js/react, 15/19 có độ giống `difflib` ≥ 0.8.

**Top symbol** (số trang chứa): `Chart.load` 12, `Chart.layout` 10, `Chart.foreground` 8, `Chart.merge` / `Chart.options` / `Chart.setProperties` / `Chart.expand` / `Graph.neighbours` 6. Có 266 symbol khác nhau, 185 symbol chỉ xuất hiện ở 1 trang, 76 trang không có symbol nào; `graph-nexus-api-signatures` chứa nhiều nhất (110).

**Liên kết:** trung bình 3.2 link ra mỗi trang; trang được link tới nhiều nhất là `graph-nexus-api` (37), tiếp theo `timeline-react-api` (11), `basics-map-mode` (8).

**Mâu thuẫn PDF:** `about-security`, `installing-upgrading`, `integrations-third-party-libraries` đều nói PDF export cần PDFKit (tuỳ chọn thêm SVG-to-PDFKit).

Nhận xét (2–4 câu): đặc điểm nào làm chunk-level retrieval khó?

## 2. Chunking, BM25, flat RAG

Chỉ đo retrieval (BM25, không embedding), top-6 chunk như `flat_rag.answer`. Ô = recall@6 (hạng của chunk gold đầu tiên). Gold page bỏ tiền tố `graph-nexus-`.

| Câu hỏi          | Loại           | Gold page                                                               | `fixed` top-6 có gold? | `heading` top-6 có gold? |
| ------------------ | --------------- | ----------------------------------------------------------------------- | ------------------------- | --------------------------- |
| q01 (đối chứng) | single_hop      | integrations-webgl                                                      | 1.00 (#1)                 | 1.00 (#1)                   |
| q06                | multi_hop       | features-self-links, features-graph-centrality                          | 1.00 (#2)                 | 1.00 (#1)                   |
| q07                | aggregation     | features-graph-centrality                                               | 1.00 (#1)                 | 1.00 (#2)                   |
| q09                | cross_component | basics-map-mode, basics-combos                                          | 0.50 (#2)                 | 0.50 (#1)                   |
| q10                | cross_component | features-3d-view, basics-map-mode                                       | 0.50 (#3)                 | 0.50 (#1)                   |
| q11                | conflict        | features-pdf-export, about-security, integrations-third-party-libraries | 0.67 (#2)                 | 1.00 (#1)                   |
| q13                | single_hop      | timeline-js-migration                                                   | 1.00 (#2)                 | 1.00 (#1)                   |
| q18                | multi_hop       | about-deprecation-process, installing-upgrading                         | 0.50 (#2)                 | 0.50 (#4)                   |

Tổng trên 23 câu có gold (q24, q25 unanswerable bị loại); 16 câu còn lại cho kết quả giống hệt nhau ở cả hai chiến lược:

| Chiến lược                 | Số chunk | Trung vị (ký tự) | hit@6 | recall@6 |  MRR | Số trang khác nhau trong top-6 |
| ----------------------------- | --------: | ------------------: | ----: | -------: | ---: | -------------------------------: |
| `fixed` (1200, overlap 200) |       499 |                1200 |  1.00 |     0.92 | 0.86 |                              3.7 |
| `heading` (max 2000)        |       811 |                 388 |  1.00 |     0.93 | 0.95 |                              3.4 |

Vì sao breadcrumb và tokenizer tách `camelCase` giúp BM25?

Dù hit@6 bằng nhau và recall gần tương đương, heading nâng MRR từ 0.86 lên 0.95. Khi generator nhận cả 6 chunk, thứ hạng cao vẫn quan trọng vì giúp bằng chứng cốt lõi xuất hiện sớm—đây là giả thuyết, sẽ kiểm chứng ở Part 7—và như ở q11, một bậc thứ hạng đã đủ đổi kết quả. Ở q11 (conflict), features-pdf-export đứng ở hạng 6 với heading nhưng rơi xuống hạng 7 (ngoài top-6) với fixed, trong khi hai trang fixed lấy được đều nói PDF export cần PDFKit, nên dễ chỉ trả lời theo phía phụ thuộc PDFKit; còn heading lấy đủ 3 trang gold.

Breadcrumb và tokenizer giải quyết các tình huống khác nhau cho BM25. Ở q10, breadcrumb giúp đẩy trang gold từ hạng 3 lên hạng 1, nhưng sang q18 thì heading tụt xuống hạng 4 (so với hạng 2 của fixed) vì từ deprecated có trong query và lặp lại hai lần trong breadcrumb của timeline-js-alpha-beta, kéo các section "Deprecated features" lên cao. Về tokenizer, tài liệu thường viết tên symbol (như setMapMode) còn người hỏi diễn đạt bằng lời thường (như "map mode"); nếu chỉ giữ token liền setmapmode, BM25 sẽ không khớp được, nhưng việc tách camelCase thành set, map, mode mới chỉ là cơ chế hỗ trợ và chưa đo được tác động trên bộ câu hỏi này.

Các câu cross_component dừng ở recall 0.50 trên cả hai chiến lược vì q09 thiếu basics-combos và q10 thiếu basics-map-mode trong top-6, cho thấy giới hạn chung của flat retrieval dẫn tới agentic/graph ở các phần sau. Ở q13, các chunk của timeline-react-migration chen vào top-6 ở cả hai chiến lược (2 chunk với fixed, 3 chunk với heading), phản ánh vấn đề trùng lặp js/react của corpus chứ không riêng một chiến lược nào; đồng thời heading có ít trang khác nhau hơn trong top-6 (3.4 so với 3.7 của fixed), tức kém đa dạng trang hơn do chunk ngắn hơn khiến nhiều chunk cùng một trang lọt vào top-6.

Đánh giá này còn giới hạn vì chỉ có 23 câu, chỉ đo retrieval chứ chưa đo accuracy, chỉ dùng BM25 không dùng embedding, và q11 nằm sát ngưỡng top-6.

## 3. Agentic loop

`max_steps=4`, judge trên `MODEL_FAST`, search ban đầu `k=4` chunk (flat dùng `k=6`). Số bước = số lần gọi judge.

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| q01 (dừng ngay bước 1) | 1 | `answer` (`sufficient=True`) | Đủ: judge chọn `answer` |
| q25 (phải `follow_links`) | 4 | `search(Svelte install graph-nexus)` → `search(Svelte integration graph-nexus)` → `follow_links(graph-nexus)` → `open_page(graph-nexus-installing-installing-graph-nexus)` | Hết bước, `sufficient=False`; trả lời "The documentation does not cover this." |
| q24 | 4 | `search(commercial license price per developer seat)` → `search(Nexus license pricing seat)` → `search(Nexus commercial licence pricing plans)` → `search(Graph Nexus SDK pricing commercial license fee)` | Hết bước, `sufficient=False`; trả lời "The documentation does not cover this." |

Chạy trên 8 câu (q01, q06, q09, q10, q11, q18, q24, q25): 6/8 dừng ngay bước 1; hành động được dùng: `search` 6, `open_page` 1, `follow_links` 1 (chỉ ở q25), `answer` 6.

Agentic tốn thêm bao nhiêu lời gọi LLM / token so với flat?

| Câu | Lời gọi flat → agentic | Token vào flat → agentic (strong + fast) | Context tokens flat → agentic | Trang gold flat → agentic | USD flat → agentic |
|---|---|---|---|---|---|
| q01 | 1 → 2 | 915 → 636 + 819 | 451 → 266 | 1/1 → 1/1 | 0.0041 → 0.0044 |
| q06 | 1 → 2 | 1623 → 1267 + 1450 | 1042 → 820 | 2/2 → 2/2 | 0.0049 → 0.0043 |
| q09 | 1 → 2 | 2999 → 1544 + 1727 | 1779 → 894 | 1/2 → 1/2 | 0.0082 → 0.0049 |
| q10 | 1 → 2 | 1742 → 1023 + 1206 | 952 → 523 | 1/2 → 1/2 | 0.0043 → 0.0032 |
| q11 | 1 → 2 | 1397 → 1020 + 1203 | 875 → 594 | 3/3 → 2/3 | 0.0052 → 0.0040 |
| q18 | 1 → 2 | 1254 → 962 + 1145 | 809 → 585 | 1/2 → 1/2 | 0.0070 → 0.0059 |
| q24 | 1 → 5 | 1444 → 2394 + 7432 | 816 → 1423 | – | 0.0030 → 0.0059 |
| q25 | 1 → 5 | 1204 → 4114 + 6728 | 670 → 2314 | – | 0.0035 → 0.0108 |
| **TB** | **1.0 → 2.8** | **1572 → 1620 + 2714** | **924 → 927** | | **0.0050 → 0.0054** |

Độ trễ LLM trung bình: flat 2.0 s, agentic 4.6 s. USD tính theo giá placeholder trong `.env.example` (strong 2/10, fast 0.10/0.50 USD mỗi 1M token vào/ra), chưa phải giá thật của model.

Trên mẫu 8 câu, 1.8 lời gọi thêm trung bình và độ trễ 4.6s (so với 2.0s của flat) không đổi lại thêm trang gold nào: agentic chưa lần nào vượt flat về số trang gold, ở q11 còn giảm từ 3/3 xuống 2/3 do k=4 ban đầu bỏ lỡ features-pdf-export, còn ở hai câu unanswerable (q24, q25) câu trả lời vẫn giống hệt flat dù tốn thêm chi phí và ngữ cảnh. Tuy vậy, việc judge gán sufficient=False ở q24 và q25 khớp đúng với câu hỏi không có đáp án—tín hiệu cho selective generation—dù mới dựa trên 2 câu và ở cả hai flat cũng đã tự từ chối đúng nên chưa tạo khác biệt thực tế trên mẫu này.

Ở q09 và q10, judge đánh giá đủ ngữ cảnh dù mới có 1/2 trang gold; kiểm tra expected cho thấy cả hai yêu cầu (q09: đóng combo, mở lại, không mở được trong map mode; q10: map luôn 2D, view3d bị bỏ qua) đều nằm gọn trên một trang gold và đã được câu trả lời bao phủ hết, nên kết luận sufficient=True của judge là hợp lý. Riêng q25 là trường hợp duy nhất gọi follow_links(graph-nexus), cho thấy judge chỉ tìm đến follow_links khi các lượt search trước đó chưa giải quyết được câu hỏi.

Ở q11, dù flat đạt recall 3/3 theo trang nhưng câu trả lời vẫn không chỉ ra mâu thuẫn như yêu cầu của expected—mà còn khẳng định "This does not conflict"—vì chỉ lấy được chunk pdf-export#0 (Introduction) mà thiếu section chứa ý không cần phụ thuộc/writer tích hợp sẵn; phía agentic cũng trượt q11 vì không lấy được trang pdf-export, nên cả hai hệ đều không đạt câu trả lời mong đợi vì hai nguyên nhân khác nhau. Đây là ví dụ rõ cho "recall cao mà vẫn sai" và giới hạn của việc đo recall theo trang thay vì cấp chunk ở mục 7.

Đánh giá chỉ dựa trên mẫu 8 câu (mỗi câu chạy một lần), dùng chi phí USD theo giá placeholder, câu trả lời mới được kiểm tra bằng tay trên vài câu và chưa chấm accuracy bằng judge (Part 7).

## 4. Compiled wiki

- Dòng `CONFLICT:` tìm được (trích nguyên văn) và kết quả kiểm tra trên trang gốc: …
- Chi phí index wiki (`out/index_costs.json`): … lời gọi, … token vào / … token ra.

## 5. Knowledge graph

| Loại node / quan hệ | Số lượng | Lớp |
| --------------------- | ----------- | ---- |
| …                    | …          | …   |

- Tỉ lệ triple bị loại: sai ontology …%, sai evidence …%.
- 3 triple hữu ích nhất: …
- 1 triple sai lọt qua bộ lọc, và vì sao lọt: …

## 6. GraphRAG

- q11: trang nào lọt vào subgraph? So với top-6 của flat: …
- Bỏ hub cut-off thì sao (số node, chất lượng câu trả lời): …

## 7. Benchmark

Dán bảng chính từ `out/benchmark.md`:

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
| ------ | -------- | ---------------- | ----------- | --------- | --------------- | -------------- | ------ |

1. Hệ thống thắng ở từng loại câu, và vì sao (1–2 câu cụ thể làm dẫn chứng): …
2. Recall có giải thích được accuracy không? Trường hợp recall cao mà vẫn sai: …
3. Điểm hoà vốn của wiki / graph (cách tính và kết quả): …
4. Kiểm tra tay 5 câu: đồng ý với judge …/5. Thiên lệch có thể có khi judge cùng model với generator: …

Giới hạn của kết quả (cỡ mẫu, số lần chạy, giá token có thật hay placeholder): …

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn … vì …"*

(3–5 câu, dựa trên số liệu ở mục 7.)
