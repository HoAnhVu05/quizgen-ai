# -*- coding: utf-8 -*-
"""
External Web Search Helper cho Quanta (Trụ cột 4 - Tri thức ngoài giáo trình).
Chiến lược 2 lớp an toàn, 0 CAPTCHA:
1. Gemini Google Search Grounding (qua REST API với pool API keys của generator) nếu quota cho phép.
2. Fallback/Enrich trực tiếp bằng Google News RSS (Việt Nam) + Wikipedia API (vi/en).
"""

import html
import re
from typing import Any, Dict, List
import urllib.parse
from defusedxml import ElementTree as ET
import httpx


def _clean_html(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", " ", html.unescape(raw or ""))
    return re.sub(r"\s+", " ", txt).strip()


async def _try_gemini_grounding(query: str, generator: Any = None) -> Dict[str, Any]:
    keys: List[str] = []
    if generator is not None:
        active = getattr(generator, "_get_active_key", lambda: None)()
        if active:
            keys.append(active)
        for k in (getattr(generator, "api_keys", None) or []):
            if k and k not in keys:
                keys.append(k)

    if not keys:
        return {}

    async with httpx.AsyncClient(timeout=12.0) as client:
        for key in keys[:3]:
            try:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={key}"
                payload = {
                    "contents": [{"parts": [{"text": f"Tìm kiếm thông tin thực tế mới nhất và tóm tắt ngắn gọn, chính xác (tiếng Việt): {query}"}]}],
                    "tools": [{"google_search": {}}],
                }
                resp = await client.post(url, json=payload)
                if resp.status_code != 200:
                    continue
                data = resp.json()
                cands = data.get("candidates") or []
                if not cands:
                    continue
                parts = (cands[0].get("content") or {}).get("parts") or []
                answer_text = "\n".join(str(p.get("text") or "") for p in parts if p.get("text")).strip()
                gm = cands[0].get("groundingMetadata") or {}
                sources: List[Dict[str, str]] = []
                for chunk in (gm.get("groundingChunks") or [])[:5]:
                    web = chunk.get("web") or {}
                    if web.get("uri"):
                        sources.append({"title": web.get("title") or web["uri"], "url": web["uri"]})
                if answer_text:
                    return {"provider": "google_search_grounding", "summary": answer_text, "sources": sources}
            except Exception:
                continue
    return {}


async def _search_google_news_rss(query: str, max_items: int = 5) -> List[Dict[str, str]]:
    encoded = urllib.parse.quote_plus(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=vi&gl=VN&ceid=VN:vi"
    results: List[Dict[str, str]] = []
    try:
        async with httpx.AsyncClient(timeout=8.0, follow_redirects=True) as client:
            resp = await client.get(url, headers={"User-Agent": "QuizGenAI/2.0"})
            if resp.status_code != 200:
                return results
            root = ET.fromstring(resp.text)
            for item in root.findall("./channel/item")[:max_items]:
                title = _clean_html(item.findtext("title") or "")
                link = (item.findtext("link") or "").strip()
                pub_date = (item.findtext("pubDate") or "").strip()
                desc = _clean_html(item.findtext("description") or "")[:240]
                src_el = item.find("source")
                source_name = (src_el.text or "").strip() if src_el is not None else ""
                if title:
                    results.append({
                        "title": title,
                        "source": source_name or "Google News",
                        "publishedAt": pub_date,
                        "snippet": desc,
                        "url": link,
                    })
    except Exception:
        pass
    return results


async def _search_wikipedia(query: str, max_items: int = 4) -> List[Dict[str, str]]:
    results: List[Dict[str, str]] = []
    headers = {"User-Agent": "QuizGenAI/2.0 (academic copilot)"}
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            for lang in ("vi", "en"):
                resp = await client.get(
                    f"https://{lang}.wikipedia.org/w/api.php",
                    params={
                        "action": "query",
                        "list": "search",
                        "srsearch": query,
                        "srlimit": max_items,
                        "format": "json",
                    },
                    headers=headers,
                )
                if resp.status_code != 200:
                    continue
                hits = (resp.json().get("query") or {}).get("search") or []
                for h in hits[:max_items]:
                    title = str(h.get("title") or "").strip()
                    snippet = _clean_html(h.get("snippet") or "")
                    if title:
                        page_url = f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title.replace(' ', '_'))}"
                        results.append({
                            "title": f"[Wikipedia ({lang})] {title}",
                            "snippet": snippet,
                            "url": page_url,
                        })
                if results:
                    break
    except Exception:
        pass
    return results


async def run_external_web_search(query: str, generator: Any = None, max_results: int = 5) -> Dict[str, Any]:
    """Tra cứu thông tin bên ngoài (Google Grounding -> Google News RSS + Wikipedia)."""
    clean_q = (query or "").strip()
    if not clean_q:
        return {"error": "Thiếu từ khóa truy vấn `query`."}

    cap = min(8, max(2, int(max_results or 5)))
    grounding = await _try_gemini_grounding(clean_q, generator=generator)
    if grounding.get("summary"):
        return {
            "query": clean_q,
            "provider": grounding["provider"],
            "groundedSummary": grounding["summary"],
            "sources": grounding.get("sources") or [],
        }

    news_items = await _search_google_news_rss(clean_q, max_items=cap)
    wiki_items = await _search_wikipedia(clean_q, max_items=min(4, cap))
    return {
        "query": clean_q,
        "provider": "google_news_rss+wikipedia",
        "newsResults": news_items,
        "wikiResults": wiki_items,
        "totalResults": len(news_items) + len(wiki_items),
        "note": "Hãy tóm tắt ngắn gọn thông tin chính và BẮT BUỘC đính kèm 2-4 liên kết nguồn dạng Markdown [Tiêu đề nguồn](url) từ danh sách url trả về.",
    }
