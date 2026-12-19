# Remote Bhi — Phase 1 (Architecture, Database Schema & Authentication)

Consent-first Android-to-Android Remote Access and Technical Support platform.

## Quick Start (Backend)

```bash
cd backend
cp .env.example .env
pip install -r requirements.txt
python manage.py migrate
python manage.py test apps.accounts -v 2
python manage.py runserver
```

Swagger UI is available at `http://127.0.0.1:8000/api/docs/`.
