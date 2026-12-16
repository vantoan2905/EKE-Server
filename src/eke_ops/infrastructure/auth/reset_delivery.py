"""Local-only delivery of demo reset links outside application logs."""

from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile


class DemoResetDelivery:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def deliver(self, email: str, link: str) -> None:
        """Atomically replace the previous owner-only link for this demo account."""
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        name = sha256(email.encode()).hexdigest() + ".txt"
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=self.directory, delete_on_close=False
        ) as temporary:
            temporary.write(link + "\n")
            temporary.close()
            Path(temporary.name).replace(self.directory / name)
