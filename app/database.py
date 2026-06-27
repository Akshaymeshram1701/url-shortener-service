"""
database.py
------------
SQLAlchemy engine/session setup. Uses SQLite by default (file-based, zero
external dependencies) so the prototype is runnable anywhere. The connection
string is overridable via the DATABASE_URL env var, which is how this would
be pointed at Postgres in a real deployment (see docs/ARCHITECTURE.md).
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./shortener.db")

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """FastAPI dependency that yields a DB session and guarantees cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
