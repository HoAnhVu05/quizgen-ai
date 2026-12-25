# Báo Cáo Đợt 10 — Nâng Cấp Tầng Não & Bộ Lọc Router Quanta `v3.4-onnx-router-int8`

- **Ngày hoàn tất:** 2026-12-25
- **Mục tiêu:** Nâng cấp dứt điểm tầng định tuyến ONNX (`10.008` câu v3.4 trên GPU `GTX 1050 Ti`), xây Thang mở khóa 4 tầng theo xác suất (`router_escalation.py`), nén mô tả 23 tool (`-35.89%` ký tự/token), và nối Sổ Năng Lực `quantaCapabilityRegistry.json` (`45` capabilities A1) vào lớp RAG siêu nhẹ (`capability_recipe_rag.py`, pure stdlib, `< 200 KB` RAM).
- **Tuân thủ ranh giới:** Không chạm `src/components/admin/`, `AdminPortalScreen.tsx`, `student_portal`, `docs/quanta_evolution/latest_gate.json`; không bật/tắt cổng `3000`/`8000–8008`; không `git commit` / `git add .`; không dùng `unseen_wild_eval.jsonl` vào train/dev/tune; không gọi Gemini API.

---

## 1. Mốc 10A — Retrain ONNX INT8 `v3.4` (`10.008` câu) & Đối Chứng Thực Đo

- **Sao lưu an toàn:** `scratch/backup_dot10/train_gold_v33.jsonl` & `scratch/backup_dot10/quanta_router_v33/`.
- **Dữ liệu kiểm tra trùng lặp:**
  - `train_gold.jsonl`: `10.008` dòng hợp lệ JSON.
  - `holdout_test.jsonl`: giữ nguyên `710` dòng (`1` câu trùng chào hỏi ngắn `'cảm ơn em nhiều nha'`, `0` rò rỉ tác vụ).
  - `unseen_wild_eval.jsonl`: `300` dòng (`0` trùng lặp với `train_gold.jsonl`).
- **Artifacts mới (`services/rag-service/models/quanta_router/`):** `version = "v3.4-onnx-router-int8"`, `quanta_router_e5_int8.onnx = 112.67 MB` (`<= 125 MB`), `quanta_router_head.onnx = 0.63 MB`, `tokenizer.json = 16.29 MB`.
- **Nguồn số liệu:** [dot10_router_benchmark.json](file:///d:/HKDN/Quizgen%20AI/docs/quanta_evolution/dot10_router_benchmark.json) (đo độc lập trên CPU bằng `QuantaRouterEngine` qua `scripts/benchmark_quanta_router_v34.py`).

### A. So sánh tổng hợp TRƯỚC (`v3.3`) vs SAU (`v3.4`)

| Tập đánh giá | Chỉ số | TRƯỚC (`v3.3`) | SAU (`v3.4`) | Chênh lệch |
| --- | --- | ---: | ---: | ---: |
| `unseen_wild_eval` (`300`) | `mode_acc` | `79.00%` | **`98.00%`** | **`+19.00%`** |
| `unseen_wild_eval` (`300`) | `action_misclassified_rate` | `2.14%` | **`0.00%`** | **`-2.14%`** |
| `unseen_wild_eval` (`300`) | `domain_macro_f1` | `79.31%` | **`97.14%`** | **`+17.83%`** |
| `unseen_wild_eval` (`300`) | `domain_full_recall` | `74.00%` | **`94.00%`** | **`+20.00%`** |
| `unseen_wild_eval` (`300`) | `domain_exact` | `58.00%` | **`92.67%`** | **`+34.67%`** |
| `unseen_wild_eval` (`300`) | `tool_micro_recall` | `86.32%` | **`98.72%`** | **`+12.40%`** |
| `unseen_wild_eval` (`300`) | `tool_micro_f1` | `58.68%` | **`74.40%`** | **`+15.72%`** |
| `unseen_wild_eval` (`300`) | `tool_full_recall` | `78.78%` | **`97.55%`** | **`+18.77%`** |
| `unseen_wild_eval` (`300`) | `avg_tools` (trước 4 tầng) | `3.71` | **`3.16`** | `-0.55` |
| `unseen_wild_eval` (`300`) | CPU `p50` / `p95` (ms) | `8.89` / `31.63` | **`8.79`** / `31.86` | `p50 <= 15ms` |
| `holdout_test` (`710`) | `mode_acc` | `92.25%` | **`93.24%`** | **`+0.99%`** |
| `holdout_test` (`710`) | `action_misclassified_rate` | `2.79%` | `4.31%`\* | `+1.52%`\* |
| `holdout_test` (`710`) | `domain_macro_f1` | `83.59%` | **`84.01%`** | **`+0.42%`** |
| `holdout_test` (`710`) | `domain_full_recall` | `81.13%` | `78.45%` | `-2.68%` |
| `holdout_test` (`710`) | `domain_exact` | `70.42%` | **`72.39%`** | **`+1.97%`** |
| `holdout_test` (`710`) | `tool_micro_recall` | `94.86%` | `93.52%` | `-1.34%` |
| `holdout_test` (`710`) | `tool_micro_f1` | `65.72%` | **`71.24%`** | **`+5.52%`** |
| `holdout_test` (`710`) | `avg_tools` (trước 4 tầng) | `2.88` | **`2.48`** | `-0.40` |
| `holdout_test` (`710`) | CPU `p50` / `p95` (ms) | `7.49` / `24.63` | **`7.42`** / **`23.40`** | Đạt (`<=15/30ms`) |

*\*Chẩn đoán trung thực `holdout_test` (`v3.3` vs `v3.4` diff trên `394` câu `action_command`):* `v3.4` sửa đúng `5` lệnh bị `v3.3` bỏ lọt (`#50`, `#442`, `#550`, `#564`, `#654`). Trong `11` ca `action_command -> readonly_qa` mới xuất hiện, **`7/11`** là nhãn cũ sai/mơ hồ trong `holdout_test.jsonl` (ví dụ `#189 "...thì làm thế nào?"`, `#397 "Kiểm tra danh sách lời mời kết bạn đang chờ nhận của anh"`, `#70 "giáo trình khác đi"`, `#361 "xem thư viện chung"`, `#608 "Xem trước đề thi và đáp án"`), nơi `v3.4` phân loại trung thực hơn theo hợp đồng v3.3/v3.4. Không tinh chỉnh ngưỡng trên `holdout_test` hay `unseen_wild_eval`.

### B. Đủ 5 lát cắt `unseen_wild_eval` (`300` câu)

| Lát cắt | Số câu | `mode_acc` (`v3.3` → `v3.4`) | `domain_full_recall` (`v3.3` → `v3.4`) | `tool_full_recall` (`v3.3` → `v3.4`) | `avg_tools` (`v3.4`) |
| --- | ---: | :---: | :---: | :---: | ---: |
| `1_single_dom` | `60` | `100.0%` → **`100.0%`** | `91.67%` → **`100.0%`** | `96.67%` → **`100.0%`** | `2.57` |
| `2_multi_dom` | `70` | `95.71%` → **`100.0%`** | `31.43%` → **`91.43%`** | `51.43%` → **`97.14%`** | `5.27` |
| `3_short_cas` | `70` | `58.57%` → **`97.14%`** | `88.57%` → **`98.57%`** | `90.00%` → **`100.0%`** | `2.50` |
| `4_boundary` | `70` | `68.57%` → **`98.57%`** | `84.29%` → **`88.57%`** | `88.33%` → **`95.00%`** | `1.80` |
| `5_wild_noise` | `30` | `70.00%` → **`90.00%`** | `80.00%` → **`90.00%`** | `76.00%` → **`96.00%`** | `2.72` |

---

## 2. Mốc 10B — Thang Mở Khóa 4 Tầng Theo Xác Suất ONNX (`router_escalation.py`)

Đã nối trọn luồng xác suất `mode`, `modeProbs`, `domainProbs`, `toolProbs`, `router_version` từ `services/rag-service/src/quanta_router_engine.py` → `services/ai-service/src/copilot_router.py` (không cắt `expanded_doms[:3]` trước escalation) → `services/ai-service/src/quanta_v3/router_escalation.py` → `tools_catalog.py` (gồm cả gán nhãn `tier_3_full_23` khi `fallback_all`) → `planner_prompt.py` / `planner_tool_calling.py` / `orchestrator.py` (thêm `escalationTier` & `selectedToolCount`, **`0` dòng tăng thêm** ở `orchestrator.py`).

| Tập đánh giá | `tier_0_casual` | `tier_1_focused` | `tier_2_multi_domain` | `tier_3_full_23` | `avg_selected_tools` | `post_esc_tool_full_recall` | `post_esc_tool_micro_recall` |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `holdout_test` (`710`) | `72` (`10.14%`) | `517` (`72.82%`) | `93` (`13.10%`) | `28` (`3.94%`) | **`7.60`** | **`98.11%`** | **`98.25%`** |
| `unseen_wild_eval` (`300`) | `55` (`18.33%`) | `160` (`53.33%`) | `80` (`26.67%`) | `5` (`1.67%`) | **`7.69`** | **`98.78%`** | **`99.36%`** |

---

## 3. Mốc 10C — Nén Mô Tả 23 Tool (`tools_catalog.py`)

- **Tổng 23 `FunctionDeclaration`:** `54.144` → **`34.712` ký tự** (**`-35.89%`**, đạt ngưỡng `<= 35.000` ký tự!)
- **Ước lượng token (`chars / 3.5`):** `15.470` → **`9.918` token** (tiết kiệm **`5.552` token** ở chế độ Full-23; ở Tầng 1–2 trung bình `~7.6` tool chỉ tốn **`~3.300` token**).
- **Bảo toàn 100%:** đủ `23` tool, toàn bộ tên tham số, kiểu, `enum`, `required`, và ranh giới cặp công cụ dễ nhầm (`tests/contracts` `36/36 OK`, không sửa bất kỳ contract test nào).

| Tool tiêu biểu | TRƯỚC (chars) | SAU (chars) | Giảm |
| --- | ---: | ---: | ---: |
| `studyGroup.manage` | `7.269` | `4.238` | **`-41.7%`** |
| `exam.reviewAction` | `6.942` | `4.753` | `-31.5%` |
| `exam.generate` | `3.859` | `2.511` | `-34.9%` |
| `doc.manage` | `3.664` | `2.183` | **`-40.4%`** |
| `ui.openView` | `2.885` | `1.664` | **`-42.3%`** |
| `studyGroup.list` | `2.033` | `1.092` | **`-46.3%`** |
| `qgroup.chatManage` | `2.060` | `1.206` | **`-41.5%`** |
| `qgroup.findContacts` | `1.282` | `752` | **`-41.3%`** |
| `billing.read` | `1.735` | `1.038` | **`-40.2%`** |
| `doc.list` | `1.284` | `776` | **`-39.6%`** |
| `forum.managePost` | `2.623` | `1.662` | `-36.6%` |
| **Tổng 23 tool** | **`54.144`** | **`34.712`** | **`-35.89%`** |

---

## 4. Mốc 10D — Sổ Năng Lực RAG Siêu Nhẹ (`capability_recipe_rag.py`)

- Đã đóng gói `src/config/quantaCapabilityRegistry.json` vào `services/ai-service/Dockerfile` (`./config/quantaCapabilityRegistry.json`).
- **Xử lý lỗi thực tế phát hiện trong container:**
  1. `quizgen-ai-service` không cài `numpy` (`ModuleNotFoundError`) → đã thay bằng pure-stdlib `math.sqrt` + dot-product (`0` dependency mới, tôn trọng `requirements.lock --require-hashes`).
  2. `Path(__file__).resolve().parents[4]` gây `IndexError` tại `/app/src/quanta_v3/capability_recipe_rag.py` → đã thêm guard `len(parents) > 4` / `> 3`.
- **Kiểm chứng sống trong container `quizgen-ai-service`:**
  - `LOADED_IN_CONTAINER: 45` (cache theo `mtime`, vector RAM tùy chọn ~69 KB `< 150 KB`, fallback lexical mượt).
  - `STUDENT_RBAC: []` (khóa RBAC cứng cho `student`).
  - Mẫu top-3 cho `"cấu hình Blueprint Bloom sinh đề thi PDF"` (`BLOCK_LEN: 828 <= 850` chars): `cap-exam-generate`, `cap-exam-review`, `cap-exam-bank` (mỗi recipe tối đa `6` `data-testid` tiêu biểu).
- **Tích hợp 2 điểm:** `planner_prompt.py` (`383` dòng) chèn `CAPABILITY_RECIPES` cạnh `UI_CANDIDATES`, và `capability_discovery.py` trả thêm trường `"recipes"` trong `capabilities.discover`.

---

## 5. Mốc 10E — Kiểm Chứng Sống Docker, `docker stats` & Toàn Bộ Cổng Kiểm

### A. Kiểm chứng E2E sống trong Docker (`12/12 healthy`)
- **`quizgen-rag-service` `/router/predict`:** `{"status": "success", "version": "v3.4-onnx-router-int8", "mode": "action_command", "modeProbs": {"casual": 0.02262, "readonly_qa": 0.01509, "action_command": 0.9623}, "domains": ["review_bank_export", "study_groups"], "predictedTools": ["exam.export", "exam.list", "studyGroup.manage", "studyGroup.list"], "latencyMs": 63.2}` (`domainProbs: 7`, `toolProbs: 23`).
- **`quizgen-ai-service` `route_intent` + `select_planner_tools`:** `{"route_mode": "onnx_router_int8", "router_version": "v3.4-onnx-router-int8", "mode": "action_command", "domains": ["review_bank_export", "study_groups"], "escalationTier": "tier_2_multi_domain", "selectedToolCount": 10}` (`doc.list`, `doc.searchRag`, `exam.export`, `exam.list`, `exam.reviewAction`, `qgroup.findContacts`, `qgroup.sendMessage`, `studyGroup.list`, `studyGroup.manage`, `ui.openView`).
- **`docker stats --no-stream`:**
  - `quizgen-rag-service`: **`1.222 GiB / 1.5 GiB`** (`81.49%` RAM, `31` PIDs)
  - `quizgen-ai-service`: **`179 MiB / 768 MiB`** (`23.31%` RAM, `6` PIDs)

### B. Toàn bộ cổng kiểm cuối cùng (tất cả EXIT 0)

| Cổng kiểm | Kết quả |
| --- | --- |
| `npm run check:ui-map` (`--strict-all`) | **EXIT 0** (`135` zones, `2.008` elements, `0` lỗi/cảnh báo) |
| `check_capability_coverage.cjs --scope=lecturer --strict` | **EXIT 0** (`4/4 [CLOSED]`, `1.192/1.203`, `11` ngoại lệ đã duyệt, `0` chưa duyệt) |
| `npx tsc --noEmit` | **EXIT 0** (`0` lỗi) |
| `npm test` (Vitest) | **EXIT 0** (`23/23` files, `148/148` tests PASS) |
| `tests/contracts` (`test_*.py`) | **EXIT 0** (`36/36` tests OK) |
| `tests/backend` (`test_quanta_dot*.py`, gồm `11/11` Dot 10) | **EXIT 0** (`39/39` tests OK) |
| `tests/backend/test_quanta_router_pipeline_v33.py` | **EXIT 0** (`7/7` tests OK — đã cập nhật assert `study_groups` sau khi xóa file mồ côi) |
| `py_compile` (`13` file Python) | **EXIT 0** |
| `docker ps` | **EXIT 0** (`12/12` containers `healthy`) |

### C. Số dòng 9 file lõi `quanta_v3` & module mới (tất cả đạt ngưỡng)

| File | Số dòng | Ngưỡng |
| --- | ---: | ---: |
| `services/ai-service/src/quanta_v3/orchestrator.py` | **`397`** | `< 400` |
| `services/ai-service/src/quanta_v3/plan_executor.py` | **`396`** | `< 400` |
| `services/ai-service/src/quanta_v3/react_readonly.py` | **`396`** | `< 400` |
| `services/ai-service/src/quanta_v3/planner_tool_calling.py` | **`392`** | `< 400` |
| `services/ai-service/src/quanta_v3/planner_prompt.py` | **`383`** | `< 400` |
| `services/ai-service/src/quanta_v3/flow_session_store.py` | **`367`** | `< 400` |
| `services/ai-service/src/quanta_v3/plan_healer.py` | **`348`** | `< 400` |
| `services/ai-service/src/quanta_v3/phase3_narrator.py` | **`252`** | `< 400` |
| `services/ai-service/src/quanta_v3/v3_command_normalizer.py` | **`220`** | `< 400` |
| `services/ai-service/src/quanta_v3/router_escalation.py` (mới) | **`196`** | `< 250` |
| `services/ai-service/src/quanta_v3/capability_recipe_rag.py` (mới) | **`224`** | `< 250` |
| `scripts/benchmark_quanta_router_v34.py` (mới) | **`218`** | `< 250` |
| `tests/backend/test_quanta_dot10_router_escalation_and_recipes.py` (mới) | **`250`** | `< 350` |

**DỪNG CHỜ ANH KIỂM CHỨNG** *(chưa `git commit`, chưa đốt Gemini API).*

> **Vá nhanh Đợt 10 (2026-12-25):** Đã bổ sung header `X-Internal-Gateway-Secret` vào `_call_rag_embed(...)` và đổi mặc định `use_embed=False` trong `capability_recipe_rag.py` (`228`L), truyền rõ `use_embed=False` ở `planner_prompt.py` (`383`L) để tránh block FastAPI event loop, và bọc `await asyncio.to_thread(..., use_embed=True)` ở `capability_discovery.py`.
> Đã thêm 2 unit test tại `tests/backend/test_quanta_dot10_router_escalation_and_recipes.py` (`13/13 OK`), xác nhận `tests/contracts` (`36/36 OK`), `test_quanta_dot*.py` (`41/41 OK`), rebuild `quizgen-ai-service` (`12/12 healthy`).
