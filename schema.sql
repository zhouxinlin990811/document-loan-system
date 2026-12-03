CREATE TABLE IF NOT EXISTS student_lock (
 student_id VARCHAR(20) PRIMARY KEY CHECK (student_id ~ '^[0-9]{1,20}$')
);
CREATE TABLE IF NOT EXISTS loan (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 student_id VARCHAR(20) NOT NULL REFERENCES student_lock(student_id),
 document_type VARCHAR(20) NOT NULL CHECK(document_type IN ('RESIDENCE_CARD','PASSPORT')),
 borrowed_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP,
 borrowed_by VARCHAR(64) NOT NULL,
 returned_at TIMESTAMPTZ,
 returned_by VARCHAR(64),
 CHECK ((returned_at IS NULL) = (returned_by IS NULL)),
 CHECK (returned_at IS NULL OR returned_at >= borrowed_at)
);
CREATE UNIQUE INDEX IF NOT EXISTS loan_one_active
 ON loan(student_id,document_type) WHERE returned_at IS NULL;
CREATE INDEX IF NOT EXISTS loan_student_history ON loan(student_id,id DESC);
