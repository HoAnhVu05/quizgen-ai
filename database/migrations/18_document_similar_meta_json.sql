-- Đợt C2:
-- 1. Lưu metadata đối chiếu nội dung gần giống (Containment / Jaccard / SimHash)
--    để tạm dừng ở trạng thái `awaiting_lineage_confirm` (24 ký tự).
-- 2. Mở rộng `documents.documents.status` lên VARCHAR(32) khớp SQLAlchemy `String(30)`
--    (tránh lỗi PostgreSQL `value too long for type character varying(20)`!).
DO $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'documents' AND table_name = 'documents'
    ) THEN
        ALTER TABLE documents.documents ADD COLUMN IF NOT EXISTS similar_meta_json TEXT;
        ALTER TABLE documents.documents ALTER COLUMN status TYPE VARCHAR(32);
    END IF;
END $$;
