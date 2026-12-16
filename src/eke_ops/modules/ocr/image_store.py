"""Persist OCR image bytes in the Infra PostgreSQL container."""

from io import BytesIO
from uuid import UUID, uuid4

from eke_sdk import OCRError
from PIL import Image
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models.ocr_image import OCRImage
from eke_ops.modules.ocr.service.upload import image_type

IMAGE_MEDIA_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}


class OCRImageStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def save(self, account_id: str, images: dict[str, object]) -> dict[str, str]:
        urls = {}
        with Session(self.engine) as session, session.begin():
            for filename, image in images.items():
                data = self._encode(image)
                media_type = IMAGE_MEDIA_TYPES.get(image_type(data[:12]) or "")
                if media_type is None:
                    raise OCRError("Unsupported extracted image type")
                image_id = uuid4()
                session.add(
                    OCRImage(id=image_id, account_id=account_id, media_type=media_type, data=data)
                )
                urls[filename] = f"/ocr/images/{image_id}"
        return urls

    def get(self, image_id: UUID, account_id: str) -> OCRImage | None:
        with Session(self.engine) as session:
            return session.scalar(
                select(OCRImage).where(OCRImage.id == image_id, OCRImage.account_id == account_id)
            )

    @staticmethod
    def _encode(image: object) -> bytes:
        if isinstance(image, bytes):
            return image
        if isinstance(image, Image.Image):
            with BytesIO() as buffer:
                image.convert("RGBA").save(buffer, format="PNG")
                return buffer.getvalue()
        raise OCRError("Unsupported extracted image")
