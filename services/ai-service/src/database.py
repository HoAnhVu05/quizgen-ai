import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL")

# Fallback to local SQLite if DATABASE_URL is not set or PostgreSQL driver is not installed
if DATABASE_URL and DATABASE_URL.startswith("postgresql"):
    try:
        import psycopg2
    except ImportError:
        try:
            import psycopg
        except ImportError:
            DATABASE_URL = None

if not DATABASE_URL:
    data_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "data"))
    os.makedirs(data_dir, exist_ok=True)
    DATABASE_URL = f"sqlite:///{os.path.join(data_dir, 'ai.db')}"

connect_args = {}
engine_kwargs = {"pool_pre_ping": True}
if DATABASE_URL.startswith("sqlite"):
    connect_args["check_same_thread"] = False
else:
    connect_args["options"] = "-csearch_path=ai,auth,documents,exams,admin,payments,rag,support,social,public"
    engine_kwargs["pool_size"] = 8
    engine_kwargs["max_overflow"] = 12
    engine_kwargs["pool_recycle"] = 1800

engine = create_engine(
    DATABASE_URL,
    connect_args=connect_args,
    **engine_kwargs,
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
