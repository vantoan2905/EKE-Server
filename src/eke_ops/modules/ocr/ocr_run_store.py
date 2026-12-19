"""Store and retrieve private OCR drafts for later document-library ingestion."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID, uuid4

from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models.ocr_image import OCRImage
from eke_ops.infrastructure.database.models.ocr_run import OCRRun
from eke_ops.modules.knowledge.service.document_input import DocumentInput
from eke_ops.modules.knowledge.service.processed_document import ProcessedDocument
from eke_ops.modules.ocr.dto.ocr_markdown_response import OCRMarkdownResponse
from eke_ops.modules.ocr.markdown.markdown_result import MarkdownResult

DRAFT_RETENTION = timedelta(days=1)


class OCRRunStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def save(self, account_id: str, data: bytes, result: OCRMarkdownResponse) -> str:
        now = datetime.now(UTC)
        identifier = str(uuid4())
        with Session(self.engine) as session, session.begin():
            session.execute(
                delete(OCRRun).where(
                    OCRRun.account_id == account_id, OCRRun.created_at < now - DRAFT_RETENTION
                )
            )
            session.add(
                OCRRun(
                    id=identifier,
                    account_id=account_id,
                    filename=result.filename,
                    media_type=result.media_type,
                    data=data,
                    sha256=sha256(data).hexdigest(),
                    result=result.model_dump(mode="json"),
                    created_at=now,
                )
            )
        return identifier

    def load(self, account_id: str, run_id: str) -> tuple[DocumentInput, ProcessedDocument] | None:
        with Session(self.engine) as session:
            run = session.scalar(
                select(OCRRun).where(
                    OCRRun.id == run_id,
                    OCRRun.account_id == account_id,
                    OCRRun.created_at >= datetime.now(UTC) - DRAFT_RETENTION,
                )
            )
            if run is None or sha256(run.data).hexdigest() != run.sha256:
                return None
            result = OCRMarkdownResponse.model_validate(run.result)
            images = {}
            for name, path in result.image_urls.items():
                image = session.scalar(
                    select(OCRImage).where(
                        OCRImage.id == UUID(path.rsplit("/", 1)[-1]),
                        OCRImage.account_id == account_id,
                    )
                )
                if image is None:
                    return None
                images[name] = (image.media_type, image.data)
            return DocumentInput(
                run.filename, run.media_type, run.data, run.sha256
            ), ProcessedDocument(
                MarkdownResult(
                    result.markdown,
                    result.pages,
                    result.engine,
                    result.is_mock,
                    source_locations=result.source_locations,
                ),
                [],
                images,
            )
