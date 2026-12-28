-- KT-4E: Store structured moderation evidence (page, tileIndex, matchedTerm, snippet, score)
-- including post-OCR findings so users and admins can inspect violations inline without downloading full .docx files.
ALTER TABLE documents.documents
ADD COLUMN IF NOT EXISTS moderation_evidence_json TEXT;
