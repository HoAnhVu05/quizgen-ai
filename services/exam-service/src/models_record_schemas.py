# -*- coding: utf-8 -*-
"""Bundle, QTI, exam creation, subject & workspace schemas for exam-service."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

class ExportBundleRequest(BaseModel):
    selectedQuestionIds: Optional[List[str]] = None
    selected_question_ids: Optional[List[str]] = None
    universityName: Optional[str] = None
    university: Optional[str] = None
    facultyName: Optional[str] = None
    faculty: Optional[str] = None
    examTitle: Optional[str] = None
    exam_title: Optional[str] = None
    title: Optional[str] = None
    subjectName: Optional[str] = None
    subject: Optional[str] = None
    durationMinutes: Optional[int] = None
    duration_minutes: Optional[int] = None
    duration: Optional[int] = None
    examCodeCount: Optional[int] = 4
    exam_code_count: Optional[int] = None
    baseExamCode: Optional[int] = 101
    base_exam_code: Optional[int] = None
    shuffleQuestions: Optional[bool] = True
    shuffleOptions: Optional[bool] = True
    includeAnswerKey: Optional[bool] = True
    includeExplanation: Optional[bool] = True
    includeOmrSheet: Optional[bool] = True
    questions: Optional[List[Dict[str, Any]]] = None

    def get_university(self) -> str:
        return self.universityName or self.university or "ĐẠI HỌC QUỐC GIA"

    def get_faculty(self) -> str:
        return self.facultyName or self.faculty or "Khoa Kinh tế & Quản trị"

    def get_title(self) -> str:
        return self.examTitle or self.exam_title or self.title or "ĐỀ THI KẾT THÚC HỌC PHẦN"

    def get_subject(self) -> str:
        return self.subjectName or self.subject or "Kinh tế vi mô"

    def get_duration(self) -> int:
        return self.durationMinutes or self.duration_minutes or self.duration or 60

    def get_exam_code_count(self) -> int:
        return self.exam_code_count or self.examCodeCount or 4

    def get_base_code(self) -> int:
        return self.base_exam_code or self.baseExamCode or 101


class ExportQtiRequest(BaseModel):
    title: str = "Quiz Canvas LMS"
    format: Optional[str] = "zip" # zip (IMS QTI 2.1 Content Package) hoặc xml (Moodle XML)
    questions: Optional[List[Dict[str, Any]]] = None
    selectedQuestionIds: Optional[List[str]] = None
    config: Optional[Dict[str, Any]] = None


class CreateExamRecordRequest(BaseModel):
    id: Optional[str] = None
    user_id: Optional[str] = None
    userId: Optional[str] = None
    title: Optional[str] = None
    examTitle: Optional[str] = None
    exam_title: Optional[str] = None
    subject: Optional[str] = None
    subjectName: Optional[str] = None
    faculty: Optional[str] = "Khoa Kinh tế & Quản trị"
    facultyName: Optional[str] = None
    department: Optional[str] = None
    university: Optional[str] = "ĐẠI HỌC QUỐC GIA"
    universityName: Optional[str] = None
    schoolName: Optional[str] = None
    school: Optional[str] = None
    duration_minutes: Optional[int] = 60
    durationMinutes: Optional[int] = None
    duration: Optional[int] = None
    exam_codes: Optional[List[str]] = None
    examCodes: Optional[List[str]] = None
    examCodeCount: Optional[int] = None
    selected_question_ids: Optional[List[str]] = None
    selectedQuestionIds: Optional[List[str]] = None
    questionIds: Optional[List[str]] = None
    questions: Optional[List[Dict[str, Any]]] = None
    format: Optional[str] = "docx"
    variants: Optional[List[Dict[str, Any]]] = None

    def get_user_id(self) -> str:
        return self.userId or self.user_id

    def get_title(self) -> str:
        return self.examTitle or self.exam_title or self.title or "ĐỀ THI KẾT THÚC HỌC PHẦN"

    def get_subject(self) -> str:
        return self.subjectName or self.subject or "Kinh tế vi mô"

    def get_faculty(self) -> str:
        return self.facultyName or self.faculty or self.department or "Khoa Kinh tế & Quản trị"

    def get_university(self) -> str:
        return self.universityName or self.university or self.schoolName or self.school or "ĐẠI HỌC QUỐC GIA"

    def get_duration(self) -> int:
        return self.durationMinutes or self.duration_minutes or self.duration or 60

    def get_exam_codes(self) -> List[str]:
        if self.examCodes:
            return self.examCodes
        if self.exam_codes:
            return self.exam_codes
        count = self.examCodeCount or 1
        return [str(101 + i) for i in range(count)]

    def get_question_ids(self) -> List[str]:
        ids = self.selectedQuestionIds or self.selected_question_ids or self.questionIds
        if ids:
            return ids
        if self.questions:
            return [q.get("id") for q in self.questions if q.get("id")]
        return []


class SubjectResponse(BaseModel):
    id: str
    code: str
    name: str
    credits: int
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class WorkspaceSyncRequest(BaseModel):
    questions: Optional[List[Dict[str, Any]]] = None
    examMeta: Optional[Dict[str, Any]] = None
    clientUpdatedAt: Optional[int] = None


class ActivityResponse(BaseModel):
    id: str
    action: str
    detail: str
    time: str
    icon: str
    color: str
