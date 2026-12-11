import hashlib
from pathlib import Path


class StorageService:
    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def sha256(self, path: str | Path) -> str:
        digest = hashlib.sha256()
        with Path(path).open("rb") as file:
            for chunk in iter(lambda: file.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def delete_if_exists(self, path: str | Path) -> None:
        resolved = Path(path)
        if resolved.is_file():
            resolved.unlink()
