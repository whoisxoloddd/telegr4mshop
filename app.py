from pathlib import Path
import secrets
import shutil
from typing import Optional

from fastapi import FastAPI, Request, Depends, Form, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select, text
from starlette.middleware.sessions import SessionMiddleware

from database import Base, engine, SessionLocal
from models import Product, ProductImage, Review, LivePhoto, LivePhotoImage
import config

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

Base.metadata.create_all(bind=engine)

with engine.begin() as connection:
    connection.execute(text("""
        CREATE TABLE IF NOT EXISTS shop_settings (
            id INTEGER PRIMARY KEY,
            seller_name TEXT NOT NULL DEFAULT '',
            seller_username TEXT NOT NULL DEFAULT '',
            seller_avatar TEXT NOT NULL DEFAULT '',
            seller_text TEXT NOT NULL DEFAULT '',
            channel_name TEXT NOT NULL DEFAULT '',
            channel_username TEXT NOT NULL DEFAULT '',
            channel_avatar TEXT NOT NULL DEFAULT ''
        )
    """))

    columns = {
        row[1] for row in connection.execute(text("PRAGMA table_info(shop_settings)"))
    }
    if "channel_avatar" not in columns:
        connection.execute(text(
            "ALTER TABLE shop_settings ADD COLUMN channel_avatar TEXT NOT NULL DEFAULT ''"
        ))

    existing = connection.execute(
        text("SELECT id FROM shop_settings WHERE id = 1")
    ).first()

    if not existing:
        connection.execute(
            text("""
                INSERT INTO shop_settings (
                    id,
                    seller_name,
                    seller_username,
                    seller_avatar,
                    seller_text,
                    channel_name,
                    channel_username,
                    channel_avatar
                )
                VALUES (
                    1,
                    :seller_name,
                    :seller_username,
                    :seller_avatar,
                    :seller_text,
                    :channel_name,
                    :channel_username,
                    :channel_avatar
                )
            """),
            {
                "seller_name": getattr(config, "SELLER_NAME", ""),
                "seller_username": getattr(config, "SELLER_USERNAME", ""),
                "seller_avatar": getattr(config, "SELLER_AVATAR", ""),
                "seller_text": getattr(config, "SELLER_TEXT", ""),
                "channel_name": getattr(config, "CHANNEL_NAME", ""),
                "channel_username": getattr(config, "CHANNEL_USERNAME", ""),
                "channel_avatar": getattr(config, "CHANNEL_AVATAR", ""),
            },
        )


def get_shop_settings() -> dict:
    with engine.begin() as connection:
        row = connection.execute(
            text("""
                SELECT
                    seller_name,
                    seller_username,
                    seller_avatar,
                    seller_text,
                    channel_name,
                    channel_username,
                    channel_avatar
                FROM shop_settings
                WHERE id = 1
            """)
        ).mappings().first()

    if not row:
        return {
            "seller_name": "",
            "seller_username": "",
            "seller_avatar": "",
            "seller_text": "",
            "channel_name": "",
            "channel_username": "",
            "channel_avatar": "",
        }

    return dict(row)

app = FastAPI(title="Telegram Shop")
app.add_middleware(SessionMiddleware, secret_key=secrets.token_hex(32))
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

def require_admin(request: Request):
    if not request.session.get("admin"):
        raise HTTPException(status_code=401)
    return True

def save_upload(upload: UploadFile, prefix: str) -> str:
    suffix = Path(upload.filename or "").suffix.lower()
    if suffix not in {".jpg", ".jpeg", ".png", ".webp"}:
        suffix = ".jpg"
    filename = f"{prefix}_{secrets.token_hex(10)}{suffix}"
    target = UPLOAD_DIR / filename
    with target.open("wb") as f:
        shutil.copyfileobj(upload.file, f)
    return f"/static/uploads/{filename}"

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse("index.html", {
        "request": request,
        "public_url": config.PUBLIC_URL,
    })

@app.get("/api/products")
def api_products(
    brand: Optional[str] = None,
    availability: Optional[str] = None,
    db: Session = Depends(get_db),
):
    stmt = (
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.active == True)
        .order_by(Product.created_at.desc())
    )
    if brand:
        stmt = stmt.where(Product.brand == brand)
    if availability and availability != "all":
        stmt = stmt.where(Product.availability == availability)
    products = db.scalars(stmt).all()
    return [
        {
            "id": p.id,
            "brand": p.brand,
            "name": p.name,
            "price": p.price,
            "availability": p.availability,
            "order_status": p.order_status,
            "sizes": [x.strip() for x in p.sizes.split(",") if x.strip()],
            "available_sizes": [x.strip() for x in p.available_sizes.split(",") if x.strip()],
            "delivery_time": p.delivery_time,
            "description": p.description,
            "measurements": p.measurements,
            "seller_url": p.seller_url,
            "views": p.views,
            "images": [i.path for i in p.images],
        }
        for p in products
    ]

@app.get("/api/products/{product_id}")
def api_product(product_id: int, db: Session = Depends(get_db)):
    p = db.scalar(
        select(Product).options(selectinload(Product.images)).where(Product.id == product_id)
    )
    if not p or not p.active:
        raise HTTPException(404)
    p.views += 1
    db.commit()
    return {
        "id": p.id,
        "brand": p.brand,
        "name": p.name,
        "price": p.price,
        "availability": p.availability,
        "order_status": p.order_status,
        "sizes": [x.strip() for x in p.sizes.split(",") if x.strip()],
        "available_sizes": [x.strip() for x in p.available_sizes.split(",") if x.strip()],
        "delivery_time": p.delivery_time,
        "description": p.description,
        "measurements": p.measurements,
        "seller_url": p.seller_url,
        "views": p.views,
        "images": [i.path for i in p.images],
    }

@app.get("/api/brands")
def api_brands(db: Session = Depends(get_db)):
    rows = db.scalars(select(Product.brand).where(Product.active == True)).all()
    return sorted({x for x in rows if x})

@app.get("/api/reviews")
def api_reviews(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Review).where(Review.active == True).order_by(Review.created_at.desc())
    ).all()
    return [{"id": r.id, "title": r.title, "image": r.image_path, "date": r.published_date} for r in rows]

@app.get("/api/live-photos")
def api_live_photos(db: Session = Depends(get_db)):
    rows = db.scalars(
        select(LivePhoto).options(selectinload(LivePhoto.images))
        .where(LivePhoto.active == True)
        .order_by(LivePhoto.created_at.desc())
    ).all()
    return [{"id": r.id, "title": r.title, "images": [i.path for i in r.images]} for r in rows]

@app.get("/api/settings")
def api_settings():
    settings = get_shop_settings()

    def tg_url(username: str):
        username = (username or "").strip()
        if not username:
            return ""
        if username.startswith("http://") or username.startswith("https://"):
            return username
        return "https://t.me/" + username.lstrip("@")

    return {
        "seller_name": settings["seller_name"],
        "seller_username": settings["seller_username"],
        "seller_avatar": settings["seller_avatar"],
        "seller_text": settings["seller_text"],
        "seller_url": tg_url(settings["seller_username"]),
        "channel_name": settings["channel_name"],
        "channel_username": settings["channel_username"],
        "channel_avatar": settings["channel_avatar"],
        "channel_url": tg_url(settings["channel_username"]),
    }


@app.get("/admin/login", response_class=HTMLResponse)
def admin_login_page(request: Request):
    return templates.TemplateResponse("admin_login.html", {"request": request, "error": None})

@app.post("/admin/login", response_class=HTMLResponse)
def admin_login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
):
    if username == config.ADMIN_USERNAME and password == config.ADMIN_PASSWORD:
        request.session["admin"] = True
        return RedirectResponse("/admin", status_code=303)
    return templates.TemplateResponse("admin_login.html", {
        "request": request,
        "error": "Неверный логин или пароль",
    })

@app.get("/admin/logout")
def admin_logout(request: Request):
    request.session.clear()
    return RedirectResponse("/admin/login", status_code=303)

@app.get("/admin", response_class=HTMLResponse)
def admin_dashboard(request: Request, db: Session = Depends(get_db)):
    if not request.session.get("admin"):
        return RedirectResponse("/admin/login", status_code=303)
    products = db.scalars(
        select(Product).options(selectinload(Product.images)).order_by(Product.created_at.desc())
    ).all()
    reviews = db.scalars(select(Review).order_by(Review.created_at.desc())).all()
    live = db.scalars(
        select(LivePhoto).options(selectinload(LivePhoto.images)).order_by(LivePhoto.created_at.desc())
    ).all()
    return templates.TemplateResponse("admin.html", {
        "request": request,
        "products": products,
        "reviews": reviews,
        "live": live,
        "settings": get_shop_settings(),
    })

@app.post("/admin/products")
def admin_add_product(
    request: Request,
    brand: str = Form(""),
    name: str = Form(...),
    price: int = Form(0),
    availability: str = Form("in_stock"),
    order_status: str = Form("order"),
    sizes: str = Form(""),
    available_sizes: str = Form(""),
    delivery_time: str = Form(""),
    description: str = Form(""),
    measurements: str = Form(""),
    seller_url: str = Form(""),
    images: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    require_admin(request)
    product = Product(
        brand=brand.strip(),
        name=name.strip(),
        price=price,
        availability=availability,
        order_status=order_status,
        sizes=sizes.strip(),
        available_sizes=available_sizes.strip(),
        delivery_time=delivery_time.strip(),
        description=description.strip(),
        measurements=measurements.strip(),
        seller_url=seller_url.strip(),
    )
    db.add(product)
    db.flush()
    for idx, upload in enumerate(images):
        if upload.filename:
            db.add(ProductImage(product_id=product.id, path=save_upload(upload, "product"), sort_order=idx))
    db.commit()
    return RedirectResponse("/admin#products", status_code=303)


@app.get("/admin/products/{product_id}/edit", response_class=HTMLResponse)
def admin_edit_product_page(
    product_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    if not request.session.get("admin"):
        return RedirectResponse("/admin/login", status_code=303)

    product = db.scalar(
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.id == product_id)
    )
    if not product:
        raise HTTPException(404, "Товар не найден")

    return templates.TemplateResponse("admin_product_edit.html", {
        "request": request,
        "product": product,
    })


@app.post("/admin/products/{product_id}/edit")
def admin_edit_product(
    product_id: int,
    request: Request,
    brand: str = Form(""),
    name: str = Form(...),
    price: int = Form(0),
    availability: str = Form("in_stock"),
    order_status: str = Form("order"),
    sizes: str = Form(""),
    available_sizes: str = Form(""),
    delivery_time: str = Form(""),
    description: str = Form(""),
    measurements: str = Form(""),
    seller_url: str = Form(""),
    delete_image_ids: list[int] = Form(default=[]),
    new_images: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    require_admin(request)

    product = db.scalar(
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.id == product_id)
    )
    if not product:
        raise HTTPException(404, "Товар не найден")

    product.brand = brand.strip()
    product.name = name.strip()
    product.price = price
    product.availability = availability
    product.order_status = order_status
    product.sizes = sizes.strip()
    product.available_sizes = available_sizes.strip()
    product.delivery_time = delivery_time.strip()
    product.description = description.strip()
    product.measurements = measurements.strip()
    product.seller_url = seller_url.strip()

    ids_to_delete = set(delete_image_ids or [])
    if ids_to_delete:
        for image in list(product.images):
            if image.id in ids_to_delete:
                try:
                    local_path = BASE_DIR / image.path.lstrip("/")
                    if local_path.exists() and local_path.is_file():
                        local_path.unlink()
                except OSError:
                    pass
                db.delete(image)

    max_sort = max((image.sort_order for image in product.images if image.id not in ids_to_delete), default=-1)
    for offset, upload in enumerate(new_images):
        if upload.filename:
            db.add(ProductImage(
                product_id=product.id,
                path=save_upload(upload, "product"),
                sort_order=max_sort + 1 + offset,
            ))

    db.commit()
    return RedirectResponse("/admin#products", status_code=303)


@app.post("/admin/products/{product_id}/delete")
def admin_delete_product(product_id: int, request: Request, db: Session = Depends(get_db)):
    require_admin(request)
    p = db.get(Product, product_id)
    if p:
        db.delete(p)
        db.commit()
    return RedirectResponse("/admin#products", status_code=303)

@app.post("/admin/reviews")
def admin_add_review(
    request: Request,
    title: str = Form(...),
    published_date: str = Form(...),
    image: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    require_admin(request)
    db.add(Review(
        title=title.strip(),
        published_date=published_date.strip(),
        image_path=save_upload(image, "review"),
    ))
    db.commit()
    return RedirectResponse("/admin#reviews", status_code=303)

@app.post("/admin/reviews/{review_id}/delete")
def admin_delete_review(review_id: int, request: Request, db: Session = Depends(get_db)):
    require_admin(request)
    row = db.get(Review, review_id)
    if row:
        db.delete(row)
        db.commit()
    return RedirectResponse("/admin#reviews", status_code=303)

@app.post("/admin/live")
def admin_add_live(
    request: Request,
    title: str = Form(...),
    images: list[UploadFile] = File(default=[]),
    db: Session = Depends(get_db),
):
    require_admin(request)
    row = LivePhoto(title=title.strip())
    db.add(row)
    db.flush()
    for idx, upload in enumerate(images):
        if upload.filename:
            db.add(LivePhotoImage(live_photo_id=row.id, path=save_upload(upload, "live"), sort_order=idx))
    db.commit()
    return RedirectResponse("/admin#live", status_code=303)

@app.post("/admin/live/{live_id}/delete")
def admin_delete_live(live_id: int, request: Request, db: Session = Depends(get_db)):
    require_admin(request)
    row = db.get(LivePhoto, live_id)
    if row:
        db.delete(row)
        db.commit()
    return RedirectResponse("/admin#live", status_code=303)

def delete_old_upload(path: str) -> None:
    if not path or not path.startswith("/static/uploads/"):
        return
    try:
        local_path = BASE_DIR / path.lstrip("/")
        if local_path.exists() and local_path.is_file():
            local_path.unlink()
    except OSError:
        pass


@app.post("/admin/settings/seller")
def admin_save_seller_settings(
    request: Request,
    seller_name: str = Form(""),
    seller_username: str = Form(""),
    seller_text: str = Form(""),
    seller_avatar: UploadFile | None = File(default=None),
):
    require_admin(request)

    current = get_shop_settings()
    avatar_path = current.get("seller_avatar", "")

    if seller_avatar and seller_avatar.filename:
        new_avatar_path = save_upload(seller_avatar, "seller")
        delete_old_upload(avatar_path)
        avatar_path = new_avatar_path

    with engine.begin() as connection:
        connection.execute(
            text("""
                UPDATE shop_settings
                SET
                    seller_name = :seller_name,
                    seller_username = :seller_username,
                    seller_avatar = :seller_avatar,
                    seller_text = :seller_text
                WHERE id = 1
            """),
            {
                "seller_name": seller_name.strip(),
                "seller_username": seller_username.strip(),
                "seller_avatar": avatar_path,
                "seller_text": seller_text.strip(),
            },
        )

    return RedirectResponse("/admin?section=seller#seller", status_code=303)


@app.post("/admin/settings/channel")
def admin_save_channel_settings(
    request: Request,
    channel_name: str = Form(""),
    channel_username: str = Form(""),
    channel_avatar: UploadFile | None = File(default=None),
):
    require_admin(request)

    current = get_shop_settings()
    channel_avatar_path = current.get("channel_avatar", "")

    if channel_avatar and channel_avatar.filename:
        new_channel_avatar_path = save_upload(channel_avatar, "channel")
        delete_old_upload(channel_avatar_path)
        channel_avatar_path = new_channel_avatar_path

    with engine.begin() as connection:
        connection.execute(
            text("""
                UPDATE shop_settings
                SET
                    channel_name = :channel_name,
                    channel_username = :channel_username,
                    channel_avatar = :channel_avatar
                WHERE id = 1
            """),
            {
                "channel_name": channel_name.strip(),
                "channel_username": channel_username.strip(),
                "channel_avatar": channel_avatar_path,
            },
        )

    return RedirectResponse("/admin?section=channel#channel", status_code=303)


@app.post("/admin/settings")
def admin_save_all_settings(
    request: Request,
    seller_name: str = Form(""),
    seller_username: str = Form(""),
    seller_text: str = Form(""),
    channel_name: str = Form(""),
    channel_username: str = Form(""),
    seller_avatar: UploadFile | None = File(default=None),
    channel_avatar: UploadFile | None = File(default=None),
):
    require_admin(request)

    current = get_shop_settings()
    seller_avatar_path = current.get("seller_avatar", "")
    channel_avatar_path = current.get("channel_avatar", "")

    if seller_avatar and seller_avatar.filename:
        new_seller_avatar_path = save_upload(seller_avatar, "seller")
        delete_old_upload(seller_avatar_path)
        seller_avatar_path = new_seller_avatar_path

    if channel_avatar and channel_avatar.filename:
        new_channel_avatar_path = save_upload(channel_avatar, "channel")
        delete_old_upload(channel_avatar_path)
        channel_avatar_path = new_channel_avatar_path

    with engine.begin() as connection:
        connection.execute(
            text("""
                UPDATE shop_settings
                SET
                    seller_name = :seller_name,
                    seller_username = :seller_username,
                    seller_avatar = :seller_avatar,
                    seller_text = :seller_text,
                    channel_name = :channel_name,
                    channel_username = :channel_username,
                    channel_avatar = :channel_avatar
                WHERE id = 1
            """),
            {
                "seller_name": seller_name.strip(),
                "seller_username": seller_username.strip(),
                "seller_avatar": seller_avatar_path,
                "seller_text": seller_text.strip(),
                "channel_name": channel_name.strip(),
                "channel_username": channel_username.strip(),
                "channel_avatar": channel_avatar_path,
            },
        )

    return RedirectResponse("/admin?section=settings#settings", status_code=303)


@app.get("/health")
def health():
    return {"ok": True}
