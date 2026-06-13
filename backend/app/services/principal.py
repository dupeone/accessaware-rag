from dataclasses import dataclass
from typing import Literal


AuthSource = Literal["demo_header", "local_jwt"]


@dataclass(frozen=True)
class TrustedPrincipal:
    user_id: int
    subject: str
    email: str
    role: str
    clearance_level: str
    allowed_classifications: tuple[str, ...]
    group_ids: tuple[int, ...]
    auth_source: AuthSource

    @property
    def is_demo_identity(self) -> bool:
        return self.auth_source == "demo_header"
