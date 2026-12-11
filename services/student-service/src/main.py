import os
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .database import Base, engine
from .routers import assignments, attempts, groups, student_ai

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="QuizGen AI - Student Service",
    description="Microservice dành cho Cổng Học sinh / Sinh viên (100% Free): Nhóm học tập, Ôn tập & Thi thử hẹn giờ, Chấm điểm & Xem lại câu sai, Quanta Student AI Hỏi-Đáp.",
    version="1.0.0",
)

_CORS_ORIGINS = [
    o.strip()
    for o in os.getenv(
        "CORS_ORIGINS",
        "https://quizgenai.hoanhvu.id.vn,http://localhost:3000,http://127.0.0.1:3000",
    ).split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "service": "student-service",
        "port": 8009,
        "timestamp": datetime.now(timezone.utc).replace(tzinfo=None).isoformat(),
    }


app.include_router(groups.router)
app.include_router(assignments.router)
app.include_router(attempts.router)
app.include_router(student_ai.router)
