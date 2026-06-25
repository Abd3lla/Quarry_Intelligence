import os
from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base
from sqlalchemy.orm import sessionmaker

# Fallback to local file if DATABASE_URL environment variable isn't set
SQLALCHEMY_DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:////app/data/quarry_app.db")

# Ensure the directory exists if it's a file path inside a relative or absolute folder
if SQLALCHEMY_DATABASE_URL.startswith("sqlite:////"):
    db_dir = os.path.dirname(SQLALCHEMY_DATABASE_URL.replace("sqlite:////", "/"))
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

engine = create_engine(
    # SQLite requires check_same_thread=False for multi-threaded async apps like FastAPI
    SQLALCHEMY_DATABASE_URL, 
    connect_args={"check_same_thread": False} if SQLALCHEMY_DATABASE_URL.startswith("sqlite") else {}
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()