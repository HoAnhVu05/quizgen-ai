# -*- coding: utf-8 -*-
"""Export & exam record Pydantic schemas for exam-service."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field

class ExportDocxRequest(BaseModel):
    exam_title: Optional[str] = None
    examTitle: Optional[str] = None
    title: Optional[str] = None
    subject: Optional[str] = None
    subjectName: Optional[str] = None
    faculty: Optional[str] = None
    facultyName: Optional[str] = None
    department: Optional[str] = None
    university: Optional[str] = None
    universityName: Optional[str] = None
    schoolName: Optional[str] = None
    school: Optional[str] = None
    exam_code: Optional[str] = None
    examCode: Optional[str] = None
    code: Optional[str] = None
    duration_minutes: Optional[int] = None
    durationMinutes: Optional[int] = None
    duration: Optional[int] = None
    questions: Optional[List[Dict[str, Any]]] = None
    selectedQuestionIds: Optional[List[str]] = None
    includeAnswerKey: bool = True
    include_answer_key: Optional[bool] = None
    includeExplanation: bool = False
    include_explanation: Optional[bool] = None
    includeOmrSheet: bool = True
    include_omr_sheet: Optional[bool] = None

    def get_title(self) -> str:
        return self.examTitle or self.exam_title or self.title or "ĐỀ THI KẾT THÚC HỌC PHẦN"

    def get_subject(self) -> str:
        return self.subjectName or self.subject or "Kinh tế vi mô"

    def get_faculty(self) -> str:
        return self.facultyName or self.faculty or self.department or "Khoa Kinh tế & Quản trị"

    def get_university(self) -> str:
        return self.universityName or self.university or self.schoolName or self.school or "ĐẠI HỌC QUỐC GIA"

    def get_code(self) -> str:
        return str(self.examCode or self.exam_code or self.code or "101")

    def get_duration(self) -> int:
        return self.durationMinutes or self.duration_minutes or self.duration or 60

    def get_include_answer_key(self) -> bool:
        if self.include_answer_key is not None:
            return self.include_answer_key
        return self.includeAnswerKey

    def get_include_explanation(self) -> bool:
        if self.include_explanation is not None:
            return self.include_explanation
        return self.includeExplanation

    def get_include_omr_sheet(self) -> bool:
        if self.include_omr_sheet is not None:
            return self.include_omr_sheet
        return self.includeOmrSheet


class ExportPdfRequest(BaseModel):
    exam_title: Optional[str] = None
    examTitle: Optional[str] = None
    title: Optional[str] = None
    subject: Optional[str] = None
    subjectName: Optional[str] = None
    faculty: Optional[str] = None
    facultyName: Optional[str] = None
    department: Optional[str] = None
    university: Optional[str] = None
    universityName: Optional[str] = None
    schoolName: Optional[str] = None
    school: Optional[str] = None
    exam_code: Optional[str] = None
    examCode: Optional[str] = None
    code: Optional[str] = None
    duration_minutes: Optional[int] = None
    durationMinutes: Optional[int] = None
    duration: Optional[int] = None
    questions: Optional[List[Dict[str, Any]]] = None
    selectedQuestionIds: Optional[List[str]] = None
    includeAnswerKey: bool = True
    include_answer_key: Optional[bool] = None
    includeExplanation: bool = False
    include_explanation: Optional[bool] = None
    includeOmrSheet: bool = False
    include_omr_sheet: Optional[bool] = None

    def get_title(self) -> str:
        return self.examTitle or self.exam_title or self.title or "ĐỀ THI KẾT THÚC HỌC PHẦN"

    def get_subject(self) -> str:
        return self.subjectName or self.subject or "Kinh tế vi mô"

    def get_faculty(self) -> str:
        return self.facultyName or self.faculty or self.department or "Khoa Kinh tế & Quản trị"

    def get_university(self) -> str:
        return self.universityName or self.university or self.schoolName or self.school or "ĐẠI HỌC QUỐC GIA"

    def get_code(self) -> str:
        return str(self.examCode or self.exam_code or self.code or "101")

    def get_duration(self) -> int:
        return self.durationMinutes or self.duration_minutes or self.duration or 60

    def get_include_answer_key(self) -> bool:
        if self.include_answer_key is not None:
            return self.include_answer_key
        return self.includeAnswerKey

    def get_include_explanation(self) -> bool:
        if self.include_explanation is not None:
            return self.include_explanation
        return self.includeExplanation

    def get_include_omr_sheet(self) -> bool:
        if self.include_omr_sheet is not None:
            return self.include_omr_sheet
        return self.includeOmrSheet


class UnifiedExportRequest(BaseModel):
    examId: Optional[str] = None
    exam_id: Optional[str] = None
    config: Optional[Dict[str, Any]] = None
    selectedQuestionIds: Optional[List[str]] = None
    selected_question_ids: Optional[List[str]] = None
    universityName: Optional[str] = None
    university: Optional[str] = None
    schoolName: Optional[str] = None
    school: Optional[str] = None
    facultyName: Optional[str] = None
    faculty: Optional[str] = None
    department: Optional[str] = None
    examTitle: Optional[str] = None
    exam_title: Optional[str] = None
    title: Optional[str] = None
    subjectName: Optional[str] = None
    subject: Optional[str] = None
    examCode: Optional[str] = None
    exam_code: Optional[str] = None
    code: Optional[str] = None
    durationMinutes: Optional[int] = None
    duration_minutes: Optional[int] = None
    duration: Optional[int] = None
    examCodeCount: Optional[int] = None
    exam_code_count: Optional[int] = None
    shuffleQuestions: Optional[bool] = None
    shuffle_questions: Optional[bool] = None
    shuffleOptions: Optional[bool] = None
    shuffle_options: Optional[bool] = None
    includeAnswerKey: Optional[bool] = None
    include_answer_key: Optional[bool] = None
    includeExplanation: Optional[bool] = None
    include_explanation: Optional[bool] = None
    includeOmrSheet: Optional[bool] = None
    include_omr_sheet: Optional[bool] = None
    omrMode: Optional[str] = None
    omr_mode: Optional[str] = None
    examStandard: Optional[str] = None
    exam_standard: Optional[str] = None
    format: Optional[str] = "docx" # docx | pdf | qti | zip | bundle
    baseExamCode: Optional[int] = None
    base_exam_code: Optional[int] = None
    selectedCodes: Optional[List[str]] = None
    selected_codes: Optional[List[str]] = None
    mergeMode: Optional[str] = None
    merge_mode: Optional[str] = None
    variants: Optional[List[Dict[str, Any]]] = None
    questions: Optional[List[Dict[str, Any]]] = None

    def get_exam_id(self) -> Optional[str]:
        val = (self.examId or self.exam_id or "").strip()
        return val or None

    def get_university(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        return (
            self.universityName or self.university or self.schoolName or self.school or
            cfg.get("universityName") or cfg.get("university") or cfg.get("schoolName") or cfg.get("school") or
            "TRƯỜNG ĐẠI HỌC GIAO THÔNG VẬN TẢI TP.HCM"
        )

    def get_faculty(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        return (
            self.facultyName or self.faculty or self.department or
            cfg.get("facultyName") or cfg.get("faculty") or cfg.get("department") or
            "KHOA CÔNG NGHỆ THÔNG TIN"
        )

    def get_title(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        return self.examTitle or self.exam_title or self.title or cfg.get("examTitle") or cfg.get("title") or "ĐỀ THI KẾT THÚC HỌC PHẦN"

    def get_subject(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        return self.subjectName or self.subject or cfg.get("subjectName") or cfg.get("subject") or "Kinh tế vi mô"

    def get_code(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        code_val = (
            self.examCode or self.exam_code or self.code or
            cfg.get("examCode") or cfg.get("exam_code") or cfg.get("code") or
            cfg.get("baseExamCode") or self.baseExamCode or self.base_exam_code
        )
        return str(code_val or "101")

    def get_base_code(self) -> int:
        cfg = self.config if isinstance(self.config, dict) else {}
        if self.base_exam_code is not None:
            return self.base_exam_code
        if self.baseExamCode is not None:
            return self.baseExamCode
        if cfg.get("baseExamCode") is not None:
            return int(cfg["baseExamCode"])
        code_str = self.get_code()
        return int(code_str) if code_str.isdigit() else 101

    def get_exam_code_count(self) -> int:
        cfg = self.config if isinstance(self.config, dict) else {}
        return self.exam_code_count or self.examCodeCount or cfg.get("examCodeCount") or 4

    def get_duration(self) -> int:
        cfg = self.config if isinstance(self.config, dict) else {}
        return self.durationMinutes or self.duration_minutes or self.duration or cfg.get("durationMinutes") or cfg.get("duration") or 60

    def get_shuffle_questions(self) -> bool:
        cfg = self.config if isinstance(self.config, dict) else {}
        for v in (self.shuffle_questions, self.shuffleQuestions, cfg.get("shuffleQuestions"), cfg.get("shuffle_questions")):
            if isinstance(v, bool):
                return v
        return True

    def get_shuffle_options(self) -> bool:
        cfg = self.config if isinstance(self.config, dict) else {}
        for v in (self.shuffle_options, self.shuffleOptions, cfg.get("shuffleOptions"), cfg.get("shuffle_options")):
            if isinstance(v, bool):
                return v
        return True

    def get_include_answer_key(self) -> bool:
        cfg = self.config if isinstance(self.config, dict) else {}
        for v in (self.include_answer_key, self.includeAnswerKey, cfg.get("includeAnswerKey"), cfg.get("include_answer_key")):
            if isinstance(v, bool):
                return v
        return True

    def get_include_explanation(self) -> bool:
        cfg = self.config if isinstance(self.config, dict) else {}
        for v in (self.include_explanation, self.includeExplanation, cfg.get("includeExplanation"), cfg.get("include_explanation")):
            if isinstance(v, bool):
                return v
        return False

    def get_include_omr_sheet(self) -> bool:
        cfg = self.config if isinstance(self.config, dict) else {}
        if self.include_omr_sheet is not None:
            return self.include_omr_sheet
        if self.includeOmrSheet is not None:
            return self.includeOmrSheet
        if isinstance(cfg.get("includeOmrSheet"), bool):
            return cfg["includeOmrSheet"]
        if isinstance(cfg.get("include_omr_sheet"), bool):
            return cfg["include_omr_sheet"]
        return True

    def get_omr_mode(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        raw = str(
            getattr(self, "omr_mode", None)
            or getattr(self, "omrMode", None)
            or cfg.get("omrMode")
            or cfg.get("omr_mode")
            or "single_shared"
        ).strip().lower()
        return "per_variant" if raw == "per_variant" else "single_shared"

    def get_exam_standard(self) -> Optional[str]:
        cfg = self.config if isinstance(self.config, dict) else {}
        val = (
            getattr(self, "examStandard", None)
            or getattr(self, "exam_standard", None)
            or cfg.get("examStandard")
            or cfg.get("exam_standard")
        )
        return str(val).strip() if val else None

    def get_selected_codes(self) -> Optional[List[str]]:
        cfg = self.config if isinstance(self.config, dict) else {}
        codes = self.selected_codes or self.selectedCodes or cfg.get("selectedCodes") or cfg.get("selected_codes")
        if isinstance(codes, list) and codes:
            return [str(c).strip() for c in codes if str(c).strip()]
        return None

    def get_merge_mode(self) -> str:
        cfg = self.config if isinstance(self.config, dict) else {}
        mode = str(self.merge_mode or self.mergeMode or cfg.get("mergeMode") or cfg.get("merge_mode") or "single").strip().lower()
        return "zip" if mode == "zip" else "single"


class ExportOmrRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    universityName: Optional[str] = None
    university: Optional[str] = None
    facultyName: Optional[str] = None
    faculty: Optional[str] = None
    subjectName: Optional[str] = None
    subject: Optional[str] = None
    examCode: Optional[str] = None
    exam_code: Optional[str] = None
    examId: Optional[str] = None
    exam_id: Optional[str] = None
    questions: Optional[List[Dict[str, Any]]] = None
    selectedQuestionIds: Optional[List[str]] = None
    selected_question_ids: Optional[List[str]] = None
    examStandard: Optional[str] = None
    exam_standard: Optional[str] = None
    partNumberingMode: Optional[str] = None
    part_numbering_mode: Optional[str] = None
    examLanguage: Optional[str] = None
    exam_language: Optional[str] = None
    format: Optional[str] = "pdf"
    sharedBlankCode: Optional[bool] = None
    shared_blank_code: Optional[bool] = None

    def get_university(self) -> str:
        return self.universityName or self.university or "ĐẠI HỌC QUỐC GIA"

    def get_faculty(self) -> str:
        return self.facultyName or self.faculty or "Khoa Kinh tế & Quản trị"

    def get_subject(self) -> str:
        return self.subjectName or self.subject or "Kinh tế vi mô"

    def get_code(self) -> str:
        if self.examCode is not None:
            return str(self.examCode).strip()
        if self.exam_code is not None:
            return str(self.exam_code).strip()
        return "101"

    def get_format(self) -> str:
        return "docx" if str(self.format or "pdf").strip().lower() == "docx" else "pdf"

    def get_exam_id(self) -> Optional[str]:
        val = self.examId or self.exam_id
        return str(val).strip() if val else None

    def get_exam_standard(self) -> Optional[str]:
        val = self.examStandard or self.exam_standard
        return str(val).strip() if val else None

    def get_part_numbering_mode(self) -> str:
        return str(self.partNumberingMode or self.part_numbering_mode or "restart").strip()

    def get_shared_blank_code(self) -> Optional[bool]:
        if self.sharedBlankCode is not None:
            return self.sharedBlankCode
        return self.shared_blank_code

