# Remote Bhi — Production Deployment & Legal Compliance Guide

## 1. Production Stack
1. **Database & Redis**: Start PostgreSQL 16 and Redis 7 via `database/docker-compose.yml`.
2. **Backend (ASGI via Daphne)**:
   ```bash
   export USE_SQLITE=False
   export DJANGO_DEBUG=False
   python manage.py migrate
   python manage.py collectstatic --noinput
   daphne -b 0.0.0.0 -p 8000 config.asgi:application
   ```
3. **Coturn STUN/TURN Server**: Deploy `signaling-server/turnserver.conf` behind TLS/DTLS with `static-auth-secret` matching `TURN_CREDENTIAL`.
4. **Admin Dashboard**:
   ```bash
   cd admin-dashboard
   npm install
   npm run build
   ```
   Serve `dist/` behind Nginx with HTTPS.

## 2. DPDP Act 2023 & Google Play Compliance Checklist
- **Explicit Consent**: Recorded in `rb_consent_records` (`DPDP_ACCOUNT`, `SCREEN_SHARE`, `ACCESSIBILITY_ASSIST`, `FILE_TRANSFER`, `ACCOUNT_DELETION`).
- **No Silent Capture**: Android `ScreenShareService` enforces `FOREGROUND_SERVICE_MEDIA_PROJECTION` with a persistent visible notification and Stop Sharing button.
- **No Silent Admin Viewing**: Staff/Admin APIs (`apps/admin_panel`) have zero access to WebRTC screen streams.
- **Data Deletion**: `POST /api/v1/auth/account/delete/` anonymizes PII, revokes all JWT refresh tokens, and deactivates registered devices.
- **Server-Side Payment Verification**: Razorpay orders are verified via HMAC-SHA256 in `apps/subscriptions/services.py` before activating any plan.
