-- TalentIQ database schema
-- Matches the existing talentiq_db tables (UUID / JSON based).
-- initialise_database() also adds the job requirement columns
-- to databases created by earlier versions.

CREATE TABLE IF NOT EXISTS jobs (
    job_id VARCHAR(100) NOT NULL PRIMARY KEY,
    title VARCHAR(255) NOT NULL,
    company VARCHAR(200) DEFAULT '',
    description TEXT NOT NULL,
    required_skills JSON NOT NULL,
    min_experience DECIMAL(4,1) DEFAULT 0,
    education VARCHAR(200) DEFAULT '',
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS candidates (
    candidate_id VARCHAR(36) NOT NULL PRIMARY KEY,
    name VARCHAR(255) DEFAULT NULL,
    email VARCHAR(255) DEFAULT NULL,
    phone VARCHAR(30) DEFAULT NULL,
    education JSON DEFAULT NULL,
    experience DECIMAL(5,2) DEFAULT 0,
    technical_skills JSON DEFAULT NULL,
    soft_skills JSON DEFAULT NULL,
    job_category VARCHAR(100) DEFAULT NULL,
    classification_status VARCHAR(50) DEFAULT NULL,
    resume_filename VARCHAR(255) DEFAULT NULL,
    resume_path VARCHAR(500) DEFAULT NULL,
    resume_text LONGTEXT,
    created_at TIMESTAMP NULL DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_candidates_email (email),
    INDEX idx_candidates_filename (resume_filename)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS screenings (
    screening_id INT AUTO_INCREMENT PRIMARY KEY,
    job_id VARCHAR(100) NOT NULL,
    candidate_id VARCHAR(36) NOT NULL,
    match_score DECIMAL(5,2) NOT NULL,
    skill_score DECIMAL(5,2),
    keyword_score DECIMAL(5,2),
    experience_score DECIMAL(5,2),
    education_score DECIMAL(5,2),
    matched_skills TEXT,
    missing_skills TEXT,
    breakdown JSON,
    shortlisted TINYINT(1) DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uniq_job_candidate (job_id, candidate_id),
    CONSTRAINT fk_screening_job FOREIGN KEY (job_id)
        REFERENCES jobs (job_id) ON DELETE CASCADE,
    CONSTRAINT fk_screening_candidate FOREIGN KEY (candidate_id)
        REFERENCES candidates (candidate_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS screening_batches (
    batch_id INT AUTO_INCREMENT PRIMARY KEY,
    job_id VARCHAR(100) NOT NULL,
    file_count INT DEFAULT 0,
    avg_score DECIMAL(5,2) DEFAULT 0,
    top_score DECIMAL(5,2) DEFAULT 0,
    shortlisted INT DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_batch_job FOREIGN KEY (job_id)
        REFERENCES jobs (job_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
