import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "storage" / "korea"


def save_original(data: bytes) -> dict:
    if not data:
        raise ValueError("빈 파일은 저장하지 않습니다.")
    digest = hashlib.sha256(data).hexdigest()
    ROOT.mkdir(parents=True, exist_ok=True)
    path = ROOT / digest
    duplicate = path.exists()
    if not duplicate:
        path.write_bytes(data)
    if path.resolve().read_bytes() != data:
        raise ValueError("저장한 원본이 업로드 바이트와 다릅니다.")
    return {"sha256": digest, "storageKey": f"korea/{digest}", "byteSize": len(data), "duplicate": duplicate}
