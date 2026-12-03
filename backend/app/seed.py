import json
from decimal import Decimal
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Collection, ExchangeRate, PriceHistory, Product, ProductCollection, Variant


def catalog_path() -> Path:
    return Path(__file__).resolve().parents[2] / "data" / "catalog.json"


def import_catalog(db: Session) -> dict:
    catalog = json.loads(catalog_path().read_text(encoding="utf-8"))
    existing = {row.handle: row for row in db.scalars(select(Product)).all()}
    inserted = 0
    for raw in catalog["products"]:
        product = existing.get(raw["handle"])
        if product is None:
            product = Product(handle=raw["handle"])
            db.add(product)
            inserted += 1
        elif product.us_price is not None and raw.get("price") is not None and Decimal(product.us_price) != Decimal(str(raw["price"])):
            raise RuntimeError(f"본사 가격이 저장된 값과 다릅니다: {raw['handle']}")
        product.us_product_id = raw.get("id")
        product.title = raw["title"]
        product.product_type = raw.get("productType")
        product.source_url = raw.get("sourceUrl")
        product.currency = raw.get("currency") or "USD"
        product.us_price = raw.get("price")
        product.us_compare_at = raw.get("compareAtPrice")
        product.on_sale = bool(raw.get("onSale"))
        product.us_availability = raw.get("usAvailability") or "unknown"
        product.checked_at = raw.get("checkedAt")
        product.image_status = raw.get("imageStatus") or "unavailable"
        product.images = raw.get("images") or []
        product.options = raw.get("options") or []
        db.flush()
        if not product.variants:
            for item in raw.get("variants") or []:
                db.add(Variant(
                    product_id=product.id,
                    us_variant_id=item.get("id"),
                    sku=item.get("sku"),
                    title=item.get("title"),
                    option1=item.get("option1"),
                    option2=item.get("option2"),
                    option3=item.get("option3"),
                    us_price=item.get("price"),
                    us_compare_at=item.get("compareAtPrice"),
                    available=item.get("available"),
                ))
        if not db.scalars(select(PriceHistory).where(PriceHistory.product_id == product.id)).first():
            db.add(PriceHistory(
                product_id=product.id,
                us_price=raw.get("price"),
                us_compare_at=raw.get("compareAtPrice"),
                checked_at=raw.get("checkedAt"),
            ))
        for category in raw.get("categories") or []:
            collection = db.scalars(select(Collection).where(Collection.handle == category["handle"])).one_or_none()
            if collection is None:
                collection = Collection(handle=category["handle"], title=category["title"], product_count=0)
                db.add(collection)
                db.flush()
            link = db.scalars(select(ProductCollection).where(
                ProductCollection.product_id == product.id,
                ProductCollection.collection_id == collection.id,
            )).one_or_none()
            if link is None:
                db.add(ProductCollection(product_id=product.id, collection_id=collection.id))
    counts: dict[str, int] = {}
    for raw in catalog["products"]:
        for category in raw.get("categories") or []:
            counts[category["handle"]] = counts.get(category["handle"], 0) + 1
    for collection in db.scalars(select(Collection)).all():
        collection.product_count = counts.get(collection.handle, 0)
        declared = next((item for item in catalog["categories"] if item["handle"] == collection.handle), None)
        if declared and declared["productCount"] != collection.product_count:
            raise RuntimeError(f"컬렉션 상품 수가 다릅니다: {collection.handle}")
    rate = catalog["rate"]
    if not db.scalars(select(ExchangeRate).where(ExchangeRate.applied.is_(True))).first():
        db.add(ExchangeRate(
            usd_krw=rate["usdKrw"],
            as_of=rate["asOf"],
            source=rate["source"],
            publisher=rate.get("publisher"),
            note=rate.get("note"),
            applied=True,
        ))
    db.commit()
    return {"products": len(catalog["products"]), "inserted": inserted, "collections": len(counts)}
