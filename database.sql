-- PPE VISUALIZER MYSQL DATABASE
-- Import this file in phpMyAdmin > SQL.
CREATE DATABASE IF NOT EXISTS ppe_visualizer
  CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE ppe_visualizer;

CREATE TABLE IF NOT EXISTS users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  username VARCHAR(50) NOT NULL UNIQUE,
  password_hash CHAR(64) NOT NULL,
  password_salt VARCHAR(64) NOT NULL,
  id_no VARCHAR(50) NOT NULL UNIQUE,
  fullname VARCHAR(100) NOT NULL,
  branch VARCHAR(30) NOT NULL DEFAULT 'Main',
  age VARCHAR(10) NULL,
  address VARCHAR(255) NULL,
  gender VARCHAR(20) NULL,
  birthdate DATE NULL,
  contact VARCHAR(30) NULL,
  email VARCHAR(100) NULL,
  role ENUM('Admin','User') NOT NULL DEFAULT 'User',
  settings_json JSON NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS attendance (
  attendance_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  attendance_date DATE NOT NULL,
  time_in TIME NULL,
  time_out TIME NULL,
  status ENUM('Present','Late','Absent') NOT NULL DEFAULT 'Present',
  remarks VARCHAR(255) NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_attendance_day (user_id, attendance_date),
  CONSTRAINT fk_attendance_user FOREIGN KEY (user_id)
    REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ppe_records (
  scan_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  scan_date DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  verdict ENUM('SAFE','PASSED','DANGER','NONE') NOT NULL,
  total_detected INT NOT NULL DEFAULT 0,
  total_required INT NOT NULL DEFAULT 5,
  missing_items JSON NULL,
  image_path VARCHAR(500) NULL,
  CONSTRAINT fk_ppe_user FOREIGN KEY (user_id)
    REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE,
  INDEX idx_ppe_scan_date (scan_date),
  INDEX idx_ppe_verdict (verdict)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS ppe_details (
  detail_id INT AUTO_INCREMENT PRIMARY KEY,
  scan_id INT NOT NULL UNIQUE,
  helmet BOOLEAN NOT NULL DEFAULT FALSE,
  vest BOOLEAN NOT NULL DEFAULT FALSE,
  goggles BOOLEAN NOT NULL DEFAULT FALSE,
  mask BOOLEAN NOT NULL DEFAULT FALSE,
  gloves BOOLEAN NOT NULL DEFAULT FALSE,
  CONSTRAINT fk_ppe_details_scan FOREIGN KEY (scan_id)
    REFERENCES ppe_records(scan_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS settings (
  setting_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL UNIQUE,
  camera_index INT NOT NULL DEFAULT 0,
  theme ENUM('Dark','Light') NOT NULL DEFAULT 'Dark',
  notifications BOOLEAN NOT NULL DEFAULT TRUE,
  CONSTRAINT fk_settings_user FOREIGN KEY (user_id)
    REFERENCES users(user_id) ON DELETE CASCADE ON UPDATE CASCADE
) ENGINE=InnoDB;

CREATE OR REPLACE VIEW attendance_history AS
SELECT a.attendance_id, u.fullname, u.username, u.id_no,
       a.attendance_date, a.time_in, a.time_out, a.status
FROM attendance a JOIN users u ON u.user_id=a.user_id;

CREATE OR REPLACE VIEW ppe_scan_history AS
SELECT p.scan_id, u.fullname, u.username, u.id_no, p.scan_date,
       p.verdict, p.total_detected, p.total_required, p.missing_items,
       d.helmet, d.vest, d.goggles, d.mask, d.gloves, p.image_path
FROM ppe_records p
JOIN users u ON u.user_id=p.user_id
LEFT JOIN ppe_details d ON d.scan_id=p.scan_id;

-- Check installation:
SHOW TABLES;
