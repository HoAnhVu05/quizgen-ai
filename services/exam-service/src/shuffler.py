import copy
import random
from typing import Any, Dict, List, Optional, Tuple

OPTION_LABELS = ["A", "B", "C", "D", "E", "F", "G", "H"]
_NON_MCQ_TYPES = {"ESSAY", "SHORT_ANSWER", "TRUE_FALSE_GROUP", "MATCHING"}


def _section_bucket_key(q: Dict[str, Any]) -> Tuple[int, str]:
    raw_order = q.get("sectionOrder") if q.get("sectionOrder") is not None else q.get("section_order")
    order_num = int(raw_order) if isinstance(raw_order, (int, float)) else 999
    sec_id = str(q.get("sectionId") or q.get("section_id") or q.get("sectionTitle") or q.get("section_title") or "__default__").strip()
    return (order_num, sec_id)


def _group_section_items_for_shuffle(items: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
    """Gom cụm Bài đọc (`GROUP_PASSAGE` / cùng `passageData.passageId`) để không bị xé lẻ khi trộn."""
    clusters: List[List[Dict[str, Any]]] = []
    passage_map: Dict[str, List[Dict[str, Any]]] = {}
    for q in items:
        pdata = q.get("passageData") or q.get("passage_data")
        pid = ""
        if isinstance(pdata, dict):
            pid = str(pdata.get("passageId") or pdata.get("id") or pdata.get("title") or "").strip()
        q_type = str(q.get("questionType") or q.get("question_type") or "").upper()
        if pid and (q_type == "GROUP_PASSAGE" or pdata):
            if pid in passage_map:
                passage_map[pid].append(q)
            else:
                cluster = [q]
                passage_map[pid] = cluster
                clusters.append(cluster)
        else:
            clusters.append([q])
    return clusters


class ExamShuffler:
    """
    Fisher-Yates Shuffler (Đợt C3):
    - Giữ nguyên cấu trúc các Phần (`sectionOrder`/`sectionId`).
    - Không xé lẻ cụm Bài đọc (`GROUP_PASSAGE`).
    - Tính đúng đáp án cho cả 7 dạng câu hỏi (không gán cứng "A" cho Tự luận / Đúng-Sai / Trả lời ngắn / Ghép đôi).
    """

    @staticmethod
    def generate_variants(
        questions: List[Dict[str, Any]],
        exam_code_count: int = 4,
        base_exam_code: int = 101,
        shuffle_questions: bool = True,
        shuffle_options: bool = True,
        seed: Optional[int] = None,
    ) -> Dict[str, Any]:
        if not questions:
            raise ValueError("Danh sách câu hỏi không được rỗng.")

        variants = []
        rng = random.Random(seed) if seed is not None else random.Random()

        for i in range(exam_code_count):
            try:
                variant_code = str(int(base_exam_code) + i)
            except Exception:
                variant_code = f"{base_exam_code}_{i+1}"
            is_master_variant = i == 0

            # 1. Phân nhóm theo Phần và giữ thứ tự các Phần ổn định
            section_buckets: Dict[Tuple[int, str], List[Dict[str, Any]]] = {}
            bucket_order: List[Tuple[int, str]] = []
            for q in copy.deepcopy(questions):
                bkey = _section_bucket_key(q)
                if bkey not in section_buckets:
                    section_buckets[bkey] = []
                    bucket_order.append(bkey)
                section_buckets[bkey].append(q)
            bucket_order.sort(key=lambda pair: pair[0])

            variant_questions: List[Dict[str, Any]] = []
            for bkey in bucket_order:
                clusters = _group_section_items_for_shuffle(section_buckets[bkey])
                if shuffle_questions and not is_master_variant and len(clusters) > 1:
                    rng.shuffle(clusters)
                for cl in clusters:
                    variant_questions.extend(cl)

            # 2. Hoán vị phương án & ánh xạ đáp án theo từng dạng câu hỏi
            answer_key = []
            for q_idx, q in enumerate(variant_questions, 1):
                q_type = str(q.get("questionType") or q.get("question_type") or "SINGLE_CHOICE").upper()
                raw_options = q.get("options") or []
                correct_id = q.get("correctAnswerId") or q.get("correct_answer_id")
                raw_cids = q.get("correctAnswerIds") or q.get("correct_answer_ids") or []
                correct_ids_set = {str(x) for x in raw_cids if x}

                if q_type in _NON_MCQ_TYPES:
                    if q_type == "TRUE_FALSE_GROUP":
                        stmts = q.get("statements") or []
                        correct_label = ", ".join(
                            f"{s.get('label', chr(97 + idx))}:{'Đ' if s.get('isCorrect') else 'S'}"
                            for idx, s in enumerate(stmts)
                        )
                    elif q_type == "SHORT_ANSWER":
                        correct_label = str(q.get("shortAnswer") or q.get("short_answer") or "").strip()
                    elif q_type == "MATCHING":
                        pairs = q.get("matchingPairs") or q.get("matching_pairs") or []
                        if shuffle_options and not is_master_variant and len(pairs) > 1:
                            right_texts = [p.get("rightText") for p in pairs]
                            perm = list(range(len(pairs)))
                            rng.shuffle(perm)
                            for p_i, p in enumerate(pairs):
                                p["_origRightIdx"] = p_i
                            q["matchingPairs"] = [
                                {**p, "rightText": right_texts[perm[p_i]]}
                                for p_i, p in enumerate(pairs)
                            ]
                            inv = {perm[new_i]: new_i for new_i in range(len(perm))}
                            correct_label = ", ".join(
                                f"{orig_i + 1}-{OPTION_LABELS[inv[orig_i]] if inv[orig_i] < len(OPTION_LABELS) else inv[orig_i] + 1}"
                                for orig_i in range(len(perm))
                            )
                        else:
                            correct_label = ", ".join(
                                f"{p_i + 1}-{OPTION_LABELS[p_i] if p_i < len(OPTION_LABELS) else p_i + 1}"
                                for p_i in range(len(pairs))
                            )
                    else:
                        # ESSAY
                        correct_label = "Tự luận"
                    q["correctLabel"] = correct_label
                    answer_key.append({
                        "questionNumber": q_idx,
                        "questionId": q.get("id", f"q-{q_idx}"),
                        "questionType": q_type,
                        "correctOption": correct_label,
                        "correctAnswerId": correct_id if q_type not in _NON_MCQ_TYPES else None,
                        "explanation": q.get("explanation", ""),
                    })
                    continue

                # SINGLE_CHOICE / MULTIPLE_RESPONSE / GROUP_PASSAGE MCQ
                shuffled_options = copy.deepcopy(raw_options)
                if shuffle_options and not is_master_variant and len(shuffled_options) > 1:
                    rng.shuffle(shuffled_options)

                matched_labels: List[str] = []
                for opt_idx, opt in enumerate(shuffled_options):
                    assigned_label = OPTION_LABELS[opt_idx] if opt_idx < len(OPTION_LABELS) else str(opt_idx + 1)
                    opt["label"] = assigned_label
                    opt_id = str(opt.get("id") or "")
                    if q_type == "MULTIPLE_RESPONSE" and correct_ids_set:
                        is_corr = opt_id in correct_ids_set
                    elif correct_id:
                        is_corr = opt_id == str(correct_id) or opt_id.lower() == str(correct_id).lower()
                    else:
                        is_corr = bool(opt.get("isCorrect"))
                    opt["isCorrect"] = is_corr
                    if is_corr:
                        matched_labels.append(assigned_label)

                correct_label = ", ".join(matched_labels) if matched_labels else ""
                q["options"] = shuffled_options
                q["correctLabel"] = correct_label

                answer_key.append({
                    "questionNumber": q_idx,
                    "questionId": q.get("id", f"q-{q_idx}"),
                    "questionType": q_type,
                    "correctOption": correct_label,
                    "correctAnswerId": correct_id,
                    "explanation": q.get("explanation", ""),
                })

            variants.append({
                "examCode": variant_code,
                "questionCount": len(variant_questions),
                "questions": variant_questions,
                "answerKey": answer_key,
            })

        return {
            "totalVariants": len(variants),
            "variants": variants,
        }
