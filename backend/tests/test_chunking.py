import pytest

from app.services.chunking import chunk_text, estimate_token_count


def test_estimate_token_count_counts_words():
    assert estimate_token_count("one two three") == 3
    assert estimate_token_count("  one   two  ") == 2
    assert estimate_token_count("") == 0

def test_chunk_text_returns_empty_list_for_blank_text():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_chunk_text_returns_single_chunk_for_short_text():
    text = "This is a short document."

    chunks = chunk_text(text)

    assert chunks == [text]


def test_chunk_text_rejects_invalid_chunk_size():
    with pytest.raises(ValueError, match="chunk_size must be greater than 0"):
        chunk_text("hello", chunk_size=0)


def test_chunk_text_rejects_negative_overlap():
    with pytest.raises(ValueError, match="overlap cannot be negative"):
        chunk_text("hello", overlap=-1)


def test_chunk_text_rejects_overlap_equal_to_chunk_size():
    with pytest.raises(ValueError, match="overlap must be smaller than chunk_size"):
        chunk_text("hello", chunk_size=100, overlap=100)


def test_chunk_text_creates_multiple_chunks_for_long_text():
    text = " ".join(["word"] * 300)

    chunks = chunk_text(text, chunk_size=200, overlap=40)

    assert len(chunks) > 1
    assert all(chunk.strip() for chunk in chunks)


def test_chunk_text_prefers_paragraph_break_when_reasonable():
    first_paragraph = "A" * 120
    second_paragraph = "B" * 120
    text = f"{first_paragraph}\n\n{second_paragraph}"

    chunks = chunk_text(text, chunk_size=180, overlap=20)

    assert len(chunks) > 1
    assert chunks[0] == first_paragraph


def test_chunk_text_prefers_sentence_break_when_reasonable():
    first_sentence = "This is the first sentence."
    second_sentence = "This is the second sentence with more detail."
    third_sentence = "This is the third sentence with additional detail."
    text = f"{first_sentence} {second_sentence} {third_sentence}"

    chunks = chunk_text(text, chunk_size=75, overlap=10)

    assert len(chunks) > 1
    assert chunks[0].endswith(".")


def test_chunk_text_preserves_overlap_between_chunks():
    text = " ".join([f"word{i}" for i in range(100)])

    chunks = chunk_text(text, chunk_size=120, overlap=30)

    assert len(chunks) > 1

    first_chunk_tail = chunks[0][-30:].strip()
    second_chunk_start = chunks[1][:60]

    assert first_chunk_tail in second_chunk_start
