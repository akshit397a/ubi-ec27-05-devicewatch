-- =============================================================================
-- DeviceWatch — Medical Device Surveillance Intelligence Platform
-- Idempotent Reference Seed Data (PostgreSQL 16)
--
-- NOTE: Design artifact only. Apply in Phase 4 after running schema.sql.
--       Safe to execute repeatedly: uses ON CONFLICT (...) DO NOTHING.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Tracked FDA Product Codes (devices)
-- -----------------------------------------------------------------------------
INSERT INTO devices (product_code, device_name, medical_specialty, device_class, is_active)
VALUES
    ('FPA', 'Medical Device (FPA)', NULL, NULL, TRUE),
    ('LRO', 'Medical Device (LRO)', NULL, NULL, TRUE),
    ('JWH', 'Medical Device (JWH)', NULL, NULL, TRUE),
    ('JAK', 'Medical Device (JAK)', NULL, NULL, TRUE),
    ('DQY', 'Medical Device (DQY)', NULL, NULL, TRUE)
ON CONFLICT (product_code) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 2. RBAC Roles (roles)
-- -----------------------------------------------------------------------------
INSERT INTO roles (name, description)
VALUES
    ('analyst',  'Explores FDA data, runs RAG queries, triggers agent draft briefings, and submits drafts for review.'),
    ('reviewer', 'All analyst permissions plus failure-mode label review, audit log inspection, and briefing approve/reject/publish.'),
    ('admin',    'All reviewer permissions plus user and role management.')
ON CONFLICT (name) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 3. Initial Failure-Mode Taxonomy (failure_modes)
--    Matches docs/ai-ml/classification_design.md
-- -----------------------------------------------------------------------------
INSERT INTO failure_modes (code, name, description, is_active)
VALUES
    ('POWER_BATTERY',         'Power / Battery Failure',         'Battery drain, failure to charge, sudden shutdown, or power loss.', TRUE),
    ('SOFTWARE_FIRMWARE',     'Software / Firmware Defect',      'Freeze, reboot loop, error code, firmware crash, or wrong calculation.', TRUE),
    ('SENSOR_ACCURACY',       'Sensor / Measurement Error',      'Inaccurate reading, drift, calibration failure, or false low/high value.', TRUE),
    ('ALARM_ALERT',           'Alarm / Notification Failure',    'Silent alarm, missed alert, or delayed notification.', TRUE),
    ('MECHANICAL_STRUCTURAL', 'Mechanical / Physical Damage',    'Crack, fracture, broken clip or housing, detached part, or leak.', TRUE),
    ('ELECTRICAL_SHORT',      'Electrical / Thermal Issue',      'Spark, overheating, burn, short circuit, or shock.', TRUE),
    ('CONNECTIVITY_COMM',     'Connectivity / Communication',    'Bluetooth drop, signal loss, or failed data transmission.', TRUE),
    ('PACKAGING_LABELING',    'Packaging / Labeling Defect',     'Missing label, damaged sterile barrier, or wrong IFU.', TRUE),
    ('USE_ERROR_OPERATOR',    'Use / Operator Error',            'Misuse, setup error, or wrong setting entered by user or clinician.', TRUE),
    ('UNKNOWN_OTHER',         'Unknown / Ambiguous',             'Insufficient detail, missing narrative, or outside taxonomy.', TRUE)
ON CONFLICT (code) DO NOTHING;

-- -----------------------------------------------------------------------------
-- 4. Verification Queries (run after seeding in Phase 4)
--    Expected counts: 5 devices, 3 roles, 10 failure_modes
-- -----------------------------------------------------------------------------
SELECT product_code, device_name, is_active
FROM devices
ORDER BY product_code;

SELECT name, description
FROM roles
ORDER BY name;

SELECT code, name, is_active
FROM failure_modes
ORDER BY code;
