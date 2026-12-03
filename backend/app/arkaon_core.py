import httpx

from app.config import get_settings

ENDPOINTS = {
    "analyze": "POST /v1/analyze",
    "recommend": "POST /v1/recommend",
    "audit": "POST /v1/audit",
    "proposals": "POST /v1/proposals",
}


DISCOVERY = [
    {
        "repository": "https://github.com/NurionHoldings/ARKAON-Pattern-Foundry",
        "finding": "플랫폼 화면 설계와 라이더 길안내 계약이 있습니다. 상품 분석 API는 없고 Railway 배포 상태는 failure입니다.",
        "url": "https://arkaonfoundry.netlify.app/v1/analyze",
    },
    {
        "repository": "https://github.com/NurionHoldings/arkaon_core",
        "finding": "대화형 운영 코어이며 상품 매칭·수요·수익 API가 배포되어 있지 않습니다.",
    },
    {
        "repository": "https://github.com/NurionHoldings/ARKAON_MERCHANT_CORE",
        "finding": "OpenAPI 주소는 https://api.arkaon.example/v1 이고 상품 분석 경로가 없습니다.",
        "url": "https://api.arkaon.example/health",
    },
]


def discover_core() -> dict:
    evidence = []
    for item in DISCOVERY:
        url = item.get("url")
        if not url:
            evidence.append({**item, "connected": False, "requestId": None})
            continue
        try:
            response = httpx.get(url, timeout=5.0)
            request_id = response.headers.get("x-request-id")
            evidence.append({
                "repository": item["repository"],
                "url": url,
                "connected": False,
                "status": response.status_code,
                "requestId": request_id,
                "body": response.text[:180],
            })
        except httpx.HTTPError as exc:
            evidence.append({
                "repository": item["repository"],
                "url": url,
                "connected": False,
                "error": exc.__class__.__name__,
                "requestId": None,
            })
    return {
        "connected": False,
        "productApisImplemented": False,
        "paidCall": False,
        "evidence": evidence,
        "reason": "실사용 매칭·수요·수익 API의 성공 응답이 없습니다.",
        "endpoints": {
            "analyze": "미연결",
            "classify": "미연결",
            "edit": "미연결",
            "match": "미연결",
            "layout": "미연결",
            "matching": "미연결",
            "demand": "미연결",
            "production": "미연결",
            "inventory": "미연결",
            "profit": "미연결",
        },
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
