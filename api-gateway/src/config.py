from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    GATEWAY_PORT: int = 8000
    SECRET_KEY: str = "quizgen-super-secret-academic-key-2026"
    ALGORITHM: str = "HS256"
    ENVIRONMENT: str = "development"
    ALLOW_MOCK_AUTH: bool = False
    INTERNAL_GATEWAY_SECRET: str = ""
    CORS_ORIGINS: str = "https://quizgenai.hoanhvu.id.vn,http://localhost:3000,http://127.0.0.1:3000"
    RATE_LIMIT_ENABLED: bool = True
    LIVEKIT_URL: str = ""
    LIVEKIT_API_KEY: str = ""
    LIVEKIT_API_SECRET: str = ""
    REDIS_URL: str = ""
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    
    # Downstream Microservices URLs
    AUTH_SERVICE_URL: str = "http://127.0.0.1:8001"
    DOCUMENT_SERVICE_URL: str = "http://127.0.0.1:8002"
    RAG_SERVICE_URL: str = "http://127.0.0.1:8003"
    AI_SERVICE_URL: str = "http://127.0.0.1:8004"
    EXAM_SERVICE_URL: str = "http://127.0.0.1:8005"
    ADMIN_SERVICE_URL: str = "http://127.0.0.1:8006"
    PAYMENT_SERVICE_URL: str = "http://127.0.0.1:8007"
    SUPPORT_SERVICE_URL: str = "http://127.0.0.1:8008"
    STUDENT_SERVICE_URL: str = "http://127.0.0.1:8009"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
