from pydantic import BaseModel

from .library_document import LibraryDocument


class LibraryPage(BaseModel):
    documents: list[LibraryDocument]
    total: int
