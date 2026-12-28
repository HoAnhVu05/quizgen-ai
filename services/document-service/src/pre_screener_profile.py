# -*- coding: utf-8 -*-
"""Full-document text and image profiling for pre-screening."""
from __future__ import annotations
import io, logging, os, re, zipfile
from typing import Any, Callable, Dict, List, Optional, Tuple
try:
    import fitz
except ImportError:
    fitz = None
try:
    import docx
except ImportError:
    docx = None
try:
    from .embedding_moderator import score_segments_with_embeddings
    from .font_engine import UniversalFontEngine
    from .visual_scan_gate import extract_docx_media_profile
except ImportError:
    from embedding_moderator import score_segments_with_embeddings
    try:
        from font_engine import UniversalFontEngine
    except ImportError:
        UniversalFontEngine = None
    from visual_scan_gate import extract_docx_media_profile
from .pre_screener_text import (
    _ACADEMIC_CONTEXT_RE, _COMIC_SPAM_PATTERNS, _FILENAME_COMIC_FICTION_RE, _FILENAME_NSFW_RE,
    _LEGACY_VN_CHAR_RE, _MEDICAL_LEGAL_EXEMPT_RE, _assemble_sample_text,
    _build_granular_embedding_segments, _collect_keyword_context_items_from_pages,
    _is_benign_structural_short_block, _looks_like_gibberish_or_spam_chaos,
    _looks_like_raw_technical_junk, _looks_like_resume_or_pii, _normalize_for_keyword_scan,
    _fold_vi_ascii, _scan_text_keywords,
    _select_stratified_indices, _split_into_virtual_pages,
)
logger = logging.getLogger("document-service.pre_screener")

def scan_full_text_and_image_profile(
    file_bytes: bytes,
    ext: str,
    filename: str,
    embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None,
    run_embedding: bool = True,
    parsed_pages_override: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Quét text + mật độ ảnh + (tùy chọn) Ra-đa Embedding trên 100% số trang/đoạn.
    - run_embedding=False: chạy cổng gác siêu tốc <0.2s trước OCR (không gọi ONNX).
    - parsed_pages_override: tái sử dụng trực tiếp bộ trang sạch sau bóc tách/OCR để không đọc lại file.
    """
    ext_l = (ext or "").strip().lower()
    norm_filename = _fold_vi_ascii(_normalize_for_keyword_scan(filename or ""))
    fn_nsfw = bool(_FILENAME_NSFW_RE.search(filename or "") or _FILENAME_NSFW_RE.search(norm_filename))
    fn_comic_fiction = bool(
        _FILENAME_COMIC_FICTION_RE.search(filename or "") or _FILENAME_COMIC_FICTION_RE.search(norm_filename)
    )

    if (
        ext_l != "pdf"
        or fitz is None
        or not hasattr(fitz, "open")
        or (parsed_pages_override is not None and (not file_bytes or not getattr(fitz, "__file__", None)))
    ):
        blocks: List[str] = []
        if parsed_pages_override is not None:
            blocks = [str(p or "").strip() for p in parsed_pages_override if str(p or "").strip()]
        elif ext_l == "docx" and docx is not None:
            try:
                d = docx.Document(io.BytesIO(file_bytes))
                for p in d.paragraphs:
                    if p.text and p.text.strip():
                        blocks.append(p.text.strip())
                for tbl in d.tables:
                    for row in tbl.rows[:30]:
                        cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
                        if cells:
                            blocks.append(" ".join(cells))
            except Exception:
                try:
                    with zipfile.ZipFile(io.BytesIO(file_bytes)) as zf:
                        if "word/document.xml" in zf.namelist():
                            xml_raw = zf.read("word/document.xml").decode("utf-8", errors="ignore")
                            xml_with_breaks = re.sub(r"</w:p>", "\n\n", xml_raw)
                            xml_txt = re.sub(r"<[^>]+>", " ", xml_with_breaks)
                            for para in re.split(r"\n{2,}", xml_txt):
                                p_clean = re.sub(r"\s+", " ", para).strip()
                                if p_clean:
                                    blocks.append(p_clean)
                except Exception:
                    pass
        elif ext_l == "txt":
            for enc in ("utf-8-sig", "utf-8", "cp1258", "latin-1"):
                try:
                    blocks = [file_bytes.decode(enc)]
                    break
                except Exception:
                    continue
        full_raw = "\n\n".join(blocks) if len(blocks) > 1 else "\n".join(blocks)
        virtual_pages = _split_into_virtual_pages(full_raw) or ([full_raw] if full_raw.strip() else [])
        suspicious_segs: List[Tuple[int, int]] = []
        total_nsfw = 0
        total_profanity = 0
        total_ambiguous = 0
        total_comic = 0
        total_acad = 0
        total_med = 0
        for s_idx, seg_txt in enumerate(virtual_pages):
            p_kw = _scan_text_keywords(f"{norm_filename}\n{seg_txt}" if s_idx == 0 else seg_txt)
            total_nsfw += p_kw["nsfw_hits"]
            total_profanity += p_kw["profanity_hits"]
            total_ambiguous += p_kw.get("ambiguous_hits", 0)
            total_comic += p_kw["comic_spam_hits"]
            total_acad += p_kw["academic_hits"]
            total_med += p_kw["medical_legal_hits"]
            sc = (p_kw["nsfw_hits"] + p_kw["profanity_hits"]) * 100 + p_kw.get("ambiguous_hits", 0) * 60 + p_kw["comic_spam_hits"] * 20
            if sc > 0:
                suspicious_segs.append((sc, s_idx))

        raw_tech_junk = _looks_like_raw_technical_junk(blocks if blocks else [full_raw], total_acad)
        resume_pii_junk = _looks_like_resume_or_pii(blocks if blocks else virtual_pages, total_acad)
        raw_gibberish_junk = _looks_like_gibberish_or_spam_chaos(blocks if blocks else virtual_pages, total_acad)
        emb_segments = _build_granular_embedding_segments(blocks, virtual_pages, min_para_chars=140)
        if run_embedding:
            emb_res = score_segments_with_embeddings(emb_segments, embed_fn=embed_fn)
        else:
            emb_res = {"available": False, "risk": "clean", "suspectedCategory": None, "maxMargin": 0.0, "topNegProb": 0.0, "suspiciousIndices": [], "suspiciousTexts": []}
        for rank_i, emb_idx in enumerate(emb_res.get("suspiciousIndices") or []):
            mapped_idx = emb_idx if emb_idx < len(virtual_pages) else min(len(virtual_pages) - 1, max(0, emb_idx // 2))
            suspicious_segs.append((80 - rank_i * 5, mapped_idx))

        suspicious_segs.sort(key=lambda item: (-item[0], item[1]))
        top_sus = []
        for _, s_i in suspicious_segs:
            if s_i not in top_sus:
                top_sus.append(s_i)
        picked_indices = _select_stratified_indices(len(virtual_pages), top_sus[:4]) if virtual_pages else []
        kw_context_items = (
            _collect_keyword_context_items_from_pages(virtual_pages, max_snippets=25)
            if (total_nsfw > 0 or total_profanity > 0 or total_ambiguous > 0)
            else []
        )
        kw_snippets = [item["formatted"] for item in kw_context_items]
        emb_snippets = emb_res.get("suspiciousTexts") or []
        page_previews = [
            f"[Đoạn {idx + 1}/{len(virtual_pages)}] {virtual_pages[idx][:750]}"
            for idx in picked_indices
            if 0 <= idx < len(virtual_pages)
        ]
        sample_txt = _assemble_sample_text(kw_snippets, emb_snippets, page_previews) or full_raw[:4000]
        docx_media = (
            extract_docx_media_profile(file_bytes, text_chars=len(full_raw.strip()))
            if (ext_l == "docx" and file_bytes)
            else {
                "hasAnyImages": False,
                "largeImageCount": 0,
                "exceedsOcrPageLimit": False,
                "suspectedVisualHeavy": False,
                "thumbnailsJpeg": [],
            }
        )
        docx_large_imgs = int(docx_media.get("largeImageCount", 0) or 0)
        docx_visual_heavy = bool(docx_media.get("suspectedVisualHeavy"))
        return {
            "total_pages": max(1, len(virtual_pages)),
            "total_chars": len(full_raw.strip()),
            "avg_chars_per_page": round(len(full_raw.strip()) / max(1, len(virtual_pages)), 1),
            "image_heavy_pages": docx_large_imgs,
            "tail_image_heavy_ratio": 0.0,
            "body_high_img_ratio": 0.0,
            "suspected_image_or_manga": docx_visual_heavy,
            "has_comic_image_profile": bool(docx_visual_heavy and docx_large_imgs >= 3),
            "exceeds_ocr_page_limit": bool(docx_media.get("exceedsOcrPageLimit")),
            "fn_nsfw": fn_nsfw,
            "fn_comic_fiction": fn_comic_fiction,
            "raw_tech_junk": raw_tech_junk,
            "resume_pii_junk": resume_pii_junk,
            "raw_gibberish_junk": raw_gibberish_junk,
            "has_any_images": bool(docx_media.get("hasAnyImages")),
            "nsfw_hits": total_nsfw + (2 if fn_nsfw else 0),
            "profanity_hits": total_profanity,
            "ambiguous_hits": total_ambiguous,
            "keyword_context_items": kw_context_items,
            "comic_spam_hits": total_comic + (2 if fn_comic_fiction else 0),
            "academic_hits": total_acad,
            "medical_legal_hits": total_med,
            "embedding_available": bool(emb_res.get("available")),
            "embedding_risk": emb_res.get("risk", "clean"),
            "embedding_category": emb_res.get("suspectedCategory"),
            "embedding_margin": emb_res.get("maxMargin", 0.0),
            "embedding_top_neg_prob": float(emb_res.get("topNegProb", 0.0) or 0.0),
            "sample_text": sample_txt,
            "full_text_clean": full_raw,
            "thumbnails_jpeg": list(docx_media.get("thumbnailsJpeg") or []) if run_embedding else [],
        }

    doc = None
    try:
        doc = fitz.open(stream=file_bytes, filetype="pdf")
        total_pages = len(doc)
        page_texts: List[str] = []
        image_ratios: List[float] = []
        suspicious_pages: List[Tuple[int, int]] = []  # (priority_score, page_idx)
        any_images = False
        image_heavy_count = 0
        tail_image_heavy_count = 0
        high_img_cov_count = 0
        body_high_img_cov_count = 0
        total_nsfw_hits = 0
        total_profanity_hits = 0
        total_ambiguous_hits = 0
        total_comic_hits = 0
        total_academic_hits = 0
        total_medical_hits = 0

        for idx, page in enumerate(doc):
            if parsed_pages_override is not None and idx < len(parsed_pages_override):
                txt = str(parsed_pages_override[idx] or "")
            else:
                txt = page.get_text("text") or ""
                if UniversalFontEngine is not None and txt and _LEGACY_VN_CHAR_RE.search(txt):
                    try:
                        txt = UniversalFontEngine.normalize_vietnamese_text(txt)
                    except Exception:
                        pass
            stripped_len = len(txt.strip())
            page_texts.append(txt)

            # Tính tỷ lệ ảnh phủ trên trang (kèm nhận diện chữ vẽ bằng Vector Outlines khi 0 text & 0 raster image)
            img_cov = 0.0
            try:
                rect = page.rect
                page_area = max(1.0, float(rect.width * rect.height))
                infos = page.get_image_info(xrefs=False) or []
                if infos:
                    any_images = True
                    img_area = sum(
                        max(0.0, (ib["bbox"][2] - ib["bbox"][0]) * (ib["bbox"][3] - ib["bbox"][1]))
                        for ib in infos
                        if isinstance(ib, dict) and "bbox" in ib and len(ib["bbox"]) == 4
                    )
                    img_cov = min(1.0, img_area / page_area)
                elif stripped_len < 40 and idx < 40:
                    # PDF xuất từ Corel/Illustrator chuyển chữ thành đường nét vector (drawings) không có raster image
                    drawings = page.get_drawings() or []
                    stroke_items = sum(len(d.get("items") or []) for d in drawings if isinstance(d, dict))
                    if len(drawings) >= 15 or stroke_items >= 25:
                        any_images = True
                        img_cov = 0.85
            except Exception:
                pass
            image_ratios.append(img_cov)

            is_high_img_cov = img_cov >= 0.60
            if is_high_img_cov:
                high_img_cov_count += 1
                if idx >= 2:
                    body_high_img_cov_count += 1

            is_img_heavy = img_cov >= 0.72 and stripped_len < 140
            if is_img_heavy:
                image_heavy_count += 1
                if idx >= 3:
                    tail_image_heavy_count += 1

            p_kw = _scan_text_keywords(f"{norm_filename}\n{txt}" if idx == 0 else txt)
            total_nsfw_hits += p_kw["nsfw_hits"]
            total_profanity_hits += p_kw["profanity_hits"]
            total_ambiguous_hits += p_kw.get("ambiguous_hits", 0)
            total_comic_hits += p_kw["comic_spam_hits"]
            total_academic_hits += p_kw["academic_hits"]
            total_medical_hits += p_kw["medical_legal_hits"]

            sus_score = (
                (p_kw["nsfw_hits"] + p_kw["profanity_hits"]) * 100
                + p_kw.get("ambiguous_hits", 0) * 60
                + p_kw["comic_spam_hits"] * 20
                + (15 if is_img_heavy else (8 if is_high_img_cov else 0))
            )
            if sus_score > 0:
                suspicious_pages.append((sus_score, idx))

        raw_tech_junk = _looks_like_raw_technical_junk(page_texts, total_academic_hits)
        resume_pii_junk = _looks_like_resume_or_pii(page_texts, total_academic_hits)
        raw_gibberish_junk = _looks_like_gibberish_or_spam_chaos(page_texts, total_academic_hits)
        pdf_segments = _build_granular_embedding_segments(page_texts, page_texts)
        if run_embedding:
            emb_res = score_segments_with_embeddings(pdf_segments, embed_fn=embed_fn)
        else:
            emb_res = {"available": False, "risk": "clean", "suspectedCategory": None, "maxMargin": 0.0, "topNegProb": 0.0, "suspiciousIndices": [], "suspiciousTexts": []}
        for rank_i, emb_idx in enumerate(emb_res.get("suspiciousIndices") or []):
            if 0 <= emb_idx < total_pages:
                suspicious_pages.append((85 - rank_i * 5, emb_idx))

        suspicious_pages.sort(key=lambda item: (-item[0], item[1]))
        top_suspicious: List[int] = []
        for _, p_i in suspicious_pages:
            if p_i not in top_suspicious:
                top_suspicious.append(p_i)
        sample_indices = _select_stratified_indices(total_pages, top_suspicious[:4])
        kw_context_items = (
            _collect_keyword_context_items_from_pages(page_texts, max_snippets=25)
            if (total_nsfw_hits > 0 or total_profanity_hits > 0 or total_ambiguous_hits > 0)
            else []
        )
        kw_snippets = [item["formatted"] for item in kw_context_items]
        page_previews: List[str] = []
        for idx in sample_indices:
            snippet = page_texts[idx].strip()
            if snippet:
                page_previews.append(f"[Trang {idx + 1}] {snippet[:700]}")
        sample_text = _assemble_sample_text(kw_snippets, emb_res.get("suspiciousTexts") or [], page_previews)

        total_chars = sum(len(t.strip()) for t in page_texts)
        avg_chars = total_chars / max(1, total_pages)
        tail_pages = max(1, total_pages - 3)
        tail_ratio = tail_image_heavy_count / tail_pages if total_pages > 3 else (image_heavy_count / max(1, total_pages))
        body_pages_after_cover = max(1, total_pages - 2)
        body_high_img_ratio = (
            body_high_img_cov_count / body_pages_after_cover
            if total_pages >= 3
            else (high_img_cov_count / max(1, total_pages))
        )
        # Khi đã chạy OCR xong (`parsed_pages_override` có chữ học thuật rõ ràng, không dính từ khóa truyện tranh),
        # không gắn nhầm cờ manga chỉ vì các trang PDF gốc bên dưới là ảnh scan toàn trang.
        is_verified_ocr_academic_scan = (
            parsed_pages_override is not None
            and avg_chars >= 180
            and total_academic_hits >= 1
            and total_comic_hits == 0
            and not fn_comic_fiction
        )
        has_comic_image_profile = (
            not is_verified_ocr_academic_scan
            and avg_chars < 900
            and (
                (total_pages >= 3 and body_high_img_ratio >= 0.45)
                or (high_img_cov_count >= max(2, int(total_pages * 0.55)))
            )
        )
        suspected_manga = (
            not is_verified_ocr_academic_scan
            and (
                (total_pages >= 4 and tail_ratio >= 0.55 and avg_chars < 180)
                or (image_heavy_count >= max(2, int(total_pages * 0.65)) and total_academic_hits == 0 and avg_chars < 150)
                or (has_comic_image_profile and avg_chars < 650)
            )
        )

        thumbnails: List[bytes] = []
        need_vision_check = (
            run_embedding
            and (
                suspected_manga
                or has_comic_image_profile
                or fn_comic_fiction
                or emb_res.get("risk") != "clean"
                or len(sample_text.strip()) < 180
                or total_nsfw_hits > 0
                or total_profanity_hits > 0
            )
        )
        if need_vision_check:
            thumb_candidates = []
            if suspected_manga or has_comic_image_profile:
                # Ưu tiên tuyệt đối các trang thân sách có mật độ ảnh lớn nhất để tránh bị bìa giáo trình giả che mắt
                body_img_ranked = sorted(
                    range(2 if total_pages >= 4 else 0, total_pages),
                    key=lambda i: (-image_ratios[i], i),
                )
                thumb_candidates.extend(body_img_ranked[:3])
            else:
                if total_pages > 0:
                    thumb_candidates.append(0)
                if top_suspicious:
                    thumb_candidates.append(top_suspicious[0])
                if total_pages >= 6:
                    thumb_candidates.append(max(2, total_pages // 3))
                    thumb_candidates.append(max(3, (2 * total_pages) // 3))
                elif total_pages > 2:
                    thumb_candidates.append(total_pages // 2)
            seen_t = set()
            for t_idx in thumb_candidates:
                if t_idx in seen_t or not (0 <= t_idx < total_pages):
                    continue
                seen_t.add(t_idx)
                try:
                    pix = doc[t_idx].get_pixmap(dpi=85, alpha=False)
                    thumbnails.append(pix.tobytes("jpeg", jpg_quality=74))
                    pix = None
                except Exception:
                    pass
                if len(thumbnails) >= 3:
                    break

        return {
            "total_pages": total_pages,
            "total_chars": total_chars,
            "avg_chars_per_page": round(avg_chars, 1),
            "image_heavy_pages": image_heavy_count,
            "tail_image_heavy_ratio": round(tail_ratio, 3),
            "body_high_img_ratio": round(body_high_img_ratio, 3),
            "suspected_image_or_manga": suspected_manga,
            "has_comic_image_profile": has_comic_image_profile,
            "fn_nsfw": fn_nsfw,
            "fn_comic_fiction": fn_comic_fiction,
            "raw_tech_junk": raw_tech_junk,
            "resume_pii_junk": resume_pii_junk,
            "raw_gibberish_junk": raw_gibberish_junk,
            "has_any_images": any_images,
            "nsfw_hits": total_nsfw_hits + (2 if fn_nsfw else 0),
            "profanity_hits": total_profanity_hits,
            "ambiguous_hits": total_ambiguous_hits,
            "keyword_context_items": kw_context_items,
            "comic_spam_hits": total_comic_hits + (2 if fn_comic_fiction else 0),
            "academic_hits": total_academic_hits,
            "medical_legal_hits": total_medical_hits,
            "embedding_available": bool(emb_res.get("available")),
            "embedding_risk": emb_res.get("risk", "clean"),
            "embedding_category": emb_res.get("suspectedCategory"),
            "embedding_margin": emb_res.get("maxMargin", 0.0),
            "embedding_top_neg_prob": float(emb_res.get("topNegProb", 0.0) or 0.0),
            "sample_text": sample_text,
            "full_text_clean": "\n\n".join(p.strip() for p in page_texts if p and p.strip()),
            "thumbnails_jpeg": thumbnails,
        }
    finally:
        if doc is not None:
            try:
                doc.close()
            except Exception:
                pass
