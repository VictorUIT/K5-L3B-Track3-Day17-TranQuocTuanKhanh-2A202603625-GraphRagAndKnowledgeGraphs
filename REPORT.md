# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Trần Quốc Tuấn Khanh · **MSSV:** 2A202603625 · **Provider / model:** Claude (`anthropic`, `claude-sonnet-5-5` / `claude-haiku-5-5`) cho mục 3 và build wiki (mục 4); Gemini (`openai` qua endpoint tương thích OpenAI, strong = fast = `gemini-3.1-flash-lite`) cho mục 5–7 (triple, GraphRAG, benchmark generator + judge).

## 0. Đọc repo (mục 0.1)

1. **Công bằng:** mọi hệ gọi LLM qua cùng `llm.chat()` ("same client, same model, same max_tokens. Only the *context* changes") và sinh câu trả lời bằng cùng `generate()`, trên cùng `questions.json`, chấm bằng cùng judge (chi phí judge bị loại khỏi số liệu hệ thống); cache trả lại cả độ trễ gốc; chi phí index ghi riêng ở `out/index_costs.json`. **Token của thread song song:** `llm.usage()` là riêng theo thread (`threading.local`); trong `llm.imap` / `pmap`, mỗi worker `reset_usage()` rồi cộng bộ đếm của mình vào thread cha bằng `_merge(parent, child)` dưới `_lock`, nên `run_one` chỉ thu token của đúng (system, câu hỏi).
2. Mỗi file `data/raw/*.md` có front-matter `url, title, section, prev, next, links, symbols` rồi markdown (`slug` = tên file; `symbols` lấy từ anchor link tới trang API). `next` → cạnh `NEXT` (Part 5) và trang kế tiếp trong `follow_links` (Part 3); `prev` không tạo cạnh; `NEXT` thuộc `SKIP_RELATIONS` nên GraphRAG không đi theo. `links` → `LINKS_TO` (Part 5) và `follow_links` (Part 3). `symbols` → node `Symbol` + `MENTIONS` / `MEMBER_OF` (Part 5), điểm neo seed (Part 6), thống kê symbol (Part 1).
3. 25 câu, 6 loại: single_hop 13, multi_hop 4, cross_component 3, aggregation 2, unanswerable 2, conflict 1. Dự đoán: flat dễ hụt ở multi_hop / cross_component (top-k không gom đủ nhiều trang) hoặc conflict (top-k chỉ kéo về một phía). Thực tế (mục 7): flat đạt 100% ở multi_hop và cross_component, chỉ thua wiki ở conflict (q11) và aggregation (q07).

## 1. Khám phá corpus

110 trang: timeline-js 24, timeline-react 21, examples 13, features 12, installing 10, basics 8, best-practices 7, integrations 6, about 5, graph-nexus 3, site 1 (TB 626 từ, trung vị 446). Dài nhất `timeline-js-api` (6357 từ), ngắn nhất `examples-teammessages` (19 từ). Gần trùng (Jaccard shingle 5 từ): 16 cặp ≥ 0.5, 7 ≥ 0.7, 2 ≥ 0.9; 15/16 là `timeline-js-*` ↔ `timeline-react-*`, cặp còn lại cùng section (`…-with-react` ↔ `…-with-vue`, 0.555). Top symbol: `Chart.load` 12 trang, `Chart.layout` 10, `Chart.foreground` 8; 266 symbol, 185 chỉ ở 1 trang. Hub: `graph-nexus-api` được 37 trang link tới.

**Nhận xét:** Corpus trùng lặp mạnh: 16 cặp trang gần trùng, 15 cặp là js ↔ react, hai section này chiếm 45/110 trang, nên các chunk gần giống nhau dễ chiếm chỗ trong top-k (q13 ở mục 2). Thông tin cần thiết bị rải qua nhiều trang khiến top-k không gom đủ — ở mục 2, q09 và q10 chỉ đạt recall@6 0.50, dù khó khăn ở mức retrieval này không nhất thiết làm sai câu trả lời (flat vẫn đạt 100% ở hai loại câu này ở mục 7). Sự lệch từ vựng giữa câu hỏi và nguyên văn (q11: "require / third-party / library" so với "None… built into Nexus…") làm điểm BM25 sát nút và đẩy nhầm đoạn ít liên quan lên trên. Khi tài liệu mâu thuẫn, xếp hạng theo độ tương đồng cục bộ dễ kéo về một phía thay vì làm nổi bật sự đối lập.

## 2. Chunking, BM25, flat RAG

Chỉ đo retrieval (BM25), top-6 chunk. Ô = recall@6 (hạng của chunk gold đầu tiên); 16/23 câu có gold cho kết quả giống hệt nhau.

| Câu hỏi | Gold page | `fixed` top-6 có gold? | `heading` top-6 có gold? |
|---|---|---|---|
| q10 (cross_component) | features-3d-view, basics-map-mode | 0.50 (#3) | 0.50 (#1) |
| q11 (conflict) | features-pdf-export, about-security, integrations-third-party-libraries | 0.67 (#2) | 1.00 (#1) |
| q13 (single_hop) | timeline-js-migration | 1.00 (#2) | 1.00 (#1) |
| q18 (multi_hop) | about-deprecation-process, installing-upgrading | 0.50 (#2) | 0.50 (#4) |
| **Tổng 23 câu** | hit@6 / recall@6 / MRR / số trang khác nhau | 1.00 / 0.92 / 0.86 / 3.7 (499 chunk) | 1.00 / 0.93 / 0.95 / 3.4 (811 chunk) |

**Vì sao breadcrumb và tokenizer tách `camelCase` giúp BM25?** Dù hit@6 bằng nhau và recall gần tương đương, heading nâng MRR từ 0.86 lên 0.95; ở q11, features-pdf-export đứng hạng 6 với heading nhưng rơi xuống hạng 7 (ngoài top-6) với fixed, trong khi hai trang fixed lấy được đều nói PDF export cần PDFKit. Ở q10, breadcrumb đẩy trang gold từ hạng 3 lên hạng 1, nhưng ở q18 heading tụt xuống hạng 4 vì từ deprecated có trong query và lặp lại hai lần trong breadcrumb của timeline-js-alpha-beta. Về tokenizer, tài liệu viết tên symbol (setMapMode) còn người hỏi viết "map mode"; nếu chỉ giữ token liền setmapmode, BM25 sẽ không khớp được, nhưng tác động này chưa đo được trên bộ câu hỏi. Ở q13, chunk của timeline-react-migration chen vào top-6 ở cả hai chiến lược, và heading có ít trang khác nhau hơn (3.4 so với 3.7) do chunk ngắn hơn. Giới hạn: 23 câu, chỉ đo retrieval, chỉ BM25, q11 nằm sát ngưỡng top-6.

## 3. Agentic loop

`max_steps=4`, judge trên `MODEL_FAST`, search ban đầu `k=4` (flat `k=6`); chạy bằng Claude trên 8 câu.

| Câu | Số bước | Chuỗi hành động | Dừng vì |
|---|---|---|---|
| q01 (dừng ngay bước 1) | 1 | `answer` (`sufficient=True`) | Đủ |
| q25 (phải `follow_links`) | 4 | `search` → `search` → `follow_links(graph-nexus)` → `open_page(installing-installing-graph-nexus)` | Hết bước, `sufficient=False`, từ chối đúng |
| q24 | 4 | 4 × `search` (license / pricing) | Hết bước, `sufficient=False`, từ chối đúng |

**Agentic tốn thêm bao nhiêu lời gọi LLM / token so với flat?** Trung bình 8 câu: 1.0 → 2.8 lời gọi, độ trễ 2.0 s → 4.6 s, token vào 1572 → 1620 (strong) + 2714 (fast), 0.0050 → 0.0054 USD/câu (giá niêm yết Claude); chênh lệch dồn vào câu unanswerable (q25: 1 → 5 lời gọi, 0.0035 → 0.0108 USD). 6/8 câu dừng ngay bước 1.

Trên mẫu 8 câu, 1.8 lời gọi thêm không đổi lại thêm trang gold nào: agentic chưa lần nào vượt flat về số trang gold, ở q11 còn giảm từ 3/3 xuống 2/3 do k=4 ban đầu bỏ lỡ features-pdf-export, còn ở q24 và q25 câu trả lời giống hệt flat. Việc judge gán sufficient=False ở q24 và q25 khớp đúng với câu không có đáp án—tín hiệu cho selective generation—dù mới dựa trên 2 câu và flat cũng đã tự từ chối đúng. Ở q09 và q10, judge đánh giá đủ ngữ cảnh dù mới có 1/2 trang gold, và điều đó hợp lý vì mọi ý của expected đều nằm trên một trang gold. Ở q11, cả flat lẫn agentic đều không chỉ ra mâu thuẫn (phân tích ở mục 6).

## 4. Compiled wiki

- Dòng `CONFLICT:` tìm được (topic `export`, nguyên văn): *CONFLICT: PDF export "needs no dependency because the PDF writer is built into Nexus" [graph-nexus-features-pdf-export] vs "Map mode and PDF export need extra dependencies that Nexus does not bundle" [graph-nexus-installing-using-graph-nexus-with-rollup]*. Kiểm tra trên trang gốc: `features-pdf-export`: "None. The PDF writer is built into Nexus, so there is nothing extra to install, import or load with a script tag." ↔ `about-security`: "Using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins." (`installing-upgrading` và `integrations-third-party-libraries` cũng nói cần PDFKit) — mâu thuẫn có thật.
- Chi phí index wiki (`out/index_costs.json`): 132 lời gọi (110 fast + 22 strong), 306 321 token vào / 134 192 token ra, 1.0521 USD theo giá niêm yết Claude (không tính lần thử `--limit 10` và các lần build lỗi).
- Số liệu khác: 185 nhãn topic, 0 nhãn ngoài `TOPICS` bị loại; 16 trang `timeline-react-*` → `timeline-js-*` bị gộp (Jaccard 0.523–0.978, 153 fact bị loại); 994/1014 bullet (98.0%) trích slug có thật; 1/22 bài (`timeline-component`) bị cắt ở `max_tokens=8000`; 30 dòng `CONFLICT`.

**Phân loại 30 dòng CONFLICT:** 11/30 (36.7%) mâu thuẫn thật (2, 3, 4, 9, 10, 11, 13, 15, 16, 17, 23), 10/30 (33.3%) nhầm phạm vi (1, 5, 6, 7, 12, 14, 18, 19, 29, 30), 9/30 (30.0%) suy diễn quá mức (8, 20, 21, 22, 24, 25, 26, 27, 28). Gộp các dòng lặp (2 & 15 về dependency; 3, 4, 16, 23 về Leaflet; 11 & 17 về nexusgraph vs graph-nexus), 11 dòng thật tương ứng với 6 mâu thuẫn riêng biệt, nên nhiều dòng trong _lint.md phản ánh lặp lại cùng một xung đột qua nhiều topic.

**Nhận xét:** Ở dòng CONFLICT PDF, việc trích dẫn phụ thuộc mạnh vào related_facts (top-15 BM25): các fact nêu rõ PDFKit ở about-security và integrations-third-party-libraries bị các fact về WebGL, CORS và web server lấn khỏi top-15, bài export chỉ nhận được fact PDF từ rollup; bước biên dịch bắt được tín hiệu mâu thuẫn nhưng dễ chọn nguồn trích dẫn yếu. Bộ lọc topic không kích hoạt lần nào (chưa được thử thách hơn là đã chứng minh), còn dedup có thể làm mất chi tiết riêng của bản React ở các cặp Jaccard thấp (handling-events 0.523) — rủi ro chưa được đối chiếu. Giới hạn: nhãn CONFLICT do một người tự gán.

## 5. Knowledge graph

Graph đầy đủ: **806 node / 3287 cạnh**, lớp LLM trích bằng Gemini.

| Loại node / quan hệ | Số lượng | Lớp |
|---|---|---|
| Node Symbol 266, Page 110, Section 11, Object 11; cạnh MENTIONS 434, LINKS_TO 347, MEMBER_OF 256, IN_SECTION 110, NEXT 95 | 398 node, 1242 cạnh | deterministic |
| Node Option 94, Feature 83, Library 56, Method 53, Value 50, Component 36, Mode 24, Event 12; cạnh CONFIGURED_BY 176, PART_OF 172, REQUIRES 131, DEFAULT_IS 62, INCOMPATIBLE_WITH 26, IGNORES 22, ALTERNATIVE_TO 18, REPLACED_BY 12 | 408 node, 619 cạnh | llm |
| MENTIONED_IN 844, RELATED 582 (156 khi `--no-llm`) | 1426 cạnh | derived |

- Tỉ lệ triple bị loại: sai ontology 0%, sai evidence 0.8% (5/624); 0 type phải đổi thành `Feature`. Chi phí index graph: 110 lời gọi, 124 365 / 45 710 token, 0.0997 USD theo giá Gemini.
- 3 triple hữu ích nhất: `3D view -INCOMPATIBLE_WITH-> map mode` [features-3d-view] cho q10 ("Map mode is always 2D: `view3d` is ignored while a map is shown."); `centrality metrics -IGNORES-> Self Links` [features-self-links] cho q06 phần PageRank (phần degree ở `degrees -IGNORES-> Self Links`); `Map mode -INCOMPATIBLE_WITH-> combo().open()` [basics-map-mode] cho q09 ("You can't open combos in map mode…").
- 1 triple sai lọt qua bộ lọc, và vì sao lọt: `lens -REPLACED_BY-> closed groups` [timeline-js-migration], evidence: *"If there are too many rows to label, instead of groups users can now open and close the lens."* Câu trích nói closed groups được thay bằng lens, nên triple bị đảo chiều (đúng là `closed groups -REPLACED_BY-> lens`), ảnh hưởng trực tiếp tới q13. Triple lọt vì `evidence_ok` chỉ kiểm tra câu evidence có xuất hiện (hoặc trùng từ đạt ngưỡng) trong trang nguồn, không kiểm tra quan hệ hay chiều quan hệ có đúng với nghĩa câu trích.

**Nhận xét:** Chỉ 11,5% đầu mút triple khớp vào node Symbol có sẵn, 88,5% tạo node ent: mới, nên lớp LLM và lớp deterministic liên kết rất lỏng lẻo, gần như hai đồ thị tách rời. Dù có 8 triple REQUIRES về PDF export (7 đúng chiều, 1 đảo chiều), đồ thị thiếu hoàn toàn vế "không cần dependency": ontology có quan hệ mang nghĩa phủ định (IGNORES, INCOMPATIBLE_WITH) nhưng không có quan hệ diễn đạt "X không cần Y", nên câu "None. The PDF writer is built into Nexus" không có chỗ để biểu diễn.

## 6. GraphRAG

`textualize` ưu tiên các trang BM25 top-3 trước khi xếp theo số fact; không có bước này q11 chỉ lấy được 2/3 gold và q13 0/1. Câu trả lời sinh bằng Gemini.

- q11: trang nào lọt vào subgraph? So với top-6 của flat: subgraph 200 node / 493 cạnh, chạm cả 3 trang gold; context dùng `integrations-third-party-libraries`, `about-security`, `basics-architecture`, `features-pdf-export`, `graph-nexus`, `about-alpha-beta-features` (gold 3/3), trùng 4/6 trang với flat top-6 (cũng 3/3 gold). 14/14 triple PDF nằm trong 40 fact của context (PART_OF 21/40, REQUIRES 13). Đoạn văn gắn cho `features-pdf-export` là chunk Introduction, không phải chunk Dependencies chứa "None. The PDF writer is built into Nexus…" (BM25 12.51 so với 12.20). Câu trả lời `graph` và `hybrid`: "Yes, PDF export requires the third-party library PDFKit…" — không nêu mâu thuẫn.
- Bỏ hub cut-off thì sao (số node, chất lượng câu trả lời) — `HUB_DEGREE = 10⁹`, 23 câu có gold:

  | Thiết lập | Node TB | Cạnh TB | Context token TB | Page recall TB |
  |---|---:|---:|---:|---:|
  | `HUB_DEGREE = 40` | 251 | 667 | 2371 | 0.96 |
  | Không cắt hub | 458 | 1343 | 2357 | 0.96 |

**Nhận xét:** Cả hai giả thuyết ở mục 5 về khả năng chạm triple đều bị bác bỏ với q11: toàn bộ triple PDF đều vào context (vì ent:pdf export là seed), nhưng vế phủ định vẫn không tới được context. Vì vậy dù đạt đủ 3/3 trang gold, graph vẫn chỉ khẳng định một chiều. Nguyên nhân nằm ở cả tầng biểu diễn tri thức lẫn tầng chọn đoạn: ontology thiếu quan hệ "không cần phụ thuộc"; từ vựng câu hỏi lệch với nguyên văn nên cả cách chọn chunk đang dùng (đếm token trùng) lẫn BM25 đều chọn chunk Introduction; và hơn một nửa context là PART_OF có giá trị phân biệt thấp. Ở q11, flat, agentic và graph đều trượt; chỉ wiki phát hiện được mâu thuẫn. Bỏ cắt hub làm subgraph phình gần gấp đôi nhưng context và recall gần như không đổi (chặn bởi MAX_FACTS = 40, MAX_PAGES = 6 và ưu tiên trang seed), chỉ đổi danh sách trang ở 5 câu (q07, q14, q16, q18, q20); với ~0.1 s/câu, lợi ích của cut-off ở đây chỉ là lợi ích dự kiến khi đồ thị dày hơn (giả thuyết). Giới hạn: một lần chạy, mới phân tích sâu q11, và `textualize` lệch khỏi docstring ở chỗ ưu tiên trang seed.

## 7. Benchmark

25 câu × 6 hệ, một lượt chạy, 0 lỗi; generator = judge = `gemini-3.1-flash-lite`, giá 0.25 / 1.50 USD mỗi 1M token; chi phí judge không tính.

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 28% | 0% | 1.34 | 1.0 | 41 / 98 | 0.0002 | 0 |
| flat | 96% | 93% | 1.16 | 1.0 | 1051 / 72 | 0.0004 | 0 |
| agentic | 96% | 92% | 2.15 | 2.3 | 2076 / 135 | 0.0007 | 0 |
| wiki | 92% | 98% | 0.99 | 1.0 | 2320 / 69 | 0.0007 | 0 |
| graph | 84% | 96% | 0.99 | 1.0 | 2593 / 54 | 0.0007 | 0 |
| hybrid | 88% | 98% | 0.97 | 1.0 | 2638 / 57 | 0.0007 | 0 |

| Accuracy theo loại | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 0% | 75% | 75% | 100% | 75% | 75% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 33% | 100% | 100% | 83% | 83% | 83% |
| multi_hop (n=4) | 25% | 100% | 100% | 100% | 75% | 100% |
| single_hop (n=13) | 38% | 100% | 100% | 88% | 88% | 88% |
| unanswerable (n=2) | 0% | 100% | 100% | 100% | 100% | 100% |

Bootstrap 95% CI (1000 lần lấy mẫu lại 25 câu) của hiệu accuracy so với flat: agentic +0.0 [0, 0]; wiki −4.0 [−14, +6]; graph −12.0 [−22, −4]; hybrid −8.0 [−16, −2].

1. Hệ thống thắng ở từng loại câu, và vì sao: wiki thắng aggregation (q07) và conflict (q11); flat và agentic đạt 100% ở single_hop và cross_component; multi_hop hoà giữa flat, agentic, wiki và hybrid, graph 75% do q18 (0 điểm, recall 0); unanswerable mọi hệ có retrieval đều đạt. Trên nhóm bonus 8 câu (multi_hop, cross_component, conflict), flat 94%, hybrid 88%, graph 75% — không đạt ngưỡng +15. Graph và hybrid kém flat có ý nghĩa thống kê trên mẫu này, còn wiki − flat chưa tách biệt vì CI chứa 0. Lý do chính là flat đưa trực tiếp các đoạn sát câu hỏi nhất vào ngữ cảnh gọn, trong khi graph dễ bị loãng bởi các quan hệ yếu hoặc thiếu vế phủ định (q11).
2. Recall có giải thích được accuracy không? Không đủ. Wiki và hybrid có recall cao nhất (98%) nhưng accuracy (92%, 88%) thấp hơn flat (recall 93%, accuracy 96%); ngược lại q18 của graph có recall 0 và điểm 0. Ở q11, dù đạt đủ trang gold, câu trả lời vẫn chỉ khẳng định một chiều về PDFKit.
3. Điểm hoà vốn của wiki / graph: tính theo "tiết kiệm chi phí mỗi câu", wiki, graph và hybrid không bao giờ hoà vốn vì mỗi câu tốn hơn flat (0.0007 so với 0.0004 USD, ngữ cảnh dài gấp 2–2,4 lần). Quy chi phí index ra số câu flat: wiki ≈ 2 844 câu theo giá Claude (751 câu nếu tính theo giá Gemini, 0.28 USD), graph ≈ 269 câu.
4. Kiểm tra tay 5 câu: đồng ý với judge 4/6 (chấm 6 cặp: q09 · wiki, q11 · flat, q11 · wiki, q13 · graph, q18 · graph, q24 · closed_book). Hai cặp không đồng ý, cả hai do judge chấm cao hơn tôi: q11 · wiki (judge 1.0, tôi 0.5) — bỏ lỡ ý writer tích hợp sẵn trên trang PDF Export và gán vế còn lại cho trang core/security; q13 · graph (judge 0.5, tôi 0) — chỉ nêu được 1/5 ý. Không thấy dấu hiệu judge thiên vị câu dài (câu 1.0 điểm TB 32 từ, câu 0 điểm 53 từ, dù bị nhiễu vì closed_book vừa dài vừa sai); judge cùng model với mọi hệ nên thiên lệch có thể đẩy điểm tuyệt đối lên nhưng ít ảnh hưởng tới thứ hạng.

Giới hạn của kết quả: 25 câu, một lần chạy (conflict n=1, aggregation n=2); giá thật nhưng hai bảng giá (Gemini cho mục 5–7, Claude cho mục 3 và wiki); judge cùng model với generator; lối tắt ABSTAIN không đọc phần còn lại của câu trả lời. Lợi thế của wiki trên một số câu hỏi (như q11 hay q07) có thể một phần xuất phát từ việc chỉ mục được biên dịch bằng Claude Sonnet trước khi chuyển sang Gemini để trả lời ở benchmark—khác với các hệ chỉ dùng Gemini xuyên suốt—nên đây là yếu tố gây nhiễu đáng lưu ý cho kết luận so sánh ở mục 7 và mục 8. Song song đó, do flash-lite vừa sinh đáp án vừa làm judge (với 2/6 ca kiểm tra tay không đồng ý đều nghiêng về phía judge chấm cao hơn) và chất lượng trích triple của graph còn chịu ảnh hưởng từ model trích xuất (nhiều PART_OF nhạt, một số trong 56 node Library bị gán sai kiểu, vài triple đảo chiều) cũng như khác biệt model ở mục 3 (agentic dùng Claude với 2,8 lời gọi so với Gemini 2,3 lời gọi ở benchmark), accuracy tuyệt đối có thể bị thổi phồng nhẹ, trong khi thứ hạng giữa các hệ cùng dùng Gemini xuyên suốt, chi phí theo độ dài context (gấp 2–2,4 lần flat), thiếu vế phủ định ở q11 và tác động hạn chế của hub cut-off vẫn giữ được tính nhất quán.

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn flat RAG làm baseline mặc định (kết hợp quy trình kiểm soát mâu thuẫn tài liệu riêng biệt ở bước biên soạn/kiểm duyệt), vì trên 25 câu benchmark nó đồng hạng cao nhất với agentic (96%)—đặc biệt 94% trên nhóm câu hỏi khó/bonus—với ngữ cảnh gọn và chi phí thấp nhất trong các hệ có retrieval ($0.0004/câu), trong khi wiki, graph và hybrid không bao giờ hoà vốn so với flat."*

Flat vẫn thua wiki ở conflict và aggregation (q11, q07), và wiki đã phát hiện mâu thuẫn PDF ngay ở bước index, nên bước kiểm soát mâu thuẫn có thể dùng chính cơ chế lint của wiki. Chỉ nên cân nhắc graph hoặc hybrid sau khi đã bổ sung quan hệ phủ định, chuẩn hoá thực thể tốt hơn và kiểm chứng vượt flat ít nhất 15 điểm trên tập câu hỏi của sản phẩm.
