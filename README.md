# BizNexa FastAPI backend

## Setup

1. Create a PostgreSQL database named `biznexa`.
2. Copy `.env.example` to `.env`.
3. Set `DATABASE_URL` and `CORS_ORIGINS`.
4. Install dependencies:

```bash
pip install -r requirements.txt
```

5. Start locally:

```bash
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: `http://127.0.0.1:8000/docs`

## Tables

`enquiries` stores quote requests, contact requests and assessment submissions. Payload fields are stored as PostgreSQL JSONB.

## Production notes

- Use a managed PostgreSQL database and TLS.
- Use Alembic migrations.
- Replace in-memory rate limiting with Redis or a gateway.
- Add email notifications/CRM integration.
- Add admin authentication before creating any enquiry-management screen.
- Configure backups, monitoring and log retention.
- Use a secret manager/environment variables; never commit `.env`.
- Review privacy and data-protection obligations before launch.
