from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, ConfigDict, EmailStr, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import DateTime, Integer, String, create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.pool import NullPool
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, sessionmaker


class Settings(BaseSettings):
    app_name: str = "BizNexa API"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://postgres:change_me@localhost:5432/biznexa"
    cors_origins: str = "https://accounting.sarathtaj.workers.dev,http://localhost:5500,http://127.0.0.1:5500"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()


class Base(DeclarativeBase):
    pass


class Enquiry(Base):
    __tablename__ = "enquiries"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    reference: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    enquiry_type: Mapped[str] = mapped_column(String(30), index=True)
    name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    email: Mapped[str | None] = mapped_column(String(180), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    business_name: Mapped[str | None] = mapped_column(String(160), nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


# Cloudflare injects the Hyperdrive binding into each ASGI request scope.
# Build the SQLAlchemy engine lazily from that binding; never put credentials in source.
_engine = None
_schema_ready = False
_db_lock = asyncio.Lock()

def get_engine(request: Request):
    global _engine
    env = request.scope.get("env")
    if env is None or not hasattr(env, "HYPERDRIVE"):
        raise HTTPException(status_code=503, detail="Database binding HYPERDRIVE is not available.")
    hd = env.HYPERDRIVE
    # Engine creation is called from ensure_schema/save_enquiry while the
    # async database lock is already held. Do not use asyncio.Lock with a
    # synchronous "with" statement.
    if _engine is None:
        url = URL.create(
            drivername="postgresql+psycopg",
            username=hd.user,
            password=hd.password,
            host=hd.host,
            port=int(hd.port),
            database=hd.database,
        )
        _engine = create_engine(
            url,
            poolclass=NullPool,
            connect_args={"sslmode": "disable"},
        )
    return _engine

def ensure_schema(request: Request) -> None:
    global _schema_ready
    if not _schema_ready:
        Base.metadata.create_all(bind=get_engine(request))
        _schema_ready = True


async def save_enquiry(request: Request, enquiry_type: str, payload: dict[str, Any], name=None, email=None, phone=None, business_name=None):
    # Cloudflare Python Workers require synchronous database operations to be
    # serialized. The asyncio lock protects engine/schema/session operations.
    async with _db_lock:
        ensure_schema(request)
        reference = f"BNX-{uuid.uuid4().hex[:10].upper()}"
        SessionLocal = sessionmaker(bind=get_engine(request), autoflush=False, autocommit=False)
        with SessionLocal() as db:
            record = Enquiry(
                reference=reference,
                enquiry_type=enquiry_type,
                name=name,
                email=str(email) if email else None,
                phone=phone,
                business_name=business_name,
                payload=payload,
            )
            db.add(record)
            db.commit()
        return reference


class QuoteRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    business_name: str | None = Field(default=None, max_length=160)
    email: EmailStr
    phone: str | None = Field(default=None, max_length=40)
    business_type: str = Field(min_length=2, max_length=100)
    locations: str = Field(default="1", max_length=20)
    service: str = Field(min_length=2, max_length=150)
    message: str | None = Field(default=None, max_length=2000)
    consent: bool
    website: str | None = Field(default=None, max_length=200)


class ContactRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    message: str = Field(min_length=5, max_length=2000)
    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=200)


class AssessmentRequest(BaseModel):
    score: int = Field(ge=0, le=16)
    band: str = Field(min_length=2, max_length=100)
    answers: dict[str, str] = Field()
    website: str | None = Field(default=None, max_length=200)


app = FastAPI(title=settings.app_name, version="1.0.0", description="BizNexa public enquiry API")

origins = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

# Basic in-memory rate limiting for starter/demo use only.
# Replace with Redis or an API gateway rate limit for production.
_hits: dict[str, list[float]] = {}


def enforce_rate_limit(request: Request, limit: int = 12, window_seconds: int = 3600) -> None:
    client_ip = request.client.host if request.client else "unknown"
    now = time.time()
    recent = [stamp for stamp in _hits.get(client_ip, []) if now - stamp < window_seconds]
    if len(recent) >= limit:
        raise HTTPException(status_code=429, detail="Too many requests. Please try again later.")
    recent.append(now)
    _hits[client_ip] = recent


@app.get("/api/health")
def health():
    return {"status": "ok", "service": settings.app_name, "environment": settings.environment}
@app.get("/api/db-health")
async def db_health(request: Request):
    try:
        async with _db_lock:
            engine = get_engine(request)

            with engine.connect() as connection:
                result = connection.execute(
                    text("SELECT current_database(), CURRENT_TIMESTAMP")
                ).one()

            return {
                "status": "connected",
                "database": result[0],
                "server_time": result[1].isoformat()
            }

    except HTTPException:
        raise

    except Exception as exc:
        print(f"DB HEALTH ERROR: {type(exc).__name__}: {exc}")

        raise HTTPException(
            status_code=503,
            detail={
                "message": "Database connection failed",
                "error_type": type(exc).__name__,
                "error": str(exc)[:500]
            }
        )

    
@app.post("/api/quotes", status_code=201)
async def create_quote(data: QuoteRequest, request: Request):
    enforce_rate_limit(request)
    if data.website:
        # Honeypot field: quietly accept bot submissions without storing them.
        return {"status": "received", "reference": "BNX-RECEIVED"}
    if not data.consent:
        raise HTTPException(status_code=400, detail="Consent is required before submitting an enquiry.")
    payload = data.model_dump(mode="json")
    reference = await save_enquiry(request, "quote", payload, data.name, data.email, data.phone, data.business_name)
    return {"status": "received", "reference": reference}


@app.post("/api/contacts", status_code=201)
async def create_contact(data: ContactRequest, request: Request):
    enforce_rate_limit(request)
    if data.website:
        return {"status": "received", "reference": "BNX-RECEIVED"}
    payload = data.model_dump(mode="json")
    reference = await save_enquiry(request, "contact", payload, data.name, data.email, data.phone)
    return {"status": "received", "reference": reference}


@app.post("/api/assessments", status_code=201)
async def create_assessment(data: AssessmentRequest, request: Request):
    enforce_rate_limit(request)
    if data.website:
        return {"status": "received", "reference": "BNX-RECEIVED"}
    payload = data.model_dump(mode="json")
    reference = await save_enquiry(request, "assessment", payload)
    return {"status": "received", "reference": reference}
