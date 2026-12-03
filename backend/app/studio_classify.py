RULES = {
    "bomber": ["bomber", "ma-1", "ma1", "항공점퍼", "봄버"],
    "leather": ["leather", "가죽"],
    "tee": ["t-shirt", "tshirt", "티셔츠"],
    "hoodie": ["hoodie", "후드"],
    "hat": ["hat", "cap", "모자"],
    "bag": ["bag", "가방", "백팩"],
}

COLLECTIONS = {
    "bomber": ["bomber-jackets", "jackets", "men"],
    "leather": ["leather-jackets", "jackets", "men"],
    "tee": ["t-shirts", "men"],
    "hoodie": ["hoodies-sweatshirts", "men"],
    "hat": ["hats", "accessories"],
    "bag": ["bags", "accessories"],
}

DEPARTMENTS = {
    "women": ["women", "여성"],
    "kids": ["kids", "아동", "키즈"],
    "heritage": ["heritage", "헤리티지"],
    "outlet": ["outlet", "아울렛"],
}


def families(text: str) -> set[str]:
    lowered = text.lower()
    return {name for name, words in RULES.items() if any(word in lowered for word in words)}


def propose_collections(title: str, color: str | None, material: str | None) -> dict:
    text = " ".join(part for part in (title, color or "", material or "") if part)
    found = families(text)
    lowered = text.lower()
    department = next((handle for handle, words in DEPARTMENTS.items() if any(word in lowered for word in words)), None)
    handles: list[str] = []
    reasons: list[str] = []
    for name in sorted(found):
        picks = list(COLLECTIONS[name])
        if name == "bomber" and department == "women":
            picks = ["womens-bomber-jackets", "women"]
        elif name == "bomber" and department == "kids":
            picks = ["kids-jackets", "kids"]
        elif department in {"women", "kids", "heritage", "outlet"} and department not in picks:
            picks.append(department)
        for handle in picks:
            if handle not in handles:
                handles.append(handle)
        reasons.append(f"상품명 규칙으로 {name} 계열을 제안했습니다. 이미지 모델은 사용하지 않았습니다.")
    if department and department not in handles:
        handles.append(department)
        reasons.append(f"상품명에서 {department} 구분을 찾았습니다.")
    uncertain = not found or (bool(found) and department is None and "hat" not in found and "bag" not in found)
    if uncertain and found:
        reasons.append("성별이 없어 남성 컬렉션 제안은 확정이 아닙니다.")
    return {
        "handles": handles,
        "reasons": reasons or ["상품명에서 49개 컬렉션에 해당하는 유형을 찾지 못했습니다."],
        "uncertain": uncertain,
        "imageClassificationComplete": False,
        "accuracy": None,
        "basis": "keyword-rules",
    }
