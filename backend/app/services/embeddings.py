import os

from openai import OpenAI


EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "text-embedding-3-small")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def embed_text(text: str) -> list[float]:
    cleaned = text.strip()

    if not cleaned:
        raise ValueError("Text cannot be empty")

    response = client.embeddings.create(
        model=EMBEDDING_MODEL,
        input=cleaned,
    )

    return response.data[0].embedding
