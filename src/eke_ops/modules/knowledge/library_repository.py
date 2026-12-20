"""PostgreSQL document versions, artifacts and durable ingestion jobs."""

from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import func, or_, select

from eke_ops.infrastructure.database.models import Document, DocumentChunkRow, Workspace
from eke_ops.infrastructure.database.models.document_artifact import DocumentArtifact
from eke_ops.infrastructure.database.models.document_job import DocumentJob
from eke_ops.infrastructure.database.models.document_version import DocumentVersion
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.dto.document_create import DocumentCreate
from eke_ops.modules.knowledge.dto.document_metadata import DocumentMetadata
from eke_ops.modules.knowledge.dto.library_document import LibraryDocument
from eke_ops.modules.knowledge.dto.library_query import LibraryQuery
from eke_ops.modules.knowledge.dto.processing_job import ProcessingJob
from eke_ops.modules.knowledge.dto.version_access import VersionAccess
from eke_ops.modules.knowledge.dto.version_detail import VersionDetail
from eke_ops.modules.knowledge.dto.version_review import VersionReview
from eke_ops.modules.knowledge.dto.version_summary import VersionSummary
from eke_ops.modules.knowledge.repository import DocumentRepository
from eke_ops.modules.knowledge.service.document_input import DocumentInput
from eke_ops.modules.knowledge.service.processed_document import ProcessedDocument
from eke_ops.modules.ocr.extraction.source_blocks import source_blocks


class LibraryRepository(DocumentRepository):
    VERSION_COLUMNS = (
        DocumentVersion.id,
        DocumentVersion.number,
        DocumentVersion.status,
        DocumentVersion.created_at,
        DocumentVersion.author_user_id,
        DocumentVersion.parent_id,
        DocumentVersion.revision,
        DocumentVersion.document_id,
        DocumentVersion.classification,
        DocumentVersion.departments,
        DocumentVersion.projects,
    )

    def workspace(self, workspace_id: str) -> str | None:
        return self.session.scalar(
            select(Workspace.organization_id).where(Workspace.id == workspace_id)
        )

    def catalog(self, allowed: set[str], query: LibraryQuery) -> tuple[list[LibraryDocument], int]:
        filters = [Document.id.in_(allowed)]
        if query.query.strip():
            term = query.query.strip()
            text_match = (
                select(DocumentChunkRow.document_id)
                .where(
                    func.to_tsvector("simple", DocumentChunkRow.text).op("@@")(
                        func.plainto_tsquery("simple", term)
                    ),
                    DocumentChunkRow.version_id.is_not_distinct_from(Document.current_version_id),
                    DocumentChunkRow.document_id == Document.id,
                )
                .exists()
            )
            filters.append(or_(Document.title.icontains(term, autoescape=True), text_match))
        if query.document_type:
            filters.append(Document.document_type == query.document_type)
        if query.media_type:
            filters.append(
                select(DocumentArtifact.id)
                .where(
                    DocumentArtifact.version_id == Document.current_version_id,
                    DocumentArtifact.kind == "original",
                    DocumentArtifact.media_type == query.media_type,
                )
                .exists()
            )
        if query.tag:
            filters.append(Document.tags.any_() == query.tag)
        if query.workspace_id:
            filters.append(Document.workspace_id == query.workspace_id)
        total = self.session.scalar(select(func.count()).select_from(Document).where(*filters)) or 0
        ids = self.session.scalars(
            select(Document.id)
            .where(*filters)
            .order_by(Document.title, Document.id)
            .offset(query.offset)
            .limit(query.limit)
        ).all()
        return [self.library_document(document_id) for document_id in ids], total

    def library_document(self, document_id: str) -> LibraryDocument:
        document = self.session.get(Document, document_id)
        latest = self.session.execute(
            select(DocumentVersion.id, DocumentVersion.status)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.number.desc())
            .limit(1)
        ).first()
        return LibraryDocument(
            id=document.id,
            title=document.title,
            version=document.version,
            classification=document.classification,
            workspace_id=document.workspace_id,
            document_type=document.document_type,
            tags=document.tags,
            current_version_id=document.current_version_id,
            latest_version_id=latest.id if latest else None,
            latest_status=latest.status if latest else None,
        )

    def create_document(self, principal: Principal, metadata: DocumentCreate) -> str:
        document_id = str(uuid4())
        self.session.add(
            Document(
                id=document_id,
                title=metadata.title,
                version=1,
                owner_user_id=principal.user_id,
                classification=metadata.classification,
                organization_id=principal.organization_id,
                workspace_id=metadata.workspace_id,
                departments=metadata.departments,
                projects=metadata.projects,
                document_type=metadata.document_type,
                tags=metadata.tags,
            )
        )
        self.session.flush()
        return document_id

    def update_metadata(self, document_id: str, metadata: DocumentMetadata) -> None:
        document = self.session.get(Document, document_id)
        document.title = metadata.title
        document.document_type = metadata.document_type
        document.tags = sorted(set(metadata.tags))

    def archive(self, document_id: str) -> None:
        self.session.get(Document, document_id).archived = True

    def create_version(
        self,
        document_id: str,
        principal: Principal,
        source: DocumentInput,
        engine: str,
        extract_fields: bool,
        review_markdown: str | None = None,
    ) -> ProcessingJob:
        document = self.session.get(Document, document_id)
        highest = self.session.scalar(
            select(func.max(DocumentVersion.number)).where(
                DocumentVersion.document_id == document_id
            )
        )
        version_id, job_id = str(uuid4()), str(uuid4())
        self.session.add(
            DocumentVersion(
                id=version_id,
                document_id=document_id,
                number=(highest or 0) + 1,
                author_user_id=principal.user_id,
                created_at=datetime.now(UTC),
                parent_id=document.current_version_id,
                status="queued",
                classification=document.classification,
                departments=document.departments,
                projects=document.projects,
                engine=engine,
                source_hash=source.sha256,
            )
        )
        self.session.flush()
        self.session.add(
            DocumentArtifact(
                id=str(uuid4()),
                version_id=version_id,
                filename=source.filename,
                media_type=source.media_type,
                kind="original",
                data=source.data,
            )
        )
        self.session.add(
            DocumentJob(
                id=job_id,
                version_id=version_id,
                actor_user_id=principal.user_id,
                status="queued",
                extract_fields=extract_fields,
                review_markdown=review_markdown,
            )
        )
        self.session.execute(select(func.pg_notify("eke_document_jobs", job_id)))
        return ProcessingJob(
            id=job_id, document_id=document_id, version_id=version_id, status="queued"
        )

    @staticmethod
    def _version_access(row) -> VersionAccess:
        return VersionAccess(
            summary=VersionSummary.model_validate(row._mapping),
            document_id=row.document_id,
            classification=row.classification,
            departments=tuple(row.departments),
            projects=tuple(row.projects),
        )

    def versions(self, document_id: str) -> list[VersionAccess]:
        rows = self.session.execute(
            select(*self.VERSION_COLUMNS)
            .where(DocumentVersion.document_id == document_id)
            .order_by(DocumentVersion.number.desc())
        )
        return [self._version_access(row) for row in rows]

    def version_access(self, document_id: str, version_id: str) -> VersionAccess | None:
        row = self.session.execute(
            select(*self.VERSION_COLUMNS).where(
                DocumentVersion.document_id == document_id, DocumentVersion.id == version_id
            )
        ).first()
        return self._version_access(row) if row else None

    def version_detail(self, access: VersionAccess) -> VersionDetail:
        version = self.session.get(DocumentVersion, access.summary.id)
        original = self.session.execute(
            select(DocumentArtifact.filename, DocumentArtifact.media_type).where(
                DocumentArtifact.version_id == version.id, DocumentArtifact.kind == "original"
            )
        ).first()
        job = self.session.execute(
            select(DocumentJob.id, DocumentJob.error).where(DocumentJob.version_id == version.id)
        ).first()
        return VersionDetail(
            **access.summary.model_dump(),
            document_id=version.document_id,
            markdown=version.markdown,
            raw_markdown=version.raw_markdown,
            source_locations=version.source_locations
            if version.markdown == version.raw_markdown
            else [],
            raw_source_locations=version.source_locations,
            fields=version.fields,
            image_urls=version.image_urls,
            pages=version.pages,
            engine=version.engine,
            is_mock=version.is_mock,
            filename=original.filename if original else None,
            media_type=original.media_type if original else None,
            job_id=job.id if job else None,
            job_error=job.error if job else None,
        )

    def artifact(self, version_id: str, artifact_id: str | None = None) -> DocumentInput | None:
        filters = [DocumentArtifact.version_id == version_id]
        filters.append(
            DocumentArtifact.id == artifact_id
            if artifact_id
            else DocumentArtifact.kind == "original"
        )
        artifact = self.session.scalar(select(DocumentArtifact).where(*filters))
        if artifact is None:
            return None
        return DocumentInput(
            artifact.filename, artifact.media_type, artifact.data, sha256(artifact.data).hexdigest()
        )

    def review(self, version_id: str, review: VersionReview) -> None:
        version = self.session.get(DocumentVersion, version_id)
        version.markdown = review.markdown
        if review.reviewed_values:
            version.fields = [
                {**field, "reviewed_value": value}
                for field, value in zip(version.fields, review.reviewed_values, strict=True)
            ]
        version.revision += 1

    def publish(self, document_id: str, version_id: str) -> None:
        version = self.session.get(DocumentVersion, version_id)
        document = self.session.get(Document, document_id)
        version.status = "ready"
        version.revision += 1
        document.version = version.number
        document.current_version_id = version_id
        locations = version.source_locations if version.markdown == version.raw_markdown else []
        for block in source_blocks(version.markdown):
            start = len(version.markdown[: block.start].encode("utf-16-le")) // 2
            end = start + len(block.text.encode("utf-16-le")) // 2
            self.session.add(
                DocumentChunkRow(
                    id=f"{version_id}:{block.id}",
                    document_id=document_id,
                    version_id=version_id,
                    text=block.text,
                    source_locations=[
                        loc for loc in locations if loc["start"] < end and loc["end"] > start
                    ],
                )
            )

    def copy_version(self, document_id: str, version_id: str, principal: Principal) -> str:
        source = self.session.get(DocumentVersion, version_id)
        document = self.session.get(Document, document_id)
        highest = (
            self.session.scalar(
                select(func.max(DocumentVersion.number)).where(
                    DocumentVersion.document_id == document_id
                )
            )
            or 0
        )
        new_id = str(uuid4())
        version = DocumentVersion(
            id=new_id,
            document_id=document_id,
            number=highest + 1,
            author_user_id=principal.user_id,
            created_at=datetime.now(UTC),
            parent_id=document.current_version_id,
            status="review",
            classification=source.classification,
            departments=source.departments,
            projects=source.projects,
            raw_markdown=source.raw_markdown,
            markdown=source.markdown,
            source_locations=source.source_locations,
            fields=source.fields,
            pages=source.pages,
            engine=source.engine,
            is_mock=source.is_mock,
            source_hash=source.source_hash,
        )
        self.session.add(version)
        self.session.flush()
        url_map = {}
        for artifact in self.session.scalars(
            select(DocumentArtifact).where(DocumentArtifact.version_id == version_id)
        ):
            new_artifact_id = str(uuid4())
            self.session.add(
                DocumentArtifact(
                    id=new_artifact_id,
                    version_id=new_id,
                    filename=artifact.filename,
                    media_type=artifact.media_type,
                    kind=artifact.kind,
                    data=artifact.data,
                )
            )
            if artifact.kind == "image":
                url_map[artifact.filename] = self.image_url(document_id, new_id, new_artifact_id)
        version.image_urls = url_map
        return new_id

    @staticmethod
    def image_url(document_id: str, version_id: str, artifact_id: str) -> str:
        return f"/documents/{document_id}/versions/{version_id}/artifacts/{artifact_id}"

    def job(self, document_id: str, job_id: str) -> ProcessingJob | None:
        job = self.session.execute(
            select(DocumentJob, DocumentVersion.document_id)
            .join(DocumentVersion, DocumentVersion.id == DocumentJob.version_id)
            .where(DocumentJob.id == job_id, DocumentVersion.document_id == document_id)
        ).first()
        if job is None:
            return None
        return self._job_response(job[0], job[1])

    def retry(self, job_id: str, actor_user_id: str) -> None:
        job = self.session.get(DocumentJob, job_id)
        job.status, job.lease_until, job.error = "queued", None, None
        job.actor_user_id = actor_user_id
        self.session.get(DocumentVersion, job.version_id).status = "queued"
        self.session.execute(select(func.pg_notify("eke_document_jobs", job_id)))

    @staticmethod
    def _job_response(job: DocumentJob, document_id: str) -> ProcessingJob:
        return ProcessingJob(
            id=job.id,
            document_id=document_id,
            version_id=job.version_id,
            status=job.status,
            attempts=job.attempts,
            error=job.error,
        )

    def claim(self) -> tuple[ProcessingJob, str, bool] | None:
        now = datetime.now(UTC)
        row = self.session.execute(
            select(DocumentJob, DocumentVersion.document_id)
            .join(DocumentVersion, DocumentVersion.id == DocumentJob.version_id)
            .where(
                or_(
                    DocumentJob.status == "queued",
                    ((DocumentJob.status == "running") & (DocumentJob.lease_until < now)),
                )
            )
            .order_by(DocumentJob.id)
            .with_for_update(skip_locked=True, of=DocumentJob)
            .limit(1)
        ).first()
        if row is None:
            return None
        job, document_id = row
        job.status = "running"
        job.attempts += 1
        job.lease_until = now + timedelta(minutes=30)
        self.session.get(DocumentVersion, job.version_id).status = "processing"
        return self._job_response(job, document_id), job.actor_user_id, job.extract_fields

    def finish(
        self, job: ProcessingJob, processed: ProcessedDocument | None, error: str | None
    ) -> bool:
        stored = self.session.scalar(
            select(DocumentJob).where(DocumentJob.id == job.id).with_for_update()
        )
        if stored is None or stored.status != "running" or stored.attempts != job.attempts:
            return False
        version = self.session.get(DocumentVersion, stored.version_id)
        stored.lease_until = None
        stored.error = error
        if processed is None:
            stored.status, version.status = "failed", "failed"
            return True
        self._store_processed(job.document_id, version, processed)
        if stored.review_markdown is not None:
            version.markdown = stored.review_markdown
            stored.review_markdown = None
        stored.error = processed.warning
        stored.status, version.status = "succeeded", "review"
        return True

    def stage_precomputed(self, job: ProcessingJob, processed: ProcessedDocument) -> ProcessingJob:
        self.session.flush()
        version = self.session.get(DocumentVersion, job.version_id)
        stored = self.session.get(DocumentJob, job.id)
        self._store_processed(job.document_id, version, processed)
        if not stored.extract_fields:
            if stored.review_markdown is not None:
                version.markdown = stored.review_markdown
                stored.review_markdown = None
            stored.status, version.status = "succeeded", "review"
        return self._job_response(stored, job.document_id)

    def _store_processed(
        self, document_id: str, version: DocumentVersion, processed: ProcessedDocument
    ) -> None:
        result = processed.result
        version.raw_markdown = version.markdown = result.markdown
        version.pages, version.engine, version.is_mock = result.pages, result.engine, result.is_mock
        version.source_locations = [
            location.model_dump(mode="json") for location in result.source_locations
        ]
        version.fields = processed.fields
        if processed.preserve_images:
            return
        image_urls = {}
        for filename, (media_type, data) in processed.images.items():
            artifact_id = str(uuid4())
            self.session.add(
                DocumentArtifact(
                    id=artifact_id,
                    version_id=version.id,
                    filename=filename,
                    media_type=media_type,
                    kind="image",
                    data=data,
                )
            )
            image_urls[filename] = self.image_url(document_id, version.id, artifact_id)
        version.image_urls = image_urls
