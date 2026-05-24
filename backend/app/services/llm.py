import os

from openai import OpenAI


CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4.1-mini")

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))


def generate_answer(question: str, context: str) -> str:
    cleaned_question = question.strip()
    cleaned_context = context.strip()

    if not cleaned_question:
        raise ValueError("Question cannot be empty")

    if not cleaned_context:
        return "I do not have enough authorized source material to answer that."

    response = client.responses.create(
        model=CHAT_MODEL,
        input=[
            {
                "role": "system",
                "content": (
                    "You are AccessAware RAG, a document-grounded assistant. "
                    "Answer only using the provided authorized context. "
                    "Do not use outside knowledge. "
                    "If the provided context does not contain enough information, say: "
                    "\"I do not have enough authorized source material to answer that.\" "
                    "Cite the source label, such as [Source 1], for every factual claim. "
                    "Do not reveal or infer information from documents not included in the provided context. "
                    "Keep the answer concise and factual."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Authorized context:\n{cleaned_context}\n\n"
                    f"Question:\n{cleaned_question}"
                ),
            },
        ],
    )

    return response.output_text
