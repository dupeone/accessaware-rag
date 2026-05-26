def estimate_token_count(text: str) -> int:
    return len(text.split())


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 120) -> list[str]:
    cleaned = text.strip()

    if not cleaned:
        return []

    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")

    if overlap < 0:
        raise ValueError("overlap cannot be negative")

    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    chunks: list[str] = []
    start = 0

    while start < len(cleaned):
        target_end = min(start + chunk_size, len(cleaned))

        if target_end == len(cleaned):
            end = target_end
        else:
            window = cleaned[start:target_end]

            paragraph_break = window.rfind("\n\n")
            sentence_break = max(
                window.rfind(". "),
                window.rfind("? "),
                window.rfind("! "),
            )

            min_reasonable_break = int(chunk_size * 0.5)

            if paragraph_break >= min_reasonable_break:
                end = start + paragraph_break
            elif sentence_break >= min_reasonable_break:
                end = start + sentence_break + 1
            else:
                end = target_end

        chunk = cleaned[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(cleaned):
            break

        next_start = max(0, end - overlap)

        if next_start <= start:
            next_start = start + chunk_size - overlap

        start = next_start

    return chunks
