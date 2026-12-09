from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from app.config import DATABASE_URL
from app.models import Base, Category

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(
    bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
)

DEFAULT_CATEGORIES = [
    ("Food", "expense"),
    ("Transport", "expense"),
    ("Bills", "expense"),
    ("Shopping", "expense"),
    ("Health", "expense"),
    ("Other Expense", "expense"),
    ("Salary", "income"),
    ("Freelance", "income"),
    ("Bonus", "income"),
    ("Other Income", "income"),
]

_db_initialized = False


def init_db() -> None:
    global _db_initialized
    if _db_initialized:
        return
    Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        existing = db.scalars(
            select(Category).where(Category.user_id.is_(None))
        ).all()
        if not existing:
            for name, cat_type in DEFAULT_CATEGORIES:
                db.add(Category(name=name, type=cat_type, user_id=None))
            db.commit()
    _db_initialized = True


def get_db():
    init_db()
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
