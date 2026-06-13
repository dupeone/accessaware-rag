from __future__ import annotations


CLASSIFICATION_RANK: dict[str, int] = {
    "public": 0,
    "internal": 1,
    "restricted": 2,
    "confidential": 3,
}


def allowed_classifications_for(clearance_level: str) -> list[str]:
    """
    Return the classifications a principal with this clearance may access.

    Ladder:
    public -> internal -> restricted -> confidential
    """
    if clearance_level not in CLASSIFICATION_RANK:
        raise ValueError(f"Unknown clearance level: {clearance_level}")

    clearance_rank = CLASSIFICATION_RANK[clearance_level]

    return [
        classification
        for classification, rank in CLASSIFICATION_RANK.items()
        if rank <= clearance_rank
    ]
