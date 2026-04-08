from fastapi import FastAPI, Depends, HTTPException, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, HTMLResponse
from sqlmodel import Session, select
from typing import List, Optional
from contextlib import asynccontextmanager
from datetime import datetime
import os
import uuid
import boto3
from botocore.exceptions import ClientError

from db import crear_tablas, get_session, Product

# ========== CONFIGURACIÓN S3 ==========
S3_BUCKET = os.getenv("S3_BUCKET", "tienda-imagenes-anderson")
S3_REGION = os.getenv("S3_REGION", "us-east-1")
s3_client = boto3.client("s3", region_name=S3_REGION)

def upload_image_to_s3(file_content, filename):
    try:
        extension = filename.split('.')[-1].lower()
        unique_filename = f"productos/{uuid.uuid4()}.{extension}"
        s3_client.put_object(
            Bucket=S3_BUCKET,
            Key=unique_filename,
            Body=file_content,
            ContentType=f"image/{extension}"
        )
        return f"https://{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/{unique_filename}"
    except ClientError as e:
        print(f"Error subiendo imagen: {e}")
        return None

def delete_image_from_s3(image_url):
    try:
        if image_url and S3_BUCKET in image_url:
            key = image_url.split(f"{S3_BUCKET}.s3.{S3_REGION}.amazonaws.com/")[-1]
            s3_client.delete_object(Bucket=S3_BUCKET, Key=key)
    except ClientError as e:
        print(f"Error eliminando imagen: {e}")

# ========== INICIALIZAR ==========
@asynccontextmanager
async def lifespan(app: FastAPI):
    crear_tablas()
    print("✅ Base de datos RDS conectada")
    print(f"✅ S3 Bucket: {S3_BUCKET}")
    yield

app = FastAPI(lifespan=lifespan)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ========== SERVIR ARCHIVOS ESTÁTICOS (IMÁGENES LOCALES) ==========
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")
IMAGENES_DIR = os.path.join(FRONTEND_DIR, "imagenes")

if os.path.exists(IMAGENES_DIR):
    app.mount("/imagenes", StaticFiles(directory=IMAGENES_DIR), name="imagenes")
    print("✅ Imágenes locales montadas en /imagenes")

# ========== ENDPOINTS PRODUCTOS ==========
@app.get("/api/products", response_model=List[Product])
def listar_productos(session: Session = Depends(get_session)):
    productos = session.exec(select(Product)).all()
    return productos

@app.get("/api/products/{product_id}")
def obtener_producto(product_id: int, session: Session = Depends(get_session)):
    producto = session.get(Product, product_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    return producto

@app.post("/api/products")
async def crear_producto(
    name: str = Form(...),
    description: str = Form(None),
    price: float = Form(...),
    stock: int = Form(...),
    image_url: str = Form(None),  # Para imágenes locales
    categoria: str = Form(None),
    image: UploadFile = File(None),  # Para imágenes subidas a S3
    session: Session = Depends(get_session)
):
    # Priorizar imagen subida a S3, si no, usar image_url local
    final_image_url = image_url
    if image:
        final_image_url = upload_image_to_s3(await image.read(), image.filename)
    
    producto = Product(
        name=name,
        description=description,
        price=price,
        stock=stock,
        image_url=final_image_url,
        categoria=categoria
    )
    session.add(producto)
    session.commit()
    session.refresh(producto)
    return producto

@app.put("/api/products/{product_id}")
async def actualizar_producto(
    product_id: int,
    name: Optional[str] = Form(None),
    description: Optional[str] = Form(None),
    price: Optional[float] = Form(None),
    stock: Optional[int] = Form(None),
    image_url: Optional[str] = Form(None),
    categoria: Optional[str] = Form(None),
    image: UploadFile = File(None),
    session: Session = Depends(get_session)
):
    producto = session.get(Product, product_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    
    if name:
        producto.name = name
    if description is not None:
        producto.description = description
    if price:
        producto.price = price
    if stock:
        producto.stock = stock
    if categoria:
        producto.categoria = categoria
    if image_url:
        producto.image_url = image_url
    if image:
        if producto.image_url and S3_BUCKET in str(producto.image_url):
            delete_image_from_s3(producto.image_url)
        producto.image_url = upload_image_to_s3(await image.read(), image.filename)
    
    session.commit()
    session.refresh(producto)
    return producto

@app.delete("/api/products/{product_id}")
def eliminar_producto(product_id: int, session: Session = Depends(get_session)):
    producto = session.get(Product, product_id)
    if not producto:
        raise HTTPException(status_code=404, detail="Producto no encontrado")
    
    if producto.image_url and S3_BUCKET in str(producto.image_url):
        delete_image_from_s3(producto.image_url)
    
    session.delete(producto)
    session.commit()
    return {"message": "Producto eliminado correctamente"}

# ========== ENDPOINTS PEDIDOS (para el carrito) ==========
@app.post("/api/pedidos")
async def crear_pedido(
    cliente_nombre: str = Form(...),
    cliente_email: str = Form(...),
    cliente_direccion: str = Form(...),
    items: str = Form(...),  # JSON string
    session: Session = Depends(get_session)
):
    import json
    items_list = json.loads(items)
    
    total = 0
    for item in items_list:
        producto = session.get(Product, item["producto_id"])
        if producto and producto.stock >= item["cantidad"]:
            total += producto.price * item["cantidad"]
            producto.stock -= item["cantidad"]
        else:
            raise HTTPException(400, f"Stock insuficiente para {producto.name if producto else 'producto'}")
    
    session.commit()
    return {"pedido_id": 1, "total": total, "mensaje": "Pedido creado"}

# ========== SERVIR FRONTEND ==========
@app.get("/", response_class=HTMLResponse)
async def servir_frontend():
    index_path = os.path.join(FRONTEND_DIR, "index.html")
    if os.path.exists(index_path):
        with open(index_path, "r", encoding="utf-8") as f:
            return HTMLResponse(content=f.read())
    return HTMLResponse(content="<h1>Frontend no encontrado</h1>", status_code=404)

@app.get("/health")
def health_check():
    return {"status": "OK", "database": "RDS", "s3": S3_BUCKET}