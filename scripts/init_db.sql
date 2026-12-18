CREATE DATABASE IF NOT EXISTS apiguard
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE apiguard;

CREATE TABLE IF NOT EXISTS app_users (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  full_name VARCHAR(100) NOT NULL,
  email VARCHAR(255) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  is_active BOOLEAN DEFAULT TRUE NOT NULL,
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  updated_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6) NOT NULL,
  UNIQUE KEY uq_app_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS user_preferences (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NOT NULL,
  preferences JSON NOT NULL,
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  updated_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6) NOT NULL,
  UNIQUE KEY uq_user_preferences_user_id (user_id),
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS api_keys (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NOT NULL,
  name VARCHAR(100) NOT NULL,
  key_prefix VARCHAR(24) NOT NULL,
  key_hash VARCHAR(64) NOT NULL,
  is_active BOOLEAN DEFAULT TRUE NOT NULL,
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  last_used_at DATETIME(6) NULL,
  revoked_at DATETIME(6) NULL,
  UNIQUE KEY uq_api_keys_hash (key_hash),
  INDEX idx_api_keys_user_id (user_id),
  INDEX idx_api_keys_prefix (key_prefix),
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS api_logs (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NULL,
  method VARCHAR(10) NOT NULL,
  endpoint VARCHAR(255) NOT NULL,
  status_code SMALLINT NOT NULL,
  latency_ms FLOAT NOT NULL,
  payload_size_bytes INT DEFAULT 0 NOT NULL,
  request_hour TINYINT NOT NULL,
  request_timestamp DATETIME(6) NOT NULL,
  ip_address VARCHAR(64),
  request_headers JSON,
  payload_preview TEXT,
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE,
  INDEX idx_api_logs_user_id (user_id),
  INDEX idx_endpoint (endpoint),
  INDEX idx_status (status_code),
  INDEX idx_ts (request_timestamp),
  INDEX idx_method (method)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS endpoints (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NULL,
  path VARCHAR(255) NOT NULL,
  method VARCHAR(10) NOT NULL,
  first_seen DATETIME(6) NOT NULL,
  last_seen DATETIME(6) NOT NULL,
  request_count BIGINT DEFAULT 0 NOT NULL,
  avg_latency_ms FLOAT DEFAULT 0 NOT NULL,
  error_rate FLOAT DEFAULT 0 NOT NULL,
  is_active BOOLEAN DEFAULT TRUE NOT NULL,
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE,
  UNIQUE KEY uq_user_endpoint_method (user_id, path, method),
  INDEX idx_endpoints_user_id (user_id),
  INDEX idx_path (path)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS anomaly_scores (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NULL,
  log_id BIGINT NOT NULL,
  score FLOAT NOT NULL,
  is_anomaly BOOLEAN NOT NULL,
  flags JSON NOT NULL,
  model_version VARCHAR(64),
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE,
  FOREIGN KEY (log_id) REFERENCES api_logs(id) ON DELETE CASCADE,
  INDEX idx_anomaly_scores_user_id (user_id),
  INDEX idx_is_anomaly (is_anomaly),
  INDEX idx_score (score),
  INDEX idx_log (log_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS generated_test_cases (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NULL,
  anomaly_id BIGINT NOT NULL,
  title VARCHAR(255) NOT NULL,
  description TEXT,
  test_type VARCHAR(50) NOT NULL,
  suggested_request JSON NOT NULL,
  priority VARCHAR(10) DEFAULT 'medium' NOT NULL,
  status VARCHAR(20) DEFAULT 'suggested' NOT NULL,
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE,
  FOREIGN KEY (anomaly_id) REFERENCES anomaly_scores(id) ON DELETE CASCADE,
  INDEX idx_test_cases_user_id (user_id),
  INDEX idx_anomaly (anomaly_id),
  INDEX idx_status (status)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS notifications (
  id BIGINT AUTO_INCREMENT PRIMARY KEY,
  user_id BIGINT NOT NULL,
  anomaly_id BIGINT NOT NULL,
  category VARCHAR(50) NOT NULL,
  title VARCHAR(255) NOT NULL,
  message TEXT NOT NULL,
  is_read BOOLEAN DEFAULT FALSE NOT NULL,
  created_at DATETIME(6) DEFAULT CURRENT_TIMESTAMP(6) NOT NULL,
  read_at DATETIME(6) NULL,
  UNIQUE KEY uq_notifications_user_anomaly (user_id, anomaly_id),
  INDEX idx_notifications_user_id (user_id),
  INDEX idx_notifications_is_read (is_read),
  FOREIGN KEY (user_id) REFERENCES app_users(id) ON DELETE CASCADE,
  FOREIGN KEY (anomaly_id) REFERENCES anomaly_scores(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
