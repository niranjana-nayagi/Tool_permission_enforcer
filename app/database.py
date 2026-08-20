"""
Database configuration.

Defaults to a local SQLite file for zero-config local development.
In production, set DATABASE_URL to a Postgres connection string
(Render/Fly/Railway/AWS RDS all provide one automatically) and the
app will use it with no code changes.
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./tool_enforcer.db")

# Render/Heroku-style URLs sometimes come as postgres:// which SQLAlchemy
# 2.x no longer accepts directly - normalize to postgresql://
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}

engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()