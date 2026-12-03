import base64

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


ENGINE = "arkaon-commerce-intelligence"
VERSION = "v1"


def vision_proof(payload: dict) -> bool:
    analysis = payload.get("analysis")
    models = analysis.get("models") if isinstance(analysis, dict) else None
    return bool(
        payload.get("visionModelExecuted") is True
        and payload.get("requestId")
        and isinstance(models, list)
        and models
        and all(item.get("id") and item.get("weightSha256") for item in models)
        and analysis.get("accuracy") is None
        and analysis.get("purchasable") is False
        and analysis.get("licenseProof") is False
        and analysis.get("material") == "미확인"
        and analysis.get("origin") == "미확인"
    )


def commerce_proof(payload: dict) -> bool:
    analysis = payload.get("analysis")
    return bool(
        payload.get("engine") == ENGINE
        and payload.get("version") == VERSION
        and payload.get("requestId")
        and payload.get("productImplementationHold") is True
        and isinstance(analysis, dict)
        and "visionModelExecuted" in payload
    )


def link_commerce() -> dict:
    settings = get_settings()
    url = settings.arkaon_core_url.strip().rstrip("/")
    if not url:
        return {
            "connected": False,
            "requestId": None,
            "healthIsNotAnalysis": True,
            "reason": "본체 주소가 없습니다.",
        }
    headers = {
        "X-Platform-Id": settings.arkaon_platform_id,
        "Authorization": f"Bearer {settings.arkaon_platform_key}",
        "Content-Type": "application/json",
    }
    try:
        response = httpx.post(
            f"{url}/v1/commerce/analyze",
            json={"title": "연결 확인"},
            headers=headers,
            timeout=5.0,
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {
            "connected": False,
            "requestId": None,
            "healthIsNotAnalysis": True,
            "evidence": {"error": exc.__class__.__name__},
            "reason": "상품 분석 API에 연결하지 못했습니다.",
        }
    request_id = response.headers.get("x-request-id")
    if payload.get("requestId") != request_id:
        request_id = None
    proved = response.status_code == 200 and commerce_proof(payload) and bool(request_id)
    return {
        "connected": proved,
        "engine": payload.get("engine"),
        "version": payload.get("version"),
        "requestId": request_id,
        "visionModelExecuted": payload.get("visionModelExecuted"),
        "productImplementationHold": payload.get("productImplementationHold"),
        "healthIsNotAnalysis": True,
        "status": response.status_code,
        "reason": "상품 분석 응답의 엔진 버전과 요청 번호를 확인했습니다." if proved else "건강 확인과 다른 상품 분석 응답이 아닙니다.",
    }


def match_image(title: str, image: bytes) -> dict:
    settings = get_settings()
    empty = {
        "connected": False,
        "visionModelExecuted": False,
        "published": False,
        "customerVisible": False,
        "sameProduct": False,
        "purchasable": False,
        "licenseProof": False,
        "material": "미확인",
        "origin": "미확인",
        "manualRegistration": True,
        "identityThreshold": None,
        "proposals": [],
    }
    url = settings.arkaon_core_url.strip().rstrip("/")
    if not url:
        return {**empty, "reason": "본체 주소가 없습니다. 수동 등록은 유지됩니다."}
    try:
        response = httpx.post(
            f"{url}/v1/commerce/match",
            json={"title": title, "imageBase64": base64.b64encode(image).decode("ascii")},
            headers={
                "X-Platform-Id": settings.arkaon_platform_id,
                "Authorization": f"Bearer {settings.arkaon_platform_key}",
                "Content-Type": "application/json",
            },
            timeout=120,
        )
        payload = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        return {**empty, "reason": "이미지 분석에 연결하지 못했습니다. 수동 등록은 유지됩니다.", "evidence": {"error": exc.__class__.__name__}}
    executed = response.status_code == 200 and payload.get("visionModelExecuted") is True and payload.get("published") is False
    if executed and payload.get("conflict") is True:
        return {
            **empty,
            "connected": True,
            "visionModelExecuted": True,
            "conflict": True,
            "autoMatch": False,
            "autoLayout": False,
            "operatorReview": True,
            "requestId": payload.get("requestId"),
            "reason": payload.get("reason") or "입력된 상품 유형과 이미지 분석 결과가 일치하지 않습니다.",
        }
    if not executed:
        return {**empty, "requestId": payload.get("requestId"), "reason": "모델 실행이 완료되지 않아 분석 완료로 기록하지 않습니다."}
    proposals = []
    for item in payload.get("proposals") or []:
        if item.get("sameProduct") or item.get("purchasable") or item.get("licenseProof"):
            continue
        proposals.append({
            "handle": item.get("handle"),
            "scores": item.get("scores") if isinstance(item.get("scores"), dict) else {},
            "basis": item.get("basis"),
            "slots": item.get("slots") or [],
            "sameProduct": False,
            "purchasable": False,
            "licenseProof": False,
        })
    return {
        **empty,
        "connected": True,
        "visionModelExecuted": True,
        "manualRegistration": True,
        "requestId": payload.get("requestId"),
        "blockedCount": payload.get("blockedCount"),
        "independent": payload.get("independent"),
        "reason": payload.get("reason"),
        "proposals": proposals[:4],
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
    found = link_commerce()
    return {
        **base,
        "connected": found["connected"],
        "evidence": found.get("evidence") or {"requestId": found.get("requestId"), "engine": found.get("engine")},
        "reason": found["reason"],
    }
