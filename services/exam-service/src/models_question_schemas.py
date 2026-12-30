# -*- coding: utf-8 -*-
"""Question, review, variant, audit & Bloom Pydantic schemas for exam-service."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

# ====================================================================
# PYDANTIC SCHEMAS
# ====================================================================
class OptionSchema(BaseModel):
    id: str
    label: str
    text: str


class QuestionCreateSchema(BaseModel):
    id: Optional[str] = None
    document_id: Optional[str] = None
    documentId: Optional[str] = None
    source_chunk_id: Optional[str] = "chunk-default"
    sourceChunkId: Optional[str] = None
    textbook_name: Optional[str] = "GiaoTrinh_Chung.pdf"
    textbookName: Optional[str] = None
    chapter: Optional[str] = "Chương 1"
    bloom_level: Optional[str] = "Nhận biết"
    bloomLevel: Optional[str] = None
    question_text: Optional[str] = None
    question: Optional[str] = None
    options: List[OptionSchema]
    correct_answer_id: Optional[str] = None
    correctAnswerId: Optional[str] = None
    explanation: Optional[str] = ""
    confidence_score: Optional[int] = 95
    confidenceScore: Optional[int] = None
    status: Optional[str] = "pending"
    created_by: Optional[str] = None
    image_url: Optional[str] = None
    imageUrl: Optional[str] = None
    has_formula: bool = False
    hasFormula: Optional[bool] = None
    image_caption: Optional[str] = None
    imageCaption: Optional[str] = None
    questionType: Optional[str] = None
    answerMode: Optional[str] = None
    points: Optional[float] = None
    sectionTitle: Optional[str] = None
    correctAnswerIds: Optional[List[str]] = None
    shortAnswer: Optional[Any] = None
    sampleAnswer: Optional[str] = None
    essayRubric: Optional[List[Dict[str, Any]]] = None
    statements: Optional[List[Dict[str, Any]]] = None
    matchingPairs: Optional[List[Dict[str, Any]]] = None
    answerLines: Optional[int] = None
    imageWidthPct: Optional[int] = None
    imagePositionPct: Optional[int] = None
    sectionId: Optional[str] = None
    sectionOrder: Optional[int] = None
    examStandard: Optional[str] = None
    passageData: Optional[Dict[str, Any]] = None
    sourceEvidence: Optional[Any] = None
    pageNumber: Optional[int] = None
    answerLineSpacing: Optional[str] = None
    answerLineWidthPct: Optional[int] = None
    imageAlign: Optional[str] = None

    def get_image_url(self) -> Optional[str]:
        return self.imageUrl or self.image_url

    def get_has_formula(self) -> bool:
        if self.hasFormula is not None:
            return self.hasFormula
        return self.has_formula

    def get_image_caption(self) -> Optional[str]:
        return self.imageCaption or self.image_caption

    def get_question_text(self) -> str:
        return self.question or self.question_text or ""

    def get_source_chunk_id(self) -> str:
        return self.sourceChunkId or self.source_chunk_id or "chunk-default"

    def get_textbook_name(self) -> str:
        return self.textbookName or self.textbook_name or "GiaoTrinh_Chung.pdf"

    def get_bloom_level(self) -> str:
        return self.bloomLevel or self.bloom_level or "Nhận biết"

    def get_correct_answer_id(self) -> str:
        return self.correctAnswerId or self.correct_answer_id or (self.options[0].id if self.options else "")

    def get_confidence_score(self) -> int:
        return self.confidenceScore if self.confidenceScore is not None else (self.confidence_score or 95)


class QuestionUpdateSchema(BaseModel):
    question: Optional[str] = None
    question_text: Optional[str] = None
    questionText: Optional[str] = None
    options: Optional[List[OptionSchema]] = None
    correctAnswerId: Optional[str] = None
    correct_answer_id: Optional[str] = None
    explanation: Optional[str] = None
    bloomLevel: Optional[str] = None
    bloom_level: Optional[str] = None
    confidenceScore: Optional[int] = None
    confidence_score: Optional[int] = None
    lecturerId: Optional[str] = None
    lecturer_id: Optional[str] = None
    editReason: Optional[str] = None
    edit_reason: Optional[str] = None
    action: Optional[str] = None
    image_url: Optional[str] = None
    imageUrl: Optional[str] = None
    has_formula: Optional[bool] = None
    hasFormula: Optional[bool] = None
    image_caption: Optional[str] = None
    imageCaption: Optional[str] = None
    questionType: Optional[str] = None
    answerMode: Optional[str] = None
    points: Optional[float] = None
    sectionTitle: Optional[str] = None
    correctAnswerIds: Optional[List[str]] = None
    shortAnswer: Optional[Any] = None
    sampleAnswer: Optional[str] = None
    essayRubric: Optional[List[Dict[str, Any]]] = None
    statements: Optional[List[Dict[str, Any]]] = None
    matchingPairs: Optional[List[Dict[str, Any]]] = None
    answerLines: Optional[int] = None
    imageWidthPct: Optional[int] = None
    imagePositionPct: Optional[int] = None
    sectionId: Optional[str] = None
    sectionOrder: Optional[int] = None
    examStandard: Optional[str] = None
    passageData: Optional[Dict[str, Any]] = None
    sourceEvidence: Optional[Any] = None
    pageNumber: Optional[int] = None
    answerLineSpacing: Optional[str] = None
    answerLineWidthPct: Optional[int] = None
    imageAlign: Optional[str] = None
    textbook_name: Optional[str] = None
    textbookName: Optional[str] = None
    chapter: Optional[str] = None
    status: Optional[str] = None
    source_chunk_id: Optional[str] = None
    sourceChunkId: Optional[str] = None

    def get_question_text(self) -> Optional[str]:
        return self.questionText or self.question or self.question_text

    def get_text(self) -> Optional[str]:
        return self.get_question_text()

    def get_correct_answer_id(self) -> Optional[str]:
        if self.correctAnswerId is not None:
            return self.correctAnswerId
        return self.correct_answer_id

    def get_answer_id(self) -> Optional[str]:
        return self.get_correct_answer_id()

    def get_bloom_level(self) -> Optional[str]:
        return self.bloomLevel or self.bloom_level

    def get_bloom(self) -> Optional[str]:
        return self.get_bloom_level()

    def get_confidence_score(self) -> Optional[int]:
        return self.confidenceScore or self.confidence_score

    def get_lecturer_id(self) -> Optional[str]:
        return self.lecturerId or self.lecturer_id

    def get_edit_reason(self) -> Optional[str]:
        return self.editReason or self.edit_reason


class QuestionReviewRequest(BaseModel):
    action: str # approve, reject, inline_edit, regenerate, update_bloom
    lecturerId: Optional[str] = None
    lecturer_id: Optional[str] = None
    editReason: Optional[str] = None
    edit_reason: Optional[str] = None
    comment: Optional[str] = None
    bloomLevel: Optional[str] = None
    bloom_level: Optional[str] = None


class QuestionStatusUpdate(BaseModel):
    status: str # approved | rejected | pending
    lecturerId: Optional[str] = None
    lecturer_id: Optional[str] = None
    reason: Optional[str] = None


class BatchApproveRequest(BaseModel):
    questionIds: Optional[List[str]] = None
    question_ids: Optional[List[str]] = None
    lecturerId: Optional[str] = None

    def get_ids(self) -> List[str]:
        return self.questionIds or self.question_ids or []


class GenerateVariantsRequest(BaseModel):
    questionIds: Optional[List[str]] = None
    selectedQuestionIds: Optional[List[str]] = None
    questions: Optional[List[Dict[str, Any]]] = None
    examCodeCount: int = 4
    baseExamCode: int = 101
    shuffleQuestions: bool = True
    shuffleOptions: bool = True


class QuestionAuditLogResponse(BaseModel):
    id: str
    questionId: str
    lecturerId: str
    action: str
    changeSummary: Optional[str] = None
    fieldChanges: Optional[Dict[str, Any]] = None
    editReason: Optional[str] = None
    previousState: Optional[Dict[str, Any]] = None
    newState: Optional[Dict[str, Any]] = None
    ipAddress: Optional[str] = None
    performedAt: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class BloomLevelStat(BaseModel):
    level: str
    english: str
    count: int
    percentage: float
    targetPercentage: float
    deviation: float
    color: str
    badgeColor: str


class BloomTaxonomyResponse(BaseModel):
    totalQuestions: int
    filter: Dict[str, Any]
    distribution: Dict[str, BloomLevelStat]
    summary: Dict[str, Any]
    pedagogicalRecommendation: str
    generatedAt: str

