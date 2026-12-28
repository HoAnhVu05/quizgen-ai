# -*- coding: utf-8 -*-
"""FAQ knowledge base endpoints for support-service."""

from __future__ import annotations

from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import desc, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import SupportFAQArticle, SupportFAQCategory
from ..schemas import FAQArticleResponse, FAQCategoryResponse, FAQVoteRequest

router = APIRouter()


@router.get(
    "/faq/categories",
    response_model=List[FAQCategoryResponse],
    tags=["quanta_tool"],
    description="Lấy danh mục chủ đề cẩm nang hướng dẫn sử dụng QuizGen AI.",
)
def get_faq_categories(db: Session = Depends(get_db)):
    cats = db.query(SupportFAQCategory).filter(SupportFAQCategory.is_active == True).order_by(SupportFAQCategory.display_order).all()
    results = []
    for c in cats:
        count = len(c.articles)
        res = FAQCategoryResponse.model_validate(c)
        res.articles_count = count
        results.append(res)
    return results


@router.get(
    "/faq/articles",
    response_model=List[FAQArticleResponse],
    tags=["quanta_tool"],
    description="Tìm kiếm bài viết cẩm nang hướng dẫn theo chuyên mục hoặc từ khóa.",
)
def list_faq_articles(
    category_id: Optional[str] = None,
    category_slug: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(SupportFAQArticle).filter(SupportFAQArticle.is_published == True)
    if category_id:
        query = query.filter(SupportFAQArticle.category_id == category_id)
    elif category_slug:
        cat = db.query(SupportFAQCategory).filter(SupportFAQCategory.slug == category_slug).first()
        if cat:
            query = query.filter(SupportFAQArticle.category_id == cat.id)
    if search:
        search_fmt = f"%{search.strip()}%"
        query = query.filter(or_(
            SupportFAQArticle.title.ilike(search_fmt),
            SupportFAQArticle.content_markdown.ilike(search_fmt),
            SupportFAQArticle.tags.ilike(search_fmt),
        ))
    return query.order_by(desc(SupportFAQArticle.helpful_count)).all()


@router.get(
    "/faq/articles/{article_slug}",
    response_model=FAQArticleResponse,
    tags=["quanta_tool"],
    description="Đọc nội dung chi tiết một bài viết cẩm nang hướng dẫn.",
)
def get_faq_article_detail(article_slug: str, db: Session = Depends(get_db)):
    article = db.query(SupportFAQArticle).filter(
        or_(SupportFAQArticle.slug == article_slug, SupportFAQArticle.id == article_slug)
    ).first()
    if not article:
        raise HTTPException(status_code=404, detail="Không tìm thấy bài viết cẩm nang.")
    article.view_count += 1
    db.commit()
    db.refresh(article)
    return article


@router.post(
    "/faq/articles/{article_id}/vote",
    tags=["quanta_tool"],
    description="Đánh giá bài viết cẩm nang hữu ích hay chưa hữu ích.",
)
def vote_faq_article(article_id: str, payload: FAQVoteRequest, db: Session = Depends(get_db)):
    article = db.query(SupportFAQArticle).filter(SupportFAQArticle.id == article_id).first()
    if not article:
        raise HTTPException(status_code=404, detail="Bài viết không tồn tại.")
    if payload.helpful:
        article.helpful_count += 1
    else:
        article.unhelpful_count += 1
    db.commit()
    return {
        "status": "success",
        "helpful_count": article.helpful_count,
        "unhelpful_count": article.unhelpful_count,
    }
