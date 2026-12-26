-- Đợt C1 (Hạng mục 3): Bổ sung cột review_json lưu bền vững kết quả chấm AI & chấm tay giảng viên
-- Idempotent và an toàn khi chạy initdb trước hoặc sau SQLAlchemy create_all
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM information_schema.tables
        WHERE table_schema = 'student'
          AND table_name = 'student_attempts'
    ) THEN
        ALTER TABLE student.student_attempts
            ADD COLUMN IF NOT EXISTS review_json TEXT NOT NULL DEFAULT '[]';
    END IF;
END $$;
