import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "storage" / "korea"


def save_original(data: bytes) -> dict:
    if not data:
        raise ValueError("빈 파일은 저장하지 않습니다.")
    digest = hashlib.sha256(data).hexdigest()
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / digest
    duplicate = _write_once(path, data)
    return {"sha256": digest, "storageKey": f"korea/{digest}", "byteSize": len(data), "duplicate": duplicate}


def _write_once(path: Path, data: bytes) -> bool:
    path.parent.mkdir(parents=True, exist_ok=True)
    duplicate = path.exists()
    if duplicate and path.read_bytes() != data:
        raise ValueError("원본 파일을 덮어쓰지 않습니다.")
    if not duplicate:
        path.write_bytes(data)
    if path.resolve().read_bytes() != data:
        raise ValueError("저장한 원본이 업로드 바이트와 다릅니다.")
    return duplicate


def product_root(sku: str) -> Path:
    return ROOT / "products" / sku


def save_product_original(sku: str, data: bytes) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    path = product_root(sku) / "originals" / digest
    duplicate = _write_once(path, data)
    return {"sha256": digest, "storageKey": f"korea/products/{sku}/originals/{digest}", "byteSize": len(data), "duplicate": duplicate}


def save_derived(sku: str, folder: str, name: str, data: bytes) -> str:
    path = product_root(sku) / folder / name
    _write_once(path, data)
    return f"korea/products/{sku}/{folder}/{name}"


def quarantine(data: bytes) -> str:
    digest = hashlib.sha256(data).hexdigest()
    path = ROOT / "quarantine" / digest
    _write_once(path, data)
    return f"korea/quarantine/{digest}"


def write_metadata(sku: str, payload: dict) -> None:
    path = product_root(sku) / "metadata.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def adapter_status() -> dict:
    return {
        "name": "local",
        "paidResourcesCreated": False,
        "bucket": None,
        "layout": ["products/{sku}/originals", "products/{sku}/processed", "products/{sku}/thumbnails", "products/{sku}/details", "products/{sku}/metadata.json", "quarantine"],
        "databaseLayout": ["classifications", "matches", "layouts", "versions", "learning"],
        "reason": "유료 객체 저장소는 승인 전에 개설하지 않습니다. 분류와 배치 이력은 데이터베이스에 둡니다.",
    }
