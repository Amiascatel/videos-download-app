from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class PlatformInfo:
    name: str
    integration_key: str
    is_direct_url: bool


class MediaIntegration(Protocol):
    def inspect(self, url: str) -> dict:
        """Inspect media only through an explicitly authorized provider path."""
