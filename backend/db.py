from sqlmodel import create_engine, SQLModel, Session, Field
from typing import Optional
from datetime import datetime
import os
from dotenv import load_dotenv

load_dotenv()

# ========== CONFIGURACIÓN RDS ==========
DB_USER = os.getenv("DB_USER", "postgres")
DB_PASSWORD = os.getenv("DB_PASSWORD")
DB_HOST = os.getenv("DB_HOST")
DB_PORT = os.getenv("DB_PORT", "5432")
DB_NAME = os.getenv("DB_NAME", "tiendadb")

DATABASE_URL = f"postgresql://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"

engine = create_engine(DATABASE_URL, echo=True)

# ========== MODELO PRODUCTO ==========
class Product(SQLModel, table=True):
    __tablename__ = "products"
    
    id: Optional[int] = Field(default=None, primary_key=True)
    name: str
    description: Optional[str] = None
    price: float
    stock: int
    image_url: Optional[str] = None
    categoria: Optional[str] = None  # ← Campo para filtrar por categoría
    created_at: datetime = Field(default_factory=datetime.now)

def crear_tablas():
    SQLModel.metadata.create_all(engine)

def get_session():
    with Session(engine) as session:
        yield session