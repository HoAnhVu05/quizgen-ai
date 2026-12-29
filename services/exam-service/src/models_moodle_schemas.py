from typing import Any, Dict, List, Optional
from pydantic import BaseModel


class ExportMoodleXmlRequest(BaseModel):
    title: str = "De_Thi_UTH_Courses"
    examTitle: Optional[str] = None
    subjectName: Optional[str] = None
    categoryName: Optional[str] = None
    questions: Optional[List[Dict[str, Any]]] = None
    selectedQuestionIds: Optional[List[str]] = None
    variants: Optional[List[Dict[str, Any]]] = None
    mergeMode: Optional[str] = "single"
    config: Optional[Dict[str, Any]] = None
    examId: Optional[str] = None
    includeExplanation: Optional[bool] = True
    trueFalseMode: Optional[str] = "cloze"  # 'cloze' | 'split'
    examStandard: Optional[str] = None
    examLanguage: Optional[str] = None


class MoodleCoursesRequest(BaseModel):
    moodleUrl: Optional[str] = None
    wsToken: Optional[str] = None
    institutionName: Optional[str] = None
    useSavedConnection: Optional[bool] = False


class MoodleCredentialsConnectRequest(BaseModel):
    moodleUrl: str
    username: str
    password: str
    service: Optional[str] = "quizgen_bridge"
    institutionName: Optional[str] = None


class MoodlePushRequest(BaseModel):
    moodleUrl: Optional[str] = None
    wsToken: Optional[str] = None
    useSavedConnection: Optional[bool] = False
    courseId: int
    categoryId: Optional[int] = 0
    title: str = "De_Thi_UTH_Courses"
    categoryName: Optional[str] = None
    questions: Optional[List[Dict[str, Any]]] = None
    selectedQuestionIds: Optional[List[str]] = None
    examId: Optional[str] = None
    includeExplanation: Optional[bool] = True
    trueFalseMode: Optional[str] = "cloze"
    examStandard: Optional[str] = None
    examLanguage: Optional[str] = None
