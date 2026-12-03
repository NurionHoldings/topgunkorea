import httpx

from app.config import get_settings

ENDPOINTS = {
    "analyze": "POST /v1/analyze",
    "recommend": "POST /v1/recommend",
    "audit": "POST /v1/audit",
    "proposals": "POST /v1/proposals",
}


def probe_core() -> dict:
    settings = get_settings()
    base = {
        "platformId": settings.arkaon_platform_id,
        "endpoints": ENDPOINTS,
        "auth": "플랫폼별 키는 환경변수로만 받으며 응답과 저장소에 포함하지 않습니다.",
        "fallback": "본체에 연결하지 못하면 공개 상품 탐색과 로컬 사진 해시 추천을 유지합니다.",
        "paidCall": False,
    }
    url = settings.arkaon_core_url.strip()
    if not url:
        return {**base, "connected": False, "evidence": None, "reason": "아르카온 본체 주소가 없습니다."}
    headers = {"X-Platform-Id": settings.arkaon_platform_id}
    if settings.arkaon_platform_key:
        headers["Authorization"] = f"Bearer {settings.arkaon_platform_key}"
    try:
        response = httpx.get(f"{url.rstrip('/')}/health", headers=headers, timeout=2.0)
    except httpx.HTTPError as exc:
        return {
            **base,
            "connected": False,
            "evidence": {"error": exc.__class__.__name__},
            "reason": "아르카온 본체에 연결하지 못했습니다.",
        }
    connected = response.status_code == 200
    return {
        **base,
        "connected": connected,
        "evidence": {"status": response.status_code, "body": response.text[:300]},
        "reason": "본체 건강 확인 응답을 받았습니다." if connected else "본체 건강 확인이 성공 응답이 아닙니다.",
    }
