def embed_text(text: str) -> list[float]:
    normalized = text.lower()

    if "authorized" in normalized or "restricted" in normalized:
        return [0.9] * 1536

    return [0.1] * 1536