-- Remote Bhi - PostgreSQL 16 Database Schema (Phase 1)
-- Compliant with DPDP Act 2023 & Google Play Privacy Requirements

CREATE EXTENSION IF NOT EXISTS "pgcrypto";

CREATE TABLE rb_users (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    password VARCHAR(128) NOT NULL,
    last_login TIMESTAMPTZ NULL,
    is_superuser BOOLEAN NOT NULL DEFAULT FALSE,
    email VARCHAR(254) UNIQUE NULL,
    phone_number VARCHAR(20) UNIQUE NULL,
    role VARCHAR(20) NOT NULL DEFAULT 'USER',
    is_email_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_phone_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    is_staff BOOLEAN NOT NULL DEFAULT FALSE,
    is_blocked BOOLEAN NOT NULL DEFAULT FALSE,
    blocked_reason TEXT NOT NULL DEFAULT '',
    is_deleted BOOLEAN NOT NULL DEFAULT FALSE,
    deleted_at TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT chk_user_identifier CHECK (email IS NOT NULL OR phone_number IS NOT NULL OR is_deleted = TRUE)
);

CREATE TABLE rb_user_profiles (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID UNIQUE NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    full_name VARCHAR(150) NOT NULL DEFAULT '',
    avatar_url VARCHAR(200) NOT NULL DEFAULT '',
    preferred_language VARCHAR(10) NOT NULL DEFAULT 'en',
    theme_preference VARCHAR(10) NOT NULL DEFAULT 'SYSTEM',
    dpdp_consent_given BOOLEAN NOT NULL DEFAULT FALSE,
    dpdp_consent_timestamp TIMESTAMPTZ NULL,
    privacy_policy_version VARCHAR(20) NOT NULL DEFAULT '',
    terms_version VARCHAR(20) NOT NULL DEFAULT '',
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_otp_verifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    identifier VARCHAR(255) NOT NULL,
    channel VARCHAR(10) NOT NULL,
    purpose VARCHAR(20) NOT NULL,
    otp_hash VARCHAR(64) NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    attempts SMALLINT NOT NULL DEFAULT 0,
    max_attempts SMALLINT NOT NULL DEFAULT 5,
    is_used BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_otp_lookup ON rb_otp_verifications (identifier, purpose, is_used);

CREATE TABLE rb_registered_devices (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    device_uuid VARCHAR(128) NOT NULL,
    device_name VARCHAR(120) NOT NULL,
    platform VARCHAR(20) NOT NULL DEFAULT 'ANDROID',
    manufacturer VARCHAR(80) NOT NULL DEFAULT '',
    model VARCHAR(80) NOT NULL DEFAULT '',
    os_version VARCHAR(40) NOT NULL DEFAULT '',
    app_version VARCHAR(30) NOT NULL DEFAULT '',
    fcm_token TEXT NOT NULL DEFAULT '',
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    last_seen_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (user_id, device_uuid)
);

CREATE TABLE rb_login_history (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NULL REFERENCES rb_users(id) ON DELETE SET NULL,
    identifier_attempted VARCHAR(255) NOT NULL,
    device_id UUID NULL REFERENCES rb_registered_devices(id) ON DELETE SET NULL,
    login_method VARCHAR(20) NOT NULL DEFAULT 'PASSWORD',
    ip_address INET NULL,
    user_agent TEXT NOT NULL DEFAULT '',
    success BOOLEAN NOT NULL DEFAULT FALSE,
    failure_reason VARCHAR(255) NOT NULL DEFAULT '',
    is_suspicious BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_connection_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    code VARCHAR(6) NOT NULL,
    owner_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    device_id UUID NOT NULL REFERENCES rb_registered_devices(id) ON DELETE CASCADE,
    status VARCHAR(15) NOT NULL DEFAULT 'ACTIVE',
    expires_at TIMESTAMPTZ NOT NULL,
    failed_attempts SMALLINT NOT NULL DEFAULT 0,
    locked_until TIMESTAMPTZ NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX idx_conn_code ON rb_connection_codes (code, status);

CREATE TABLE rb_support_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    connection_code_id UUID UNIQUE NULL REFERENCES rb_connection_codes(id) ON DELETE SET NULL,
    host_user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    host_device_id UUID NOT NULL REFERENCES rb_registered_devices(id) ON DELETE CASCADE,
    helper_user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    helper_device_id UUID NULL REFERENCES rb_registered_devices(id) ON DELETE SET NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    resolution_quality VARCHAR(10) NOT NULL DEFAULT 'AUTO',
    started_at TIMESTAMPTZ NULL,
    ended_at TIMESTAMPTZ NULL,
    end_reason VARCHAR(255) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_consent_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    session_id UUID NULL REFERENCES rb_support_sessions(id) ON DELETE SET NULL,
    consent_type VARCHAR(30) NOT NULL,
    granted BOOLEAN NOT NULL DEFAULT TRUE,
    policy_version VARCHAR(20) NOT NULL DEFAULT '',
    ip_address INET NULL,
    device_info VARCHAR(255) NOT NULL DEFAULT '',
    recorded_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_file_transfers (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id UUID NOT NULL REFERENCES rb_support_sessions(id) ON DELETE CASCADE,
    sender_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    receiver_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    file_name VARCHAR(255) NOT NULL,
    mime_type VARCHAR(120) NOT NULL,
    file_size_bytes BIGINT NOT NULL,
    sha256_checksum VARCHAR(64) NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    scan_status VARCHAR(15) NOT NULL DEFAULT 'PENDING',
    storage_path VARCHAR(500) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ NULL
);

CREATE TABLE rb_subscription_plans (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tier VARCHAR(20) UNIQUE NOT NULL,
    name VARCHAR(100) NOT NULL,
    price_inr NUMERIC(10, 2) NOT NULL DEFAULT 0.00,
    monthly_session_limit INTEGER NOT NULL DEFAULT 5,
    max_file_size_mb INTEGER NOT NULL DEFAULT 0,
    max_agents INTEGER NOT NULL DEFAULT 1,
    features JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE rb_subscriptions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    plan_id UUID NOT NULL REFERENCES rb_subscription_plans(id) ON DELETE RESTRICT,
    status VARCHAR(20) NOT NULL DEFAULT 'PENDING',
    starts_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    auto_renew BOOLEAN NOT NULL DEFAULT TRUE,
    razorpay_subscription_id VARCHAR(100) NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_payments (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    subscription_id UUID NULL REFERENCES rb_subscriptions(id) ON DELETE SET NULL,
    amount_inr NUMERIC(10, 2) NOT NULL,
    currency VARCHAR(5) NOT NULL DEFAULT 'INR',
    payment_method VARCHAR(20) NOT NULL DEFAULT 'UPI',
    razorpay_order_id VARCHAR(100) UNIQUE NOT NULL,
    razorpay_payment_id VARCHAR(100) NOT NULL DEFAULT '',
    razorpay_signature VARCHAR(255) NOT NULL DEFAULT '',
    status VARCHAR(20) NOT NULL DEFAULT 'CREATED',
    verified_server_side BOOLEAN NOT NULL DEFAULT FALSE,
    invoice_number VARCHAR(64) UNIQUE NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    notification_type VARCHAR(30) NOT NULL,
    title VARCHAR(150) NOT NULL,
    body TEXT NOT NULL,
    data_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    fcm_message_id VARCHAR(255) NOT NULL DEFAULT '',
    sent_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_support_agents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID UNIQUE NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    employee_id VARCHAR(50) UNIQUE NOT NULL,
    department VARCHAR(80) NOT NULL DEFAULT 'Technical Support',
    is_verified BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    max_concurrent_sessions SMALLINT NOT NULL DEFAULT 3,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_admin_audit_logs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    admin_user_id UUID NULL REFERENCES rb_users(id) ON DELETE SET NULL,
    action VARCHAR(100) NOT NULL,
    target_type VARCHAR(50) NOT NULL,
    target_id VARCHAR(100) NOT NULL,
    reason TEXT NOT NULL DEFAULT '',
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    ip_address INET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE rb_abuse_reports (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    reporter_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    reported_user_id UUID NOT NULL REFERENCES rb_users(id) ON DELETE CASCADE,
    session_id UUID NULL REFERENCES rb_support_sessions(id) ON DELETE SET NULL,
    category VARCHAR(80) NOT NULL,
    description TEXT NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'OPEN',
    reviewed_by_id UUID NULL REFERENCES rb_users(id) ON DELETE SET NULL,
    resolution_notes TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    resolved_at TIMESTAMPTZ NULL
);
