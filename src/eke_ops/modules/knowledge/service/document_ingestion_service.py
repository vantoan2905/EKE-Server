from collections.abc import Callable
from io import BytesIO

from eke_ops.modules.identity.policy import Principal, check_authorization
from eke_ops.modules.knowledge.dto.processing_job import ProcessingJob
from eke_ops.modules.knowledge.library_ports import OpenLibrary
from eke_ops.modules.ocr.dto.ocr_extraction_request import MAX_EXTRACTION_CHARS
from eke_ops.modules.ocr.extraction import OCRExtractionService
from eke_ops.modules.ocr.image_store import IMAGE_MEDIA_TYPES, OCRImageStore
from eke_ops.modules.ocr.markdown.markdown_result import MarkdownResult
from eke_ops.modules.ocr.service import get_markdown_engine
from eke_ops.modules.ocr.service.markdown_service import MEDIA_TYPES
from eke_ops.modules.ocr.service.upload import Upload, image_type

from .document_input import DocumentInput
from .processed_document import ProcessedDocument
from .version_access import revision_scope


class DocumentIngestionService:
    def __init__(
        self,
        open_library: OpenLibrary,
        find_principal: Callable[[str], Principal | None],
        language: str,
        extraction: OCRExtractionService | None,
    ) -> None:
        self.open_library = open_library
        self.find_principal = find_principal
        self.language = language
        self.extraction = extraction

    def process_next(self) -> bool:
        with self.open_library() as repo:
            claimed = repo.claim()
        if claimed is None:
            return False
        job, actor, extract_fields = claimed
        try:
            source, engine, precomputed = self._input(job, actor)
            processed = self._recognize(source, engine, extract_fields, precomputed)
            if not self._finish_authorized(job, actor, processed):
                self._fail(job, "Permission changed during processing")
        except PermissionError:
            self._fail(job, "Document processing permission denied")
        except Exception:
            self._fail(job, "Document processing failed. Check the selected OCR runtime and retry.")
        return True

    def _input(
        self, job: ProcessingJob, actor: str
    ) -> tuple[DocumentInput, str, MarkdownResult | None]:
        principal = self.find_principal(actor)
        with self.open_library() as repo:
            resource = repo.get(job.document_id)
            version = repo.version_access(job.document_id, job.version_id)
            if not self._allowed(principal, resource, version):
                raise PermissionError()
            detail = repo.version_detail(version)
            source = repo.artifact(job.version_id)
            if source is None:
                raise ValueError("Missing source file")
            precomputed = (
                MarkdownResult(
                    detail.raw_markdown,
                    detail.pages,
                    detail.engine,
                    detail.is_mock,
                    source_locations=tuple(detail.raw_source_locations),
                )
                if detail.pages or detail.raw_markdown
                else None
            )
            return source, detail.engine, precomputed

    @staticmethod
    def _allowed(principal, resource, version) -> bool:
        if principal is None or resource is None or version is None or resource.archived:
            return False
        original = revision_scope(
            resource, version.classification, version.departments, version.projects
        )
        return all(
            check_authorization(principal, "document:ingest", scope)[0]
            for scope in (resource, original)
        )

    def _recognize(
        self,
        source: DocumentInput,
        mode: str,
        extract_fields: bool,
        precomputed: MarkdownResult | None = None,
    ) -> ProcessedDocument:
        result = precomputed
        if result is None:
            engine = get_markdown_engine(mode, self.language)
            with Upload().stage(BytesIO(source.data), allow_pdf=True) as path:
                result = engine.convert(path, MEDIA_TYPES[path.suffix])
        images = {}
        for filename, artifact in result.images.items():
            data = OCRImageStore.encode(artifact)
            media_type = IMAGE_MEDIA_TYPES.get(image_type(data[:12]) or "")
            if media_type is None:
                raise ValueError("Unsupported extracted image")
            images[filename] = (media_type, data)
        fields = []
        warning = None
        if extract_fields:
            if self.extraction is None or len(result.markdown) > MAX_EXTRACTION_CHARS:
                warning = "Local SLM unavailable or document exceeds extraction limit"
            else:
                try:
                    fields = [
                        field.model_dump(mode="json")
                        for field in self.extraction.extract(result.markdown).fields
                    ]
                except Exception:
                    warning = "SLM extraction failed. OCR result is available for review."
        return ProcessedDocument(
            result, fields, images, warning, preserve_images=precomputed is not None
        )

    def _finish_authorized(self, job: ProcessingJob, actor: str, result: ProcessedDocument) -> bool:
        principal = self.find_principal(actor)
        with self.open_library() as repo:
            resource = repo.get(job.document_id, for_update=True)
            version = repo.version_access(job.document_id, job.version_id)
            if not self._allowed(principal, resource, version):
                return False
            repo.finish(job, result, None)
            return True

    def _fail(self, job: ProcessingJob, reason: str) -> None:
        with self.open_library() as repo:
            repo.finish(job, None, reason)
