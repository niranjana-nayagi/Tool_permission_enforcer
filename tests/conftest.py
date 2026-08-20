"""
Test configuration for pytest.
"""
import pytest
import os
import tempfile
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Set test environment variable
os.environ["TESTING"] = "true"

# Import first to ensure models are registered
from app import models
from app.database import Base, get_db, engine, SessionLocal
from app.main import app


@pytest.fixture(scope="function")
def db_session():
    """Create a test database session using file-based SQLite for proper isolation."""
    # Create a temporary database file for each test
    temp_db = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
    temp_db.close()
    
    test_db_url = f"sqlite:///{temp_db.name}"
    test_engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    
    # Create all tables for this test
    Base.metadata.create_all(bind=test_engine)
    db = TestingSessionLocal()
    
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=test_engine)
        # Clean up temp file
        import os
        try:
            os.unlink(temp_db.name)
        except:
            pass


@pytest.fixture(scope="function")
def client(db_session):
    """Create a test client with database override."""
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    
    from fastapi.testclient import TestClient
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()