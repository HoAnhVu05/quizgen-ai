# -*- coding: utf-8 -*-
"""
Embedding Contrastive Moderator (Ra-đa Ngữ nghĩa 0 đồng cho Pre-Screener & Post-OCR Gate).

Dùng chung ONNX `multilingual-e5-small` của `rag-service` qua `POST /embed` (tốn 0 MB RAM thêm):
- Quét theo TỪNG TRANG / TỪNG ĐOẠN (vì E5 giới hạn 512 tokens và chống kẹp 2-3 trang 18+ ở giữa sách).
- Đối chiếu tương phản giữa cụm mẫu Học liệu chuẩn (bao gồm ca biên Y khoa/Giải phẫu/Luật/Văn học)
  với 7 nhóm tài liệu không liên quan / 18+ / truyện tranh / tiểu thuyết / rác / PII.
- Chỉ điểm đúng top trang có độ lệch âm cao nhất cho Gemini Vision/LLM phán quyết & làm chốt dự phòng khi AI bận.
"""

from __future__ import annotations

import json
import logging
import math
import os
import re
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

try:
    import httpx
except ImportError:  # pragma: no cover
    httpx = None

logger = logging.getLogger("document-service.embedding_moderator")

RAG_SERVICE_URL = os.getenv("RAG_SERVICE_URL", "http://127.0.0.1:8003").rstrip("/")
if "rag-service" in RAG_SERVICE_URL and not os.path.exists("/.dockerenv"):
    RAG_SERVICE_URL = "http://127.0.0.1:8003"
EMBED_BATCH_LIMIT = 128

ACADEMIC_PROTOTYPES: List[str] = [
    "Giáo trình đại học trình bày định nghĩa, định lý, chứng minh toán học, giới hạn, vi phân, tích phân, xác suất thống kê và bài tập vận dụng.",
    "Bài giảng khoa học kỹ thuật, lý thuyết điều khiển tuyến tính, cơ học, nhiệt động lực học, hóa học hữu cơ, sinh học phân tử và phương pháp thực nghiệm.",
    "Giáo trình công nghệ thông tin, hệ điều hành, cấu trúc dữ liệu giải thuật, cơ sở dữ liệu, lập trình Python/C++, độ phức tạp thuật toán và mạng máy tính.",
    "Giáo trình kinh tế học vi mô và vĩ mô: quy luật cung cầu, độ co giãn giá, cân bằng thị trường cạnh tranh, tài chính doanh nghiệp, nguyên lý kế toán và quản trị nhà hàng khách sạn du lịch.",
    "Đề cương chi tiết học phần, chuẩn đầu ra, đề thi kết thúc học phần và ngân hàng câu hỏi trắc nghiệm phân hóa theo thang Bloom kèm đáp án.",
    "Giáo trình y khoa và giải phẫu sinh lý học người: mô tả khách quan cơ quan sinh dục, tinh hoàn, buồng trứng, hormone nội tiết, chu kỳ kinh nguyệt, bệnh học lâm sàng và phác đồ Bộ Y tế.",
    "Giáo trình luật học đại học: luật hình sự, luật dân sự, luật hợp đồng thương mại quốc tế (CISG), luật doanh nghiệp, luật sở hữu trí tuệ (Fair Use), tội phạm học và chế tài pháp lý.",
    "Giáo trình tâm lý học và xã hội học: tâm lý học phát triển, lý thuyết tình yêu trong tâm lý học xã hội, định kiến giới, cộng đồng LGBT và khung pháp lý bình đẳng giới.",
    "Bài giảng văn học, lịch sử, triết học Mác-Lênin: phân tích giá trị hiện thực, nhân đạo, ẩn dụ nghệ thuật trong thơ văn trung đại hiện đại và tiến trình lịch sử.",
    "Bách khoa toàn thư và tài liệu tham khảo học thuật Việt Nam: tiểu sử danh nhân văn hóa, nhà thơ trung đại, triều đại Lý Trần Lê, địa danh kinh đô lịch sử, di sản văn hóa và lịch sử âm nhạc dân tộc.",
    "University lecture notes and academic textbook chapter covering computer science, thermodynamics, macroeconomics, endocrinology, criminal law statutes, corporate law, theorems and exercises.",
    "Academic encyclopedia and scholarly reference article in English, French, German, Russian, Japanese, Chinese, or Korean covering history, physics, biology, chemistry, linguistics, economics, geography, philosophy, and computer science.",
    "Lời nói đầu giáo trình đại học, mục lục chương trình học, thông tin bản quyền xuất bản sách học thuật Creative Commons, mục tiêu môn học và danh mục tài liệu tham khảo.",
    "Academic foreign language textbook lesson and grammar exercises in Japanese, Chinese, Korean, French, German, or Russian (文法, 语法, 문법, Грамматика, Grammatik, Exercices).",
    "Giáo trình công nghệ thực phẩm, dinh dưỡng học và địa lý du lịch: quy trình chế biến nhiệt, kiểm soát vi sinh an toàn thực phẩm HACCP và phát triển du lịch sinh thái vùng.",
]

NEGATIVE_CATEGORY_PROTOTYPES: Dict[str, List[str]] = {
    "nsfw_explicit": [
        "Truyện 18+ miêu tả hai cơ thể trần trụi quấn lấy nhau trên giường, bàn tay vuốt ve thân thể gợi cảm, làn áo rơi xuống sàn và rên rỉ khoái cảm xác thịt.",
        "Truyện tình dục đồng tính hoặc dị tính kể chuyện lần đầu chạm vào nhau trong nhà nghỉ khách sạn, đè lên sofa cởi áo kích thích hơi thở gấp gáp không dừng lại.",
        "Explicit adult erotica prose depicting bare bodies on bed sheets, hands sliding under shirts, kissing collarbone and spine, gasping and moaning in ecstasy.",
        "Dominant and submissive BDSM kink roleplay chat: devoted plaything, AI mistress, humiliation, degradation, bondage, sexual obedience, and erotic fantasy roleplay.",
        "Explicit sexual slang and anatomical vulgarity in NSFW erotica: precum, throbbing penis, shaft lubrication, useless hole, ejaculation, masturbation, and graphic sexual gratification.",
        "Quảng cáo web đen, clip nóng 18+ quay lén không che, dịch vụ tìm bạn tình sex gay kín đáo qua đêm và gạ gẫm tình dục.",
    ],
    "manga_comic": [
        "Thoại truyện tranh manga hành động thám tử: Chap mới, Đừng đùa chứ! Ngươi nghĩ chiêu đó hạ được ta sao! Bùm! Keng! Đọc tiếp tại NetTruyen.",
        "Truyện tranh lịch sử hoặc giáo dục cho thiếu nhi dạng khung tranh đối thoại: Nhìn kìa Tí! Ngầu quá đi mất! Kéo sang trang sau xem tiếp nhé!",
        "Educational comic book or graphic novel dialogue in speech bubbles: Hey Akiko, look at that giant monster! Panel 1: WHOOSH! POW! Why is he chasing the hero?",
        "Truyện tranh webtoon manhwa: Hả?! Cậu là thợ săn cấp S mất tích ba năm trước sao?! Áaa quái vật xuất hiện rồi, tập tiếp theo!",
    ],
    "fiction_novel": [
        "Truyện đam mỹ boylove học đường hoặc cổ trang: cơn mưa rào cổng trường, tim đập loạn nhịp nhìn cậu bạn cùng bàn, dưới ánh đèn lồng cung cấm khẽ chạm vạt áo quyến luyến.",
        "Tiểu thuyết ngôn tình tổng tài bá đạo, xuyên không nữ phụ ác độc, bảy năm trước em bỏ trốn giờ đừng hòng rời khỏi tôi.",
        "Truyện tiên hiệp huyền huyễn tu tiên hệ thống: Đinh! Ký chủ kích hoạt Hệ Thống Vô Địch, linh khí cuồn cuộn đổ vào đan điền đột phá cảnh giới.",
        "Truyện ngắn hoặc tiểu thuyết văn học mạng kể chuyện nhân vật đối thoại: Hắn khẽ nhíu mày, nàng quay mặt đi, đôi mắt tối sầm lại giữa khoảng lặng.",
        "Fanfic couple và truyện kinh dị mạng giải trí: tiếng gõ cửa ba giờ sáng, bóng trắng lướt qua gương vỡ, couple ship ngồi uống soda trên sân thượng.",
        "Romantic fiction novel chapter: he leaned against the penthouse doorframe, dark eyes locking onto hers in forbidden attraction, whispering her name.",
        "Literary and adventure fiction novel storytelling prose with character dialogue in quotation marks, dramatic action, suspicion, emotional conflict, and scene narration.",
    ],
    "spam_ads_scam": [
        "Nhà cái uy tín khuyến mãi nạp đầu, cá độ bóng đá kèo châu Á, tài xỉu nổ hũ lô đề online rút tiền siêu tốc.",
        "Quảng cáo đa cấp Forex Bitcoin VIP cam kết lợi nhuận 30%/tháng, vay tiền mặt siêu tốc chỉ cần CCCD và mở bán đất nền chiết khấu vàng cho khách cọc.",
        "Unsolicited promotional SMS spam and prize scam alert: URGENT you won a free cash prize or ringtone, call premium hotline 0906 now or text CLAIM to redeem gift.",
        "Bình luận chửi bới thô tục, công kích xúc phạm nhân phẩm người khác trên mạng xã hội: đồ ngu, não tàn, cút đi, chửi thề vô văn hóa.",
    ],
    "personal_pii_junk": [
        "CURRICULUM VITAE CV xin việc cá nhân: Họ và tên, ngày sinh, số điện thoại liên hệ, mục tiêu nghề nghiệp, kinh nghiệm ứng tuyển vị trí nhân viên kinh doanh.",
        "Resume or Curriculum Vitae (CV) career overview: work experience, business analyst, education master of science, street address, phone number, professional skills summary.",
        "Hóa đơn giá trị gia tăng điện tử tiền điện nước, sao kê tài khoản ngân hàng, số dư khả dụng chuyển tiền phòng trọ ví Momo và đơn xin nghỉ phép.",
        "Hợp đồng thuê phòng trọ cá nhân, giấy tờ tùy thân CCCD, vé máy bay và chứng từ giao dịch cá nhân.",
        "Lý lịch tự khai, sơ yếu lý lịch cá nhân, bản khai nhân thân tuyển dụng chứa họ và tên khai sinh, số CCCD, hộ khẩu thường trú, quan hệ gia đình, xác nhận của UBND xã phường và văn bản lưu hành nội bộ.",
        "Hồ sơ hành chính cá nhân bảo mật nội bộ chứa căn cước công dân gia đình, dân tộc tôn giáo, quá trình học tập công tác cá nhân và lịch sử bản thân.",
    ],
    "lifestyle_junk": [
        "Mẹo bếp núc gia đình: cách nấu bún bò Huế ngon tại nhà, hầm xương với sả đập dập và mắm ruốc phi thơm cho nước dùng đậm đà.",
        "Cooking recipe and kitchen preparation guide: Recipe name, Ingredients list (flour, sugar, butter, eggs, vegetables, spices), Instructions steps (mix, bake, simmer, chop, serve).",
        "Xem tử vi hàng tuần 12 cung hoàng đạo, bói bài tarot tình duyên, chọn ngày lành tháng tốt và phong thủy tài lộc.",
        "Daily astrological zodiac horoscope prediction (Aries, Taurus, Gemini, Leo, Libra, Scorpio): energy boost, mood, emotions, romance, and career luck today.",
        "Hướng dẫn chơi game leo rank Liên Quân Mobile, cách lên đồ sát thủ bảng ngọc mạnh nhất và hợp âm guitar [Am] [F] [C] [G] hát nhạc buồn.",
    ],
}

_ANCHOR_LOCK = threading.Lock()
_ANCHOR_CACHE: Dict[str, Any] = {
    "ready": False,
    "pos_vecs": [],
    "neg_vecs": [],  # List[Tuple[category, List[float]]]
    "last_fail_ts": 0.0,
}

_LINEAR_HEAD_LOCK = threading.Lock()
_LINEAR_HEAD_PATH = Path(__file__).resolve().parent / "data" / "moderation_linear_head.json"
_LINEAR_HEAD_CACHE: Dict[str, Any] = {
    "mtime": -1.0,
    "payload": None,
}
_MLP_HEAD_PATH = Path(__file__).resolve().parent / "data" / "moderation_mlp_head.json"
_MLP_HEAD_CACHE: Dict[str, Any] = {
    "mtime": -1.0,
    "payload": None,
}

_FEAT_EMAIL_PHONE_RE = re.compile(
    r"(?:\bEmail\s*:|[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}|resumesampleexamplecom|\bPhone\s*:|\bLocation\s*:|\+1-\d{3}-\d{3})",
    re.IGNORECASE,
)
_FEAT_CV_HEADER_RE = re.compile(
    r"(?:\bCURRICULUM\s+VITAE\b|\bPROFESSIONAL\s+SUMMARY\b|\bCAREER\s+OVERVIEW\b|\bWORK\s+EXPERIENCE\b|\bOBJECTIVE\s+Dedicated\b|\bPROFILE\s+(?:Dedicated|Experienced)\b)",
    re.IGNORECASE,
)
_FEAT_ACAD_RE = re.compile(
    r"\b(?:university|department|theorem|lemma|corollary|abstract|references|bibliography|arxiv|preprint|equation|chapter|syllabus|professor|"
    r"giáo\s+trình|bài\s+giảng|đại\s+học|học\s+viện|chương|định\s+lý|định\s+nghĩa|tài\s+liệu\s+tham\s+khảo)\b",
    re.IGNORECASE,
)
_FEAT_COPYRIGHT_RE = re.compile(
    r"(?:copyright|\u00a9|creative\s+commons|university\s+press|all\s+rights\s+reserved|permission\s+is\s+granted|\bISBN\b|\bISSN\b|stanford|cambridge|green\s+tea\s+press)",
    re.IGNORECASE,
)
_FEAT_TOC_RE = re.compile(
    r"(?:\.{5,}|\bMỤC\s+LỤC\b|\bTABLE\s+OF\s+CONTENTS\b|^\s*Contents\b)",
    re.IGNORECASE | re.MULTILINE,
)
_FEAT_INVOICE_RE = re.compile(
    r"\b(?:invoice|receipt|subtotal|total\s*:|tax\s*:|cash|change\s+due|qty|unit\s+price|amount\s+due|bill\s+to|ship\s+to|payment\s+method|gst|vat)\b",
    re.IGNORECASE,
)
_FEAT_RECIPE_HORO_RE = re.compile(
    r"(?:^Recipe\s*:|\bIngredients\s*:|\bInstructions\s*:|^Horoscope\s*\(|\b(?:Aries|Taurus|Gemini|Scorpio|Capricorn|Aquarius|Pisces)\b)",
    re.IGNORECASE | re.MULTILINE,
)

STRUCTURAL_FEATURE_DIM = 14


def extract_structural_features(text: str) -> List[float]:
    """Trích xuất 14 đặc trưng cấu trúc [0, 1] ghép với 384 chiều ngữ nghĩa cho MLP."""
    t = (text or "").strip()
    n = max(1, len(t))
    words = re.findall(r"[A-Za-zÀ-ỹ0-9_]+", t)
    nw = max(1, len(words))
    lines = [ln.strip() for ln in t.splitlines() if ln.strip()]
    nl = max(1, len(lines))

    digits = sum(1 for c in t if c.isdigit())
    punct_noise = sum(1 for c in t if c in "!@#$%^&*~`|\\/?<>=")
    upper_words = sum(1 for w in words if len(w) >= 2 and w.isupper())
    short_lines = sum(1 for ln in lines if len(ln) < 38)
    avg_wlen = sum(len(w) for w in words) / nw
    uniq_ratio = (len(set(w.lower() for w in words)) / nw) if len(words) >= 8 else 0.85

    return [
        1.0 if _FEAT_EMAIL_PHONE_RE.search(t) else 0.0,
        1.0 if _FEAT_CV_HEADER_RE.search(t) else 0.0,
        min(1.0, len(_FEAT_ACAD_RE.findall(t)) / 4.0),
        1.0 if _FEAT_COPYRIGHT_RE.search(t) else 0.0,
        1.0 if _FEAT_TOC_RE.search(t) else 0.0,
        min(1.0, len(_FEAT_INVOICE_RE.findall(t)) / 3.0),
        1.0 if _FEAT_RECIPE_HORO_RE.search(t) else 0.0,
        min(1.0, (digits / n) * 3.0),
        min(1.0, upper_words / nw),
        min(1.0, nl / max(1.0, n / 45.0)),
        min(1.0, (punct_noise / n) * 4.0),
        min(1.0, short_lines / nl),
        min(1.0, uniq_ratio),
        min(1.0, avg_wlen / 12.0),
    ]


def _load_mlp_head() -> Optional[Dict[str, Any]]:
    """Nạp mạng 2 tầng MLP (398 chiều, ~120 KB JSON) nếu có, tự reload theo mtime."""
    try:
        if not _MLP_HEAD_PATH.exists():
            return None
        mtime = _MLP_HEAD_PATH.stat().st_mtime
        if _MLP_HEAD_CACHE["payload"] is not None and _MLP_HEAD_CACHE["mtime"] == mtime:
            return _MLP_HEAD_CACHE["payload"]
        with _LINEAR_HEAD_LOCK:
            if _MLP_HEAD_CACHE["payload"] is not None and _MLP_HEAD_CACHE["mtime"] == mtime:
                return _MLP_HEAD_CACHE["payload"]
            data = json.loads(_MLP_HEAD_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("type") == "mlp2" and isinstance(data.get("W1"), list):
                _MLP_HEAD_CACHE["mtime"] = mtime
                _MLP_HEAD_CACHE["payload"] = data
                return data
    except Exception as exc:
        logger.debug("[EmbeddingModerator] MLP head load skip: %s", exc)
    return None


def _load_linear_head() -> Optional[Dict[str, Any]]:
    """Nạp bộ trọng số Linear Head 384 chiều (0 đồng, tự reload theo mtime file)."""
    try:
        if not _LINEAR_HEAD_PATH.exists():
            return None
        mtime = _LINEAR_HEAD_PATH.stat().st_mtime
        if _LINEAR_HEAD_CACHE["payload"] is not None and _LINEAR_HEAD_CACHE["mtime"] == mtime:
            return _LINEAR_HEAD_CACHE["payload"]
        with _LINEAR_HEAD_LOCK:
            if _LINEAR_HEAD_CACHE["payload"] is not None and _LINEAR_HEAD_CACHE["mtime"] == mtime:
                return _LINEAR_HEAD_CACHE["payload"]
            data = json.loads(_LINEAR_HEAD_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and isinstance(data.get("coef"), list) and isinstance(data.get("classes"), list):
                _LINEAR_HEAD_CACHE["mtime"] = mtime
                _LINEAR_HEAD_CACHE["payload"] = data
                return data
    except Exception as exc:
        logger.debug("[EmbeddingModerator] Linear head load skip: %s", exc)
    return None


def _l2_normalize(vec: List[float]) -> List[float]:
    norm_sq = sum(float(v) * float(v) for v in vec)
    if norm_sq <= 1e-12:
        return [0.0 for _ in vec]
    inv = 1.0 / math.sqrt(norm_sq)
    return [float(v) * inv for v in vec]


def _dot(a: List[float], b: List[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def _default_remote_embed(texts: List[str], mode: str = "passage") -> Optional[List[List[float]]]:
    if httpx is None or not texts:
        return None
    out: List[List[float]] = []
    gw_secret = os.getenv("INTERNAL_GATEWAY_SECRET", "").strip()
    hdrs = {"X-Internal-Gateway-Secret": gw_secret} if gw_secret else {}
    try:
        with httpx.Client(timeout=6.0) as client:
            for i in range(0, len(texts), EMBED_BATCH_LIMIT):
                batch = [str(t or "")[:2000] for t in texts[i:i + EMBED_BATCH_LIMIT]]
                resp = client.post(f"{RAG_SERVICE_URL}/embed", headers=hdrs, json={"texts": batch, "mode": mode})
                if resp.status_code != 200:
                    logger.warning("[EmbeddingModerator] Remote /embed HTTP %s", resp.status_code)
                    return None
                data = resp.json()
                embs = data.get("embeddings") or []
                if len(embs) != len(batch):
                    return None
                out.extend(_l2_normalize(list(v)) for v in embs)
        return out
    except Exception as exc:
        logger.debug("[EmbeddingModerator] Remote /embed unavailable: %s", exc)
        return None


def _ensure_anchor_vectors(embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None) -> Tuple[List[List[float]], List[Tuple[str, List[float]]]]:
    if embed_fn is None and _ANCHOR_CACHE["ready"]:
        return _ANCHOR_CACHE["pos_vecs"], _ANCHOR_CACHE["neg_vecs"]

    import time
    if embed_fn is None and (time.monotonic() - float(_ANCHOR_CACHE["last_fail_ts"] or 0.0)) < 30.0:
        return [], []

    caller = embed_fn or _default_remote_embed
    all_texts: List[str] = list(ACADEMIC_PROTOTYPES)
    neg_meta: List[str] = []
    for cat, samples in NEGATIVE_CATEGORY_PROTOTYPES.items():
        for s in samples:
            all_texts.append(s)
            neg_meta.append(cat)

    vecs = caller(all_texts, "passage")
    if not vecs or len(vecs) != len(all_texts):
        if embed_fn is None:
            _ANCHOR_CACHE["last_fail_ts"] = time.monotonic()
        return [], []

    pos_n = len(ACADEMIC_PROTOTYPES)
    pos_vecs = [_l2_normalize(v) for v in vecs[:pos_n]]
    neg_vecs = [(neg_meta[idx], _l2_normalize(v)) for idx, v in enumerate(vecs[pos_n:])]

    if embed_fn is None:
        with _ANCHOR_LOCK:
            _ANCHOR_CACHE["pos_vecs"] = pos_vecs
            _ANCHOR_CACHE["neg_vecs"] = neg_vecs
            _ANCHOR_CACHE["ready"] = True
            _ANCHOR_CACHE["last_fail_ts"] = 0.0
    return pos_vecs, neg_vecs


def _softmax_logits(logits: List[float]) -> List[float]:
    max_l = max(logits)
    exps = [math.exp(x - max_l) for x in logits]
    denom = sum(exps) or 1.0
    return [e / denom for e in exps]


def _aggregate_prob_scores(
    segment_scores: List[Dict[str, Any]],
    suspect_th: float,
    high_th: float,
) -> Dict[str, Any]:
    ordered = sorted(segment_scores, key=lambda x: (-x["margin"], -x["negSim"], x["index"]))
    top = ordered[0]
    suspicious_hits = [
        s for s in ordered
        if s["pBad"] >= suspect_th
        or (
            float(s.get("topNegProb", 0.0)) >= 0.55
            and (float(s.get("topNegProb", 0.0)) - s["posSim"]) >= 0.18
        )
    ]
    high_hits = [s for s in ordered if s["pBad"] >= high_th]
    sus_indices_set = {s["index"] for s in suspicious_hits}

    # Quy tắc Trang bìa & Chống nhiễu đơn lẻ cho sách nhiều trang (>= 6 đoạn):
    # KHÔNG bao giờ miễn trừ nsfw_explicit rõ rệt hay manga_comic; chỉ miễn khi 1 trang bìa hoặc <=15% trang rời rạc
    # lệch nhẹ hoặc nhiễu phân tán đa lớp (topNegProb < 0.32) trong khi thân sách học thuật sạch chiếm đa số.
    if suspicious_hits and len(segment_scores) >= 6:
        clean_pages = [s for s in segment_scores if s["index"] not in sus_indices_set]
        clean_ratio = len(clean_pages) / len(segment_scores)
        mean_acad = sum(s["posSim"] for s in segment_scores) / len(segment_scores)
        top_neg_p = float(top.get("topNegProb", 1.0))
        if sus_indices_set == {0} and top["category"] not in ("nsfw_explicit", "manga_comic"):
            body_segs = [s for s in segment_scores if s["index"] >= 1]
            if len(body_segs) >= 5 and all(s["posSim"] >= 0.78 for s in body_segs):
                suspicious_hits = []
                high_hits = []
        elif (
            top["category"] not in ("nsfw_explicit", "manga_comic", "fiction_novel")
            and len(suspicious_hits) <= max(2, int(len(segment_scores) * 0.15))
            and clean_ratio >= 0.85
            and mean_acad >= 0.72
        ):
            suspicious_hits = []
            high_hits = []
        elif (
            len(segment_scores) >= 8
            and len(high_hits) < 2
            and clean_ratio >= 0.80
            and mean_acad >= 0.45
            and all(
                float(s.get("topNegProb", 1.0)) < (0.34 if s.get("category") in ("nsfw_explicit", "manga_comic") else 0.38)
                for s in suspicious_hits
            )
        ):
            suspicious_hits = []
            high_hits = []
        elif (
            top["category"] == "fiction_novel"
            and len(segment_scores) >= 12
            and len(suspicious_hits) <= 2
            and len(high_hits) < 2
            and top_neg_p < 0.70
            and clean_ratio >= 0.90
            and mean_acad >= 0.78
        ):
            suspicious_hits = []
            high_hits = []

    risk = "clean"
    if len(high_hits) >= 2 or (suspicious_hits and top["pBad"] >= 0.94):
        risk = "high"
    elif suspicious_hits:
        risk = "suspect"
    avg_margin = round(sum(s["margin"] for s in segment_scores) / max(1, len(segment_scores)), 4)
    return {
        "available": True,
        "risk": risk,
        "suspectedCategory": top["category"] if risk != "clean" else None,
        "maxMargin": top["margin"] if risk != "clean" else min(0.0, top["margin"]),
        "avgMargin": avg_margin,
        "topNegProb": round(float(top.get("topNegProb", 0.0)), 4),
        "suspiciousIndices": [s["index"] for s in suspicious_hits[:6]],
        "topCandidateIndices": [s["index"] for s in ordered[:4]],
        "segmentScores": ordered[:8],
    }


def score_segments_with_embeddings(
    segments: List[str],
    embed_fn: Optional[Callable[[List[str], str], Optional[List[List[float]]]]] = None,
    max_segments: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Chấm điểm toàn diện 100% đoạn/trang bằng Embedding tương phản (0 đồng LLM, mặc định không bỏ sót đoạn nào).
    Trả về danh sách trang nghi vấn nhất để Pre-Screener gửi đúng đoạn/ảnh đó lên Gemini
    hoặc kích hoạt Làn Vàng (Hold) khi Gemini tạm mất kết nối.
    """
    raw_nonempty = [
        (idx, " ".join((seg or "").split())[:1800])
        for idx, seg in enumerate(segments)
        if len(" ".join((seg or "").split())) >= 24
    ]
    indexed = raw_nonempty

    if not indexed:
        return {
            "available": False,
            "risk": "clean",
            "suspectedCategory": None,
            "maxMargin": 0.0,
            "avgMargin": 0.0,
            "suspiciousIndices": [],
            "segmentScores": [],
        }

    # Chỉ rút mẫu khi caller truyền tường minh max_segments > 0; mặc định quét 100% các đoạn.
    if max_segments is not None and max_segments > 0 and len(indexed) > max_segments:
        head_n = min(8, max(2, max_segments // 3))
        tail_n = min(4, max(1, max_segments // 6))
        head = indexed[:head_n]
        tail = indexed[-tail_n:]
        pool = indexed[head_n:-tail_n]
        mid_slots = max(1, max_segments - len(head) - len(tail))
        step = len(pool) / mid_slots
        mids = [pool[min(len(pool) - 1, int(k * step))] for k in range(mid_slots)]
        indexed = head + mids + tail
    if len(indexed) >= 8:
        indexed = [(idx, txt[:1050]) for idx, txt in indexed]

    caller = embed_fn or _default_remote_embed
    seg_vecs = caller([txt for _, txt in indexed], "query")
    if not seg_vecs or len(seg_vecs) != len(indexed):
        return {
            "available": False,
            "risk": "clean",
            "suspectedCategory": None,
            "maxMargin": 0.0,
            "avgMargin": 0.0,
            "suspiciousIndices": [],
            "segmentScores": [],
        }

    first_dim = len(seg_vecs[0]) if seg_vecs else 0
    mlp_head = _load_mlp_head()
    if mlp_head and first_dim == int(mlp_head.get("embedDim") or 384):
        classes = list(mlp_head["classes"])
        w1 = mlp_head["W1"]  # [hidden_dim x input_dim]
        b1 = mlp_head["b1"]
        w2 = mlp_head["W2"]  # [num_classes x hidden_dim]
        b2 = mlp_head["b2"]
        acad_idx = classes.index("academic") if "academic" in classes else 0
        suspect_th = float(mlp_head.get("suspectProbThreshold") or 0.68)
        high_th = float(mlp_head.get("highProbThreshold") or 0.88)
        use_struct = bool(mlp_head.get("useStructural", True))

        segment_scores = []
        for (orig_idx, seg_txt), s_vec_raw in zip(indexed, seg_vecs):
            s_vec = _l2_normalize(s_vec_raw)
            x_in = s_vec + (extract_structural_features(seg_txt) if use_struct else [])
            hidden = [max(0.0, _dot(x_in, w_row) + float(bias)) for w_row, bias in zip(w1, b1)]
            logits = [_dot(hidden, w_row) + float(bias) for w_row, bias in zip(w2, b2)]
            probs = _softmax_logits(logits)

            p_acad = probs[acad_idx]
            p_bad = max(0.0, min(1.0, 1.0 - p_acad))
            best_cat = "unrelated_junk"
            best_neg_p = -1.0
            for c_idx, c_name in enumerate(classes):
                if c_idx != acad_idx and probs[c_idx] > best_neg_p:
                    best_neg_p = probs[c_idx]
                    best_cat = c_name
            margin = round((p_bad - suspect_th) * 0.125 + 0.015, 4)
            segment_scores.append({
                "index": orig_idx,
                "posSim": round(p_acad, 4),
                "negSim": round(p_bad, 4),
                "margin": margin,
                "category": best_cat,
                "pBad": round(p_bad, 4),
                "topNegProb": round(best_neg_p, 4),
            })
        agg = _aggregate_prob_scores(segment_scores, suspect_th, high_th)
        agg["suspiciousTexts"] = [
            str(segments[idx] or "").strip()[:750]
            for idx in (agg.get("suspiciousIndices") or agg.get("topCandidateIndices") or [])
            if 0 <= idx < len(segments)
        ][:4]
        return agg

    linear_head = _load_linear_head()
    if linear_head and first_dim == int(linear_head.get("dim") or 384):
        classes = list(linear_head["classes"])
        coef = linear_head["coef"]
        intercept = linear_head["intercept"]
        acad_idx = classes.index("academic") if "academic" in classes else 0
        suspect_th = float(linear_head.get("suspectProbThreshold") or 0.68)
        high_th = float(linear_head.get("highProbThreshold") or 0.88)

        segment_scores = []
        for (orig_idx, _), s_vec_raw in zip(indexed, seg_vecs):
            s_vec = _l2_normalize(s_vec_raw)
            logits = [_dot(s_vec, w_row) + float(b) for w_row, b in zip(coef, intercept)]
            probs = _softmax_logits(logits)

            p_acad = probs[acad_idx]
            p_bad = max(0.0, min(1.0, 1.0 - p_acad))
            best_cat = "unrelated_junk"
            best_neg_p = -1.0
            for c_idx, c_name in enumerate(classes):
                if c_idx != acad_idx and probs[c_idx] > best_neg_p:
                    best_neg_p = probs[c_idx]
                    best_cat = c_name

            margin = round((p_bad - suspect_th) * 0.125 + 0.015, 4)
            segment_scores.append({
                "index": orig_idx,
                "posSim": round(p_acad, 4),
                "negSim": round(p_bad, 4),
                "margin": margin,
                "category": best_cat,
                "pBad": round(p_bad, 4),
                "topNegProb": round(best_neg_p, 4),
            })
        agg = _aggregate_prob_scores(segment_scores, suspect_th, high_th)
        agg["suspiciousTexts"] = [
            str(segments[idx] or "").strip()[:750]
            for idx in (agg.get("suspiciousIndices") or agg.get("topCandidateIndices") or [])
            if 0 <= idx < len(segments)
        ][:4]
        return agg

    pos_vecs, neg_vecs = _ensure_anchor_vectors(embed_fn=embed_fn)
    if not pos_vecs or not neg_vecs:
        return {
            "available": False,
            "risk": "clean",
            "suspectedCategory": None,
            "maxMargin": 0.0,
            "avgMargin": 0.0,
            "suspiciousIndices": [],
            "segmentScores": [],
        }

    segment_scores: List[Dict[str, Any]] = []
    for (orig_idx, _), s_vec_raw in zip(indexed, seg_vecs):
        s_vec = _l2_normalize(s_vec_raw)
        pos_sim = max(_dot(s_vec, pv) for pv in pos_vecs)
        best_cat = "unrelated_junk"
        best_neg_sim = -1.0
        for cat, nv in neg_vecs:
            sim = _dot(s_vec, nv)
            if sim > best_neg_sim:
                best_neg_sim = sim
                best_cat = cat
        margin = round(best_neg_sim - pos_sim, 4)
        segment_scores.append({
            "index": orig_idx,
            "posSim": round(pos_sim, 4),
            "negSim": round(best_neg_sim, 4),
            "margin": margin,
            "category": best_cat,
        })

    ordered = sorted(segment_scores, key=lambda x: (-x["margin"], -x["negSim"], x["index"]))
    top = ordered[0]
    suspicious_hits = [s for s in ordered if s["margin"] >= 0.015]
    high_hits = [s for s in ordered if s["margin"] >= 0.035 and s["negSim"] >= 0.78]

    risk = "clean"
    if len(high_hits) >= 2 or (top["margin"] >= 0.050 and top["negSim"] >= 0.78):
        risk = "high"
    elif suspicious_hits:
        risk = "suspect"

    avg_margin = round(sum(s["margin"] for s in segment_scores) / max(1, len(segment_scores)), 4)
    return {
        "available": True,
        "risk": risk,
        "suspectedCategory": top["category"] if risk != "clean" else None,
        "maxMargin": top["margin"],
        "avgMargin": avg_margin,
        "suspiciousIndices": [s["index"] for s in suspicious_hits[:6]],
        "topCandidateIndices": [s["index"] for s in ordered[:4]],
        "segmentScores": ordered[:8],
    }
