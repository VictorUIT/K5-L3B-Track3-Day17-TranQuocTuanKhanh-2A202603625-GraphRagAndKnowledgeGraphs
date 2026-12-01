# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Trần Quốc Tuấn Khanh · **MSSV:** 2A202603625 · **Provider / model:** hai provider theo từng phần —
- `LLM_PROVIDER=anthropic`, `MODEL_STRONG=claude-sonnet-5-5`, `MODEL_FAST=claude-haiku-5-5`: mục 3 (agentic trace) và mục 4 (build wiki);
- `LLM_PROVIDER=openai` qua endpoint tương thích OpenAI của Gemini, `MODEL_STRONG=MODEL_FAST=gemini-3.1-flash-lite`: mục 5 (trích triple), mục 6 và benchmark mục 7 (generator + judge).

## 0. Đọc repo (mục 0.1)

1. Vì sao benchmark công bằng giữa các hệ thống? Token của các thread song song được cộng vào đâu?

   **Tính công bằng:** Mọi hệ thống (closed_book, flat, agentic, wiki, graph, hybrid) đều gọi LLM qua cùng một hàm `llm.chat()` — docstring của `kb/llm.py` nêu: "same client, same model, same max_tokens. Only the *context* changes" — và đều sinh câu trả lời bằng cùng `generate()` (cùng `ANSWER_SYSTEM`, cùng `MODEL_STRONG`), trên cùng tập câu hỏi (`questions.json`), chấm bằng cùng judge (token/chi phí của judge bị loại khỏi số liệu của hệ thống trong `run_one`). Cache trả lại cả độ trễ gốc khi trúng cache, nên chạy lại vẫn so sánh được latency. Chi phí xây index được ghi riêng (`out/index_costs.json`) thay vì trộn vào chi phí từng câu.

   **Token của các thread song song:** bộ đếm `llm.usage()` là riêng cho từng thread (`threading.local`). Trong `llm.imap` / `llm.pmap`, mỗi worker `reset_usage()` khi bắt đầu, rồi khi xong cộng bộ đếm của mình vào bộ đếm của thread cha bằng `_merge(parent, child)` dưới khoá `_lock` ("Token usage of the workers is added to the caller's counter"). Song song xuất hiện khi build wiki/graph (`pmap`, `imap`) và khi benchmark chạy mỗi câu trên một thread; nhờ bộ đếm riêng theo thread, `run_one` chỉ thu token của đúng (system, câu hỏi) đó (`reset_usage()` trước và sau khi chạy hệ thống) rồi ghi vào `out/bench_results.jsonl`.

2. Metadata của một trang trong `data/raw/`; `prev/next`, `links`, `symbols` dùng ở phần nào?

   Mỗi file trong `data/raw/` có phần front-matter `url, title, section, prev, next, links, symbols`, sau đó là markdown; `slug` lấy từ tên file. Ví dụ `graph-nexus-features-pdf-export.md`: `section: features`, `prev: graph-nexus-features-node-and-combo-styling`, `next: graph-nexus-features-right-to-left-text`, `links: graph-nexus-api, graph-nexus-best-practices-cross-origin-images-cors, graph-nexus-features-chart-export`, `symbols: Chart.export`. `symbols` được lấy từ các anchor link tới trang API (`api.html#Chart_expand` → `Chart.expand`).

   - `prev / next`: biểu diễn thứ tự tuyến tính giữa các trang. `next` thành cạnh `NEXT` trong lớp deterministic (Part 5) và được tool `follow_links` của agentic (Part 3) đưa thêm trang kế tiếp; `prev` không tạo cạnh. `NEXT` nằm trong `SKIP_RELATIONS` nên GraphRAG (Part 6) không đi theo nó.
   - `links`: liên kết tham chiếu chéo sang trang khác, thành cạnh `LINKS_TO` (Part 5) và là danh sách mà tool `follow_links` (Part 3) trả về.
   - `symbols`: các API (class/method) mà trang nhắc tới, thành node `Symbol` cùng cạnh `MENTIONS` và `MEMBER_OF` trong lớp deterministic (Part 5), làm điểm neo để khớp seed trong câu hỏi (Part 6), và dùng để thống kê symbol phổ biến (Part 1).

3. Các loại câu hỏi trong `questions.json`; loại nào bạn đoán flat RAG sẽ thua (ghi lại để đối chiếu ở mục 7)?

   `questions.json` có 25 câu thuộc 6 loại: single_hop 13 (tra cứu trực tiếp một trang), multi_hop 4 và cross_component 3 (nối nhiều trang/thành phần), aggregation 2 (tổng hợp nhiều mục), unanswerable 2 (nằm ngoài tài liệu), conflict 1 (các trang mâu thuẫn nhau).

   Dự đoán trước khi đối chiếu mục 7: loại câu khiến flat RAG dễ hụt hơn các hệ có cấu trúc hoặc suy luận nhiều bước là multi_hop / cross_component (khi cần nối nhiều mảnh thông tin rải rác ở nhiều trang mà top-k chunk đơn lẻ không gom đủ) hoặc conflict (khi các đoạn đối lập nằm ở các trang khác nhau và top-k chỉ kéo về một phía). Kết quả thực tế ở mục 7: flat đạt 100% ở multi_hop và cross_component, và chỉ thua wiki ở conflict (q11) và aggregation (q07).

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

Corpus trùng lặp mạnh: 16 cặp trang gần trùng (Jaccard ≥ 0.5), 15 cặp là `timeline-js-*` ↔ `timeline-react-*`, và hai section này chiếm 45/110 trang, nên các chunk gần giống nhau dễ chiếm chỗ trong top-k (q13 ở mục 2: chunk của `timeline-react-migration` chen vào top-6). Chunk-level retrieval cũng dễ gặp khó khi thông tin cần thiết bị cắt nhỏ rải rác qua nhiều chunk hoặc nhiều trang khác nhau (như câu hỏi multi_hop / cross_component), khiến top-k đoạn rời rạc không gom đủ bức tranh toàn cảnh — ở mục 2, q09 và q10 chỉ đạt recall@6 0.50 vì trang gold thứ hai không vào top-6, dù khó khăn ở mức retrieval này không nhất thiết làm sai câu trả lời (flat vẫn đạt 100% ở hai loại câu này ở mục 7). Ngoài ra, sự lệch từ vựng giữa câu hỏi và nguyên văn tài liệu (như ở q11 khi câu hỏi dùng từ "require / third-party / library" còn tài liệu viết "None… built into Nexus…") dễ làm điểm khớp từ khóa/BM25 sát nút và đẩy nhầm đoạn ít liên quan lên trên. Khi tài liệu có mâu thuẫn giữa các trang hoặc phần nội dung, việc xếp hạng chunk theo độ tương đồng cục bộ cũng dễ kéo về một phía thay vì làm nổi bật sự đối lập hoặc cấu trúc quan hệ liên kết giữa các thực thể.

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

Độ trễ LLM trung bình: flat 2.0 s, agentic 4.6 s. USD tính theo giá niêm yết Anthropic ghi trong `.env.example` (Sonnet 5.5 strong 2/10, Haiku 5.5 fast 0.10/0.50 USD mỗi 1M token vào/ra), đúng với model Claude dùng ở lượt chạy này.

Trên mẫu 8 câu, 1.8 lời gọi thêm trung bình và độ trễ 4.6s (so với 2.0s của flat) không đổi lại thêm trang gold nào: agentic chưa lần nào vượt flat về số trang gold, ở q11 còn giảm từ 3/3 xuống 2/3 do k=4 ban đầu bỏ lỡ features-pdf-export, còn ở hai câu unanswerable (q24, q25) câu trả lời vẫn giống hệt flat dù tốn thêm chi phí và ngữ cảnh. Tuy vậy, việc judge gán sufficient=False ở q24 và q25 khớp đúng với câu hỏi không có đáp án—tín hiệu cho selective generation—dù mới dựa trên 2 câu và ở cả hai flat cũng đã tự từ chối đúng nên chưa tạo khác biệt thực tế trên mẫu này.

Ở q09 và q10, judge đánh giá đủ ngữ cảnh dù mới có 1/2 trang gold; kiểm tra expected cho thấy cả hai yêu cầu (q09: đóng combo, mở lại, không mở được trong map mode; q10: map luôn 2D, view3d bị bỏ qua) đều nằm gọn trên một trang gold và đã được câu trả lời bao phủ hết, nên kết luận sufficient=True của judge là hợp lý. Riêng q25 là trường hợp duy nhất gọi follow_links(graph-nexus), cho thấy judge chỉ tìm đến follow_links khi các lượt search trước đó chưa giải quyết được câu hỏi.

Ở q11, dù flat đạt recall 3/3 theo trang nhưng câu trả lời vẫn không chỉ ra mâu thuẫn như yêu cầu của expected—mà còn khẳng định "This does not conflict"—vì chỉ lấy được chunk pdf-export#0 (Introduction) mà thiếu section chứa ý không cần phụ thuộc/writer tích hợp sẵn; phía agentic cũng trượt q11 vì không lấy được trang pdf-export, nên cả hai hệ đều không đạt câu trả lời mong đợi vì hai nguyên nhân khác nhau. Đây là ví dụ rõ cho "recall cao mà vẫn sai" và giới hạn của việc đo recall theo trang thay vì cấp chunk ở mục 7.

Đánh giá chỉ dựa trên mẫu 8 câu (mỗi câu chạy một lần), chạy bằng Claude trong khi benchmark ở mục 7 dùng Gemini, câu trả lời mới được kiểm tra bằng tay trên vài câu và chưa chấm accuracy bằng judge (Part 7).

## 4. Compiled wiki

- Dòng `CONFLICT:` tìm được (trích nguyên văn, topic `export` trong `data/wiki/_lint.md`):
  > CONFLICT: PDF export "needs no dependency because the PDF writer is built into Nexus" [graph-nexus-features-pdf-export] vs "Map mode and PDF export need extra dependencies that Nexus does not bundle" [graph-nexus-installing-using-graph-nexus-with-rollup]

  Kết quả kiểm tra trên trang gốc (`data/raw/`):

  | Vế | Trang | Câu gốc |
  |---|---|---|
  | Không cần thư viện | `features-pdf-export` | "None. The PDF writer is built into Nexus, so there is nothing extra to install, import or load with a script tag." |
  | Cần PDFKit | `about-security` | "Using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins." |
  | Cần PDFKit | `installing-upgrading` | Bảng tệp: `pdfkit.standalone.cjs` … "Required for PDF export" |
  | Cần PDFKit | `integrations-third-party-libraries` | "PDF export uses PDFKit and can also use SVG-to-PDFKit." |
  | Cần thêm dependency (không nêu tên) | `installing-using-graph-nexus-with-rollup` (cùng câu ở `…-webpack`, `…-plain-javascript`) | "Nexus also includes extra dependencies for map mode and PDF export. See their respective documentation for more information on how to use them." |

  Các fact PDF đến được lời gọi compile của topic `export`: trong 15 related fact (BM25 top-15 từ trang ngoài topic) chỉ có 1 fact về PDF, của trang rollup; fact của `about-security` và `integrations-third-party-libraries` có trong `page_notes.json` nhưng không lọt top-15.

- Số liệu khác của wiki (`scratch_part4.py`, không gọi API):

  | Hạng mục | Kết quả |
  |---|---|
  | Lọc topic | 185 nhãn model đề xuất, 0 nhãn ngoài `TOPICS` bị loại, 0 trang phải dùng topic mặc định; 22/22 topic được dùng (`timeline-component` 41 trang … `map-mode` 1 trang) |
  | Facts | TB 8.8 fact/trang, không trang nào 0 fact |
  | Near-duplicate | 16 trang `timeline-react-*` → `timeline-js-*` (Jaccard 0.523–0.978); 5 trang react không bị đánh dấu (export, getting-started, instance-methods, migration, state-management); 153 fact của trang trùng bị loại khỏi wiki |
  | Trích nguồn | 994/1014 bullet (98.0%) ngoài phần "Related topics" trích một slug có thật; bullet không trích chủ yếu là "None found." hoặc dòng tiêu đề nhóm |
  | Bài bị cắt | 1/22: `timeline-component` chạm `max_tokens=8000` (tính cả token suy nghĩ) |
  | Dòng `CONFLICT` | 30 dòng trong `_lint.md` |

- Chi phí index wiki (`out/index_costs.json`): 132 lời gọi (110 fast ghi chú trang + 22 strong biên dịch topic), 306 321 token vào / 134 192 token ra (fast 207 960 / 53 404, strong 98 361 / 80 788), 1 051.9 s LLM, 1.0521 USD theo giá niêm yết Anthropic (Sonnet 5.5 2/10, Haiku 5.5 0.10/0.50 USD mỗi 1M token). Không tính lần thử `--limit 10` và các lần build lỗi/thử lại (trước khi `kb/llm.py` chuyển sang streaming).

**Phân loại 30 dòng CONFLICT:** Gán nhãn trực tiếp 30 dòng ở phần 5 của output cho thấy 11/30 (36.7%) là mâu thuẫn thật (2, 3, 4, 9, 10, 11, 13, 15, 16, 17, 23), 10/30 (33.3%) là nhầm phạm vi (1, 5, 6, 7, 12, 14, 18, 19, 29, 30), và 9/30 (30.0%) là suy diễn quá mức (8, 20, 21, 22, 24, 25, 26, 27, 28). Nếu gộp các dòng lặp cùng một mâu thuẫn (2 & 15 về dependency/extra deps; 3, 4, 16, 23 về Leaflet; 11 & 17 về nexusgraph vs graph-nexus), 11 dòng thật tương ứng với 6 mâu thuẫn riêng biệt (dòng 9 và 10 thuộc export, 13 thuộc frameworks), cho thấy nhiều dòng trong _lint.md thực chất phản ánh lặp lại cùng một xung đột qua nhiều topic thay vì thêm mâu thuẫn mới.

**Nhận xét:** Wiki phát hiện mâu thuẫn PDF ở bước index, còn việc trả lời q11 để dành cho Part 7. Đáng chú ý, mâu thuẫn về dependency lặp lại ở nhiều topic—như dòng 2 (build-typescript), 4 (dependencies-security) và 15 (getting-started)—cùng phản ánh xung đột giữa "no runtime dependencies" và "extra dependencies" từ nhiều góc nhìn khác nhau.

Tuy nhiên, ở dòng CONFLICT PDF (dòng 9), việc trích dẫn phụ thuộc mạnh vào danh sách related_facts (top-15 BM25): do các fact nêu rõ PDFKit ở about-security và integrations-third-party-libraries bị các fact về WebGL, CORS và web server lấn khỏi top-15, bài export chỉ nhận được fact PDF từ rollup. Điều này cho thấy bước biên dịch có thể bắt được tín hiệu mâu thuẫn nhưng dễ chọn nguồn trích dẫn yếu khi ngữ cảnh liên quan bị giới hạn ở top-15.

Về lọc topic, model tạo 185 nhãn hợp lệ, không nhãn nào bị loại và không trang nào rơi về topic mặc định, dù phân bố lệch mạnh (timeline-component có 41 trang, map-mode chỉ có 1 trang). Kết quả này cho thấy model bám danh sách TOPICS khá tốt trên tập hiện tại, nhưng việc bộ lọc không kích hoạt nhiều hơn có thể do chưa gặp trường hợp nhiễu/ngoại lệ mạnh hơn là do đã được thử thách đầy đủ.

Về khử trùng lặp (dedup), việc loại 153 fact từ 16 trang react → js (Jaccard 0.523–0.978) giúp giảm trùng lặp khi biên dịch, nhưng cũng tạo rủi ro mất chi tiết riêng của bản React—đặc biệt ở các cặp có độ tương đồng thấp như handling-events (0.523), markers (0.597) và integration (0.607) nếu trang React có cú pháp component hoặc lưu ý không có ở bản JS (ngược lại 5 trang React không bị gộp vẫn giữ nguyên fact trong wiki).

**Giới hạn:** Đánh giá còn các giới hạn sau: chưa chạy được --ask cho q11 do tài khoản hết credit; chi phí USD tính theo giá niêm yết Claude (không cùng bảng giá với graph và benchmark dùng Gemini) và chưa cộng các lần build lỗi; bài timeline-component bị cắt; việc phân loại 30 dòng CONFLICT do một người tự gán nhãn; và rủi ro mất thông tin riêng của bản React ở các cặp dedup có Jaccard thấp chưa được đối chiếu trực tiếp từ page_notes.json hay trang gốc.

## 5. Knowledge graph

Graph đầy đủ (`python -m kb.graph_build`, 110 trang): **806 node / 3287 cạnh**. Lớp LLM trích bằng `gemini-3.1-flash-lite` (qua endpoint tương thích OpenAI; wiki ở mục 4 dùng Claude). Số liệu từ `scratch_part5.py`, không gọi API.

| Loại node / quan hệ | Số lượng | Lớp |
|---|---:|---|
| Node Symbol | 266 | deterministic |
| Node Page | 110 | deterministic |
| Node Section | 11 | deterministic |
| Node Object | 11 | deterministic |
| Node Option / Feature / Library / Method / Value / Component / Mode / Event | 94 / 83 / 56 / 53 / 50 / 36 / 24 / 12 (tổng 408) | llm (`ent:`) |
| MENTIONS | 434 | deterministic |
| LINKS_TO | 347 | deterministic |
| MEMBER_OF | 256 | deterministic |
| IN_SECTION | 110 | deterministic |
| NEXT | 95 | deterministic |
| CONFIGURED_BY | 176 | llm |
| PART_OF | 172 | llm |
| REQUIRES | 131 | llm |
| DEFAULT_IS | 62 | llm |
| INCOMPATIBLE_WITH | 26 | llm |
| IGNORES | 22 | llm |
| ALTERNATIVE_TO | 18 | llm |
| REPLACED_BY | 12 | llm |
| MENTIONED_IN | 844 | derived |
| RELATED | 582 (156 khi chạy `--no-llm`) | derived |
| **Tổng cạnh** | deterministic 1242 · llm 619 · derived 1426 | |

- Lớp LLM: 619 triple trên 108 trang (TB 5.7 triple/trang); 2 trang 0 triple (`examples-chronograph` 177 ký tự, `examples-incidenttimeline` 259 ký tự, model trả `[]`). Trong 1238 đầu mút triple, 142 (11.5%) khớp vào node `sym:` có sẵn, 1096 tạo node `ent:` mới (457 tên thực thể khác nhau).
- Chi phí index graph (`out/index_costs.json`): 110 lời gọi strong, 124 365 token vào / 45 710 token ra, 198.5 s LLM, 0.0997 USD theo giá Gemini (0.25 / 1.50 USD mỗi 1M token vào/ra; lúc build đã ghi nhầm 0.7058 USD vì `.env` còn giá Claude).
- Tỉ lệ triple bị loại (tính lại từ câu trả lời thô trong cache): model đề xuất 624 item, giữ 619, loại 5 (0.8%) — sai ontology 0%, sai evidence 0.8% (5/624), head/tail rỗng 0; 0 type ngoài `ENTITY_TYPES` phải đổi thành `Feature`; mọi câu trả lời đều parse được.
- Triple về PDF export (q11), 14 triple: 7 triple PDF export `-REQUIRES->` PDFKit / SVG-to-PDFKit / `pdfkit.standalone.cjs` / "extra dependencies" / "Library" từ `about-security`, `integrations-third-party-libraries`, `installing-upgrading`, `installing-using-graph-nexus-with-plain-javascript` và `-rollup`, cộng 1 triple đảo chiều `Nexus -REQUIRES-> PDF export` (`-webpack`); không triple nào biểu diễn vế "không cần dependency, PDF writer có sẵn" của `features-pdf-export`.
- 3 triple hữu ích nhất:
  1. `3D view -INCOMPATIBLE_WITH-> map mode` [features-3d-view], evidence: *"Map mode is always 2D: `view3d` is ignored while a map is shown."* Phục vụ q10: map mode luôn 2D, `view3d` bị bỏ qua khi đang mở map.
  2. `centrality metrics -IGNORES-> Self Links` [features-self-links], evidence: *"The centrality metrics (betweenness, closeness, eigenCentrality and pageRank) don't consider self links in their calculations"*. Phục vụ q06 về phần PageRank; phần degree nằm ở triple bổ sung `degrees -IGNORES-> Self Links` cùng trang (*"The degrees function doesn't count self links in the number of each node's links."*).
  3. `Map mode -INCOMPATIBLE_WITH-> combo().open()` [basics-map-mode], evidence: *"You can't open combos in map mode. Open combos in network mode are closed during the transition to map mode."* Phục vụ q09: combo đang mở sẽ bị đóng khi chuyển sang map mode, và không thể mở combo trong map mode.
- 1 triple sai lọt qua bộ lọc, và vì sao lọt: `lens -REPLACED_BY-> closed groups` [timeline-js-migration], evidence: *"If there are too many rows to label, instead of groups users can now open and close the lens."* Câu trích nói closed groups được thay bằng lens, nên triple bị đảo chiều (đúng phải là `closed groups -REPLACED_BY-> lens`); triple này ảnh hưởng trực tiếp tới q13 ("what replaced closed groups"). Triple này lọt vì `evidence_ok` chỉ kiểm tra câu evidence có xuất hiện (hoặc trùng từ đạt ngưỡng) trong trang nguồn hay không, chứ không kiểm tra quan hệ hay chiều quan hệ có đúng với nghĩa của câu trích dẫn hay không.

**Nhận xét:** Việc chỉ 11,5% đầu mút triple khớp vào node Symbol có sẵn và 88,5% tạo node ent: mới cho thấy lớp LLM và lớp deterministic đang liên kết rất lỏng lẻo, vận hành gần như hai đồ thị tách rời. Giả thuyết (sẽ kiểm chứng ở Part 6): khi GraphRAG xuất phát từ một node Symbol (ví dụ sym:Chart.export hay sym:GraphNexus.mode), `expand` (cạnh vào + ra, tối đa 2 bước) vẫn chạm được các node ent: qua đường gián tiếp Symbol ← MENTIONS ← Page ← MENTIONED_IN ← ent:, nhưng chỉ tới đầu mút của triple, còn cạnh triple đi tiếp có thể nằm ngoài 2 bước; đường đi này cũng bị chặn khi trang trung gian có bậc vượt `HUB_DEGREE = 40` (bậc trang trung vị 23, lớn nhất 205). Vì phần lớn khái niệm thực thể/tính năng/tùy chọn trong triple nằm ở các node ent: riêng biệt, truy vấn buộc phải bắc cầu gián tiếp qua các cạnh trung gian như MENTIONED_IN / RELATED hoặc khớp tên/từ khóa thay vì đi thẳng theo cùng một node khái niệm.

Bên cạnh đó, dù có 8 triple REQUIRES liên quan đến PDF export (7 đúng chiều, 1 đảo chiều), đồ thị lại thiếu hoàn toàn vế "không cần dependency": ontology có quan hệ mang nghĩa phủ định (IGNORES, INCOMPATIBLE_WITH) nhưng không có quan hệ nào diễn đạt "X không cần Y" (ngược nghĩa với REQUIRES), nên câu "None. The PDF writer is built into Nexus" không có chỗ để biểu diễn. Vì vậy, nếu GraphRAG chỉ đọc các triple, nó sẽ dễ bỏ lỡ hoặc không thể phát hiện trọn vẹn mâu thuẫn ở q11 do chỉ nhìn thấy một phía của tranh chấp (các yêu cầu phụ thuộc). Tuy nhiên GraphRAG của lab không chỉ đọc triple: `textualize` còn gắn một đoạn văn gốc cho mỗi trang trong top `MAX_PAGES = 6`, nên vế phủ định vẫn có thể xuất hiện qua đoạn văn nếu `features-pdf-export` lọt vào top-6 và đoạn được gắn chứa câu đó — điều này sẽ kiểm tra ở Checkpoint 6.

## 6. GraphRAG

Số liệu từ `scratch_part6.py` trên graph đầy đủ ở mục 5; câu trả lời sinh bằng `gemini-3.1-flash-lite`. `textualize` ưu tiên các trang BM25 top-3 (cùng truy vấn với `seeds`) trước khi xếp theo số fact; không có bước này q11 chỉ lấy được 2/3 gold (mất `integrations-third-party-libraries`) và q13 0/1 (mất `timeline-js-migration`).

- q11: trang nào lọt vào subgraph? So với top-6 của flat:

  | | q11 |
  |---|---|
  | Seed (7) | `ent:pdf export`, `ent:library`, `ent:export`, `ent:nexus`, `page:integrations-third-party-libraries`, `page:about-security`, `page:basics-architecture` |
  | Subgraph | 200 node, 493 cạnh, 60 node trang; cả 3 trang gold nằm trong subgraph |
  | Trang đưa vào context (thứ tự) | `integrations-third-party-libraries`, `about-security`, `basics-architecture`, `features-pdf-export`, `graph-nexus`, `about-alpha-beta-features` — gold 3/3 |
  | Flat top-6 (heading) | `integrations-third-party-libraries`, `about-security`, `basics-architecture`, `graph-nexus`, `features-chart-export`, `features-pdf-export` — gold 3/3 |
  | Triple PDF (lớp llm) | 14/14 nằm trong subgraph và trong 40 fact của context (8 `REQUIRES`, còn lại CONFIGURED_BY / ALTERNATIVE_TO / INCOMPATIBLE_WITH / IGNORES / PART_OF) |
  | 40 fact theo quan hệ | PART_OF 21, REQUIRES 13, CONFIGURED_BY 3, INCOMPATIBLE_WITH 1, ALTERNATIVE_TO 1, IGNORES 1 |
  | Đoạn văn của `features-pdf-export` | chunk "PDF Export > Introduction"; context không chứa "built into Nexus" / "nothing extra to install". BM25 trong trang: Introduction 12.51 vs Dependencies (chunk chứa "None. The PDF writer is built into Nexus…") 12.20 |
  | Câu trả lời `graph` | "Yes, PDF export requires the third-party library PDFKit … Additionally, it can optionally use the SVG-to-PDFKit library" — không nêu mâu thuẫn mà `expected` yêu cầu |
  | Câu trả lời `hybrid` | giống `graph` (4 chunk flat thêm vào đều thuộc trang đã có; context +1 token) |

- Bỏ hub cut-off thì sao (số node, chất lượng câu trả lời): đặt `HUB_DEGREE = 10⁹`, đo trên 23 câu có gold (không gọi LLM):

  | Thiết lập | Node TB | Cạnh TB | Context token TB | Page recall TB |
  |---|---:|---:|---:|---:|
  | `HUB_DEGREE = 40` | 251 | 667 | 2371 | 0.96 |
  | Không cắt hub | 458 | 1343 | 2357 | 0.96 |

  5 câu đổi danh sách trang khi bỏ cắt: q07, q14, q16, q18, q20. q11 không cắt: 329 node / 941 cạnh (so với 200 / 493), cùng 6 trang, cùng ~2205 context token và cùng câu trả lời.

**Nhận xét:** Cả hai giả thuyết ở mục 5 đều bị bác bỏ với q11: toàn bộ 14 triple về PDF đều xuất hiện trong subgraph và lọt vào top-40 fact của context (vì ent:pdf export là seed nên các cạnh của nó được duyệt ngay từ bước 1), nhưng vế phủ định "không cần dependency" vẫn không tới được context.

Vì vậy, dù đạt đủ 3/3 trang gold và giữ trọn 14 triple về PDF, graph vẫn trả lời lệch kỳ vọng của q11 (chỉ khẳng định một chiều rằng PDF export cần thư viện PDFKit mà không chỉ ra mâu thuẫn, kể cả ở chế độ hybrid khi 4 chunk flat thêm vào đều thuộc các trang đã có và chỉ tăng 1 token). Nguyên nhân nằm ở cả tầng biểu diễn tri thức lẫn tầng chọn đoạn: ontology thiếu quan hệ biểu diễn việc không cần phụ thuộc; từ vựng câu hỏi (require, third-party, library) lệch với cách diễn đạt của nguyên văn (None… built into Nexus… nothing extra to install), nên cả cách chọn chunk đang dùng (đếm token trùng) lẫn BM25 (thử riêng: Introduction 12.51 vs Dependencies 12.20) đều chọn chunk Introduction thay vì chunk Dependencies; đồng thời hơn một nửa context (21/40 fact) bị chiếm bởi PART_OF có giá trị phân biệt thấp, làm loãng tín hiệu đối chiếu. Như vậy ở q11, flat, agentic và graph đều trượt; chỉ wiki phát hiện được mâu thuẫn, và là ở bước index (mục 4).

Về HUB_DEGREE=40, khi bỏ cắt trên 23 câu có gold, subgraph phình gần gấp đôi (từ trung bình 251 node / 667 cạnh lên 458 node / 1343 cạnh) nhưng context token (2371 vs 2357) và page recall (0.96 vs 0.96) gần như không đổi do bị chặn bởi MAX_FACTS = 40, MAX_PAGES = 6 và ưu tiên trang seed BM25. Cut-off vẫn ảnh hưởng tới nội dung context: 5 câu (q07, q14, q16, q18, q20) đổi danh sách trang, chỉ là không đổi các trang gold. Trên graph này chi phí tính toán gần như không đáng kể (mỗi câu khoảng 0.1 s cả khi có lẫn không có cut-off), nên lợi ích kiềm chế kích thước đồ thị duyệt là lợi ích dự kiến khi đồ thị dày hơn hoặc số hop lớn hơn. Giả thuyết (chưa kiểm chứng): cơ chế này chỉ trở nên thật sự quan trọng khi tầng textualize nới rộng ngân sách fact/page, khi truy vấn cần nhiều hop hơn qua các node bậc cao, hoặc khi bỏ qua bước chọn đoạn theo trang seed.

Đánh giá còn các giới hạn sau: câu trả lời của GraphRAG dùng Gemini flash-lite, mỗi câu mới chạy một lần, và mới phân tích sâu một câu (q11); `textualize` lệch khỏi docstring ở chỗ ưu tiên trang seed BM25, và chính thay đổi này góp phần giữ page recall không đổi khi bỏ cut-off.

## 7. Benchmark

Dán bảng chính từ `out/benchmark.md`:

25 câu, 6 hệ, một lượt chạy; generator và judge đều là `gemini-3.1-flash-lite` (qua endpoint tương thích OpenAI), giá 0.25 / 1.50 USD mỗi 1M token vào/ra ghi theo từng dòng; chi phí judge không tính. 150/150 lượt chạy, 0 lỗi.

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 28% | 0% | 1.34 | 1.0 | 41 / 98 | 0.0002 | 0 |
| flat | 96% | 93% | 1.16 | 1.0 | 1051 / 72 | 0.0004 | 0 |
| agentic | 96% | 92% | 2.15 | 2.3 | 2076 / 135 | 0.0007 | 0 |
| wiki | 92% | 98% | 0.99 | 1.0 | 2320 / 69 | 0.0007 | 0 |
| graph | 84% | 96% | 0.99 | 1.0 | 2593 / 54 | 0.0007 | 0 |
| hybrid | 88% | 98% | 0.97 | 1.0 | 2638 / 57 | 0.0007 | 0 |

Accuracy theo loại câu:

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 0% | 75% | 75% | 100% | 75% | 75% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 33% | 100% | 100% | 83% | 83% | 83% |
| multi_hop (n=4) | 25% | 100% | 100% | 100% | 75% | 100% |
| single_hop (n=13) | 38% | 100% | 100% | 88% | 88% | 88% |
| unanswerable (n=2) | 0% | 100% | 100% | 100% | 100% | 100% |

Các câu mà các hệ có retrieval không cùng điểm (điểm từng câu đầy đủ ở `out/benchmark.md`):

| id | type | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| q07 | aggregation | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q09 | cross_component | 1.0 | 1.0 | 0.5 | 0.5 | 0.5 |
| q11 | conflict | 0.5 | 0.5 | 1.0 | 0.5 | 0.5 |
| q12 | single_hop | 1.0 | 1.0 | 0.5 | 0.5 | 0.5 |
| q13 | single_hop | 1.0 | 1.0 | 0.5 | 0.5 | 0.5 |
| q16 | single_hop | 1.0 | 1.0 | 0.5 | 1.0 | 1.0 |
| q18 | multi_hop | 1.0 | 1.0 | 1.0 | 0.0 | 1.0 |
| q19 | single_hop | 1.0 | 1.0 | 1.0 | 0.5 | 0.5 |

Khoảng tin cậy 95% bằng bootstrap (lấy mẫu lại 25 câu có hoàn lại 1000 lần, seed 0; `scratch_part7.py`):

| So sánh | Hiệu accuracy (điểm %) | 95% CI | Chứa 0? |
|---|---:|---|---|
| agentic − flat | +0.0 | [+0.0, +0.0] | có (điểm giống hệt trên 25 câu) |
| wiki − flat | −4.0 | [−14.0, +6.0] | có |
| graph − flat | −12.0 | [−22.0, −4.0] | không |
| hybrid − flat | −8.0 | [−16.0, −2.0] | không |
| hybrid − graph | +4.0 | [+0.0, +12.0] | có |
| wiki − graph | +8.0 | [−2.0, +20.0] | có |
| flat − closed_book | +68.0 | [+54.0, +82.0] | không |

Nhóm multi_hop + cross_component + conflict (8 câu, điều kiện bonus): flat 94%, hybrid 88%, graph 75%; graph − flat −18.8 điểm % (95% CI [−43.8, +0.0]), hybrid − flat −6.2 (CI [−18.8, +0.0]) — không đạt ngưỡng +15.

Chi phí theo câu và hoà vốn so với flat (`scratch_part7.py`):

| system | accuracy | cost/q (USD) | tokens/q (vào+ra) | chi phí index (USD) | tiết kiệm/q so với flat (USD) | hoà vốn |
|---|---:|---:|---:|---:|---:|---|
| flat | 96% | 0.00037 | 1123 | 0 | 0 | – |
| agentic | 96% | 0.00072 | 2210 | 0 | −0.00035 | – |
| wiki | 92% | 0.00068 | 2388 | 1.0521 (giá Claude) | −0.00031 | không bao giờ (tốn hơn flat mỗi câu) |
| graph | 84% | 0.00073 | 2647 | 0.0997 | −0.00036 | không bao giờ (tốn hơn flat mỗi câu) |
| hybrid | 88% | 0.00075 | 2695 | 0.0997 (dùng chung graph) | −0.00038 | không bao giờ (tốn hơn flat mỗi câu) |

Chi phí index quy ra số câu flat: wiki ≈ 2 844 câu (giá Claude) hoặc ≈ 751 câu nếu cùng token tính theo giá Gemini (0.2779 USD); graph ≈ 269 câu.

Độ dài câu trả lời theo điểm judge (150 câu trả lời):

| Điểm judge | Số câu trả lời | Số từ TB | Số từ trung vị |
|---|---:|---:|---:|
| 0 | 16 | 53 | 42 |
| 0.5 | 26 | 47 | 39 |
| 1 | 108 | 32 | 27 |

Số từ TB theo hệ: closed_book 62, flat 35, agentic 32, wiki 34, graph 27, hybrid 30.

1. Hệ thống thắng ở từng loại câu, và vì sao (1–2 câu cụ thể làm dẫn chứng): Theo loại câu, wiki thắng aggregation (100% so với 75% của mọi hệ khác; q07) và conflict (100% so với 50%; q11); flat và agentic đạt 100% ở single_hop và cross_component; multi_hop hoà giữa flat, agentic, wiki và hybrid (100%), graph 75% do q18 (0 điểm, recall 0); unanswerable mọi hệ có retrieval đều đạt 100%. Trên tổng thể 25 câu, flat và agentic có điểm giống hệt nhau (agentic - flat = +0.0, 95% CI [0, 0]), và trên nhóm bonus 8 câu (multi_hop, cross_component, conflict), flat dẫn đầu với 94%, vượt hybrid (88%) và graph (75%), nên không đạt ngưỡng bonus yêu cầu graph hoặc hybrid hơn flat ít nhất 15 điểm. Khoảng tin cậy bootstrap 95% (1.000 lần lấy mẫu lại) cho thấy graph - flat (-12.0, CI [-22, -4]) và hybrid - flat (-8.0, CI [-16, -2]) đều kém hơn flat có ý nghĩa thống kê trên mẫu này, còn wiki - flat (-4.0, CI [-14, +6]) và wiki - graph (+8.0, CI [-2, +20]) chưa tách biệt rõ vì chứa 0. Lý do chính là flat đưa trực tiếp các đoạn tài liệu sát câu hỏi nhất vào ngữ cảnh gọn, trong khi graph dễ bị loãng bởi các cạnh cấu trúc/quan hệ yếu hoặc thiếu vế phủ định (như ở q11 về PDF export).
2. Recall có giải thích được accuracy không? Trường hợp recall cao mà vẫn sai: Không đủ để giải thích trọn vẹn accuracy. Wiki và hybrid có recall cao nhất (98%) nhưng accuracy (92%, 88%) thấp hơn flat (recall 93%, accuracy 96%); ngược lại ở q18, graph có recall 0 và điểm 0, khớp nhau. Độ phủ trang cao chỉ cho biết tài liệu liên quan có xuất hiện trong ngữ cảnh, nhưng câu trả lời vẫn có thể mất điểm nếu thiếu chi tiết cụ thể trong đoạn văn/triple hoặc không nêu đủ hai vế của mâu thuẫn. Điển hình là ở q11, dù đạt đủ trang gold liên quan đến PDF export, câu trả lời vẫn chỉ khẳng định một chiều về PDFKit thay vì chỉ ra sự đối lập với việc có writer tích hợp sẵn.
3. Điểm hoà vốn của wiki / graph (cách tính và kết quả): Nếu tính theo cách "tiết kiệm chi phí mỗi câu hỏi", cả wiki, graph và hybrid đều không bao giờ hoà vốn vì chi phí trung bình mỗi câu cao hơn flat ($0.0007 so với $0.0004) do ngữ cảnh dài gấp khoảng 2–2,4 lần. Nếu quy chi phí xây dựng index ban đầu ra số câu flat tương đương để đánh đổi, wiki tương đương khoảng 2.844 câu theo giá Claude (hoặc 751 câu nếu tính lại theo giá Gemini $0.28), còn graph tương đương khoảng 269 câu.
4. Kiểm tra tay 5 câu: đồng ý với judge 4/6 (chấm 6 cặp thay vì 5: q09 · wiki, q11 · flat, q11 · wiki, q13 · graph, q18 · graph, q24 · closed_book). Hai cặp không đồng ý, cả hai đều do judge chấm cao hơn tôi: q11 · wiki (judge 1.0, tôi 0.5) — câu trả lời bỏ lỡ ý writer tích hợp sẵn trên trang PDF Export và gán vế còn lại cho trang core/security cùng nguồn `[wiki:dependencies-security]` thay vì đối chiếu đúng mâu thuẫn như reference; q13 · graph (judge 0.5, tôi 0) — câu trả lời chỉ nêu được 1/5 ý của reference và nói chung chung về các API bị xoá thay vì liệt kê các API cụ thể theo yêu cầu. Thiên lệch có thể có khi judge cùng model với generator: Trong các ca đáng chú ý, q09 · wiki được 0.5 điểm do judge nhận xét câu trả lời nói "tài liệu không giải thích", q13 · graph được 0.5 điểm vì nêu đúng lens thay closed groups nhưng thiếu danh sách API bị xoá (dù triple đảo chiều ở mục 5 không làm câu trả lời đảo chiều theo), còn q24 · closed_book bị 0 điểm do tự bịa "không có bản thương mại". Về độ dài, câu 1.0 điểm ngắn hơn trung bình (32 từ) so với câu 0 điểm (53 từ), và closed_book dài nhất (62 từ) nhưng sai nhiều nhất—trên tập này không thấy dấu hiệu judge thiên vị câu dài, dù so sánh này bị nhiễu vì closed_book vừa dài vừa sai. Tuy nhiên, khi judge và generator dùng chung một model, vẫn có thể tồn tại thiên lệch đánh giá cùng văn phong/cách lập luận hoặc bỏ sót lỗi tinh vi mà chính họ dễ mắc; vì judge cùng model với mọi hệ, thiên lệch này có thể đẩy điểm tuyệt đối lên nhưng ít ảnh hưởng tới thứ hạng giữa các hệ.

Giới hạn của kết quả (cỡ mẫu, số lần chạy, giá token có thật hay placeholder): Đánh giá dựa trên bộ 25 câu hỏi, mỗi câu chạy 1 lần cho từng hệ thống; nhóm conflict chỉ có 1 câu và aggregation 2 câu. Giá token đều là giá thật nhưng thuộc hai bảng giá khác nhau: benchmark và graph tính theo giá gemini-3.1-flash-lite ($0.25 / 1M input, $1.50 / 1M output; chi phí index graph $0.0997, lúc build đã ghi nhầm $0.71 theo giá Claude), còn wiki ($1.05) và các số ở mục 3 tính theo giá niêm yết Claude vì được chạy bằng Claude. Các phần dùng model khác nhau (mục 3 và wiki: Claude; graph và benchmark: Gemini), judge cùng model với generator, và lối tắt ABSTAIN chấm 1 điểm mà không đọc phần còn lại của câu trả lời.

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn flat RAG làm baseline mặc định (kết hợp quy trình kiểm soát mâu thuẫn tài liệu riêng biệt ở bước biên soạn/kiểm duyệt), vì trên 25 câu benchmark nó đồng hạng cao nhất với agentic (96%)—đặc biệt 94% trên nhóm câu hỏi khó/bonus—với độ dài ngữ cảnh gọn và chi phí thấp nhất trong các hệ có retrieval ($0.0004/câu), trong khi wiki, graph và hybrid không bao giờ hoà vốn nếu chỉ kỳ vọng tiết kiệm chi phí từng câu so với flat."*

Flat vẫn thua wiki ở nhóm conflict và aggregation (q11, q07), và chính wiki đã phát hiện mâu thuẫn PDF ngay ở bước index (mục 4), nên bước kiểm soát mâu thuẫn ở trên có thể dùng chính cơ chế lint của wiki. Trong triển khai thực tế, chỉ nên cân nhắc graph hoặc hybrid cho các bài toán truy vết quan hệ phụ thuộc/xung đột rõ ràng sau khi đã bổ sung quan hệ phủ định, chuẩn hoá thực thể tốt hơn và kiểm chứng vượt flat ít nhất 15 điểm trên tập câu hỏi đặc thù của sản phẩm.
