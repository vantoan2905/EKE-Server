from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile

from eke_ops.api.dependencies import get_version_service
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.knowledge.dto.processing_job import ProcessingJob
from eke_ops.modules.knowledge.dto.publish_request import PublishRequest
from eke_ops.modules.knowledge.dto.version_detail import VersionDetail
from eke_ops.modules.knowledge.dto.version_review import VersionReview
from eke_ops.modules.knowledge.dto.version_summary import VersionSummary
from eke_ops.modules.knowledge.http_errors import document_http_errors
from eke_ops.modules.knowledge.library_controller import validate_engine
from eke_ops.modules.knowledge.service.document_input import DocumentInput
from eke_ops.modules.knowledge.service.document_version_service import DocumentVersionService
from eke_ops.modules.users.controller import get_demo_principal

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
VersionDep = Annotated[DocumentVersionService, Depends(get_version_service)]


class VersionController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/documents/{document_id}", tags=["Document versions"])
        self.add_api_route(
            "/versions", self.list, methods=["GET"], response_model=list[VersionSummary]
        )
        self.add_api_route(
            "/versions",
            self.create,
            methods=["POST"],
            response_model=ProcessingJob,
            status_code=202,
        )
        self.add_api_route(
            "/versions/{version_id}", self.detail, methods=["GET"], response_model=VersionDetail
        )
        self.add_api_route(
            "/versions/{version_id}/review",
            self.review,
            methods=["PATCH"],
            response_model=VersionDetail,
        )
        self.add_api_route(
            "/versions/{version_id}/publish",
            self.publish,
            methods=["POST"],
            response_model=VersionDetail,
        )
        self.add_api_route(
            "/versions/{version_id}/restore",
            self.restore,
            methods=["POST"],
            response_model=VersionDetail,
        )
        self.add_api_route(
            "/versions/{version_id}/edit",
            self.create_edit,
            methods=["POST"],
            response_model=VersionDetail,
            status_code=201,
        )
        self.add_api_route("/versions/{version_id}/file", self.file, methods=["GET"])
        self.add_api_route(
            "/versions/{version_id}/artifacts/{artifact_id}", self.artifact, methods=["GET"]
        )
        self.add_api_route(
            "/jobs/{job_id}", self.job, methods=["GET"], response_model=ProcessingJob
        )
        self.add_api_route(
            "/jobs/{job_id}/retry", self.retry, methods=["POST"], response_model=ProcessingJob
        )

    def list(
        self, document_id: str, principal: PrincipalDep, service: VersionDep
    ) -> list[VersionSummary]:
        with document_http_errors():
            return service.list(principal, document_id)

    def create(
        self,
        document_id: str,
        file: Annotated[UploadFile, File()],
        principal: PrincipalDep,
        service: VersionDep,
        engine: Annotated[str | None, Form()] = None,
        extract_fields: Annotated[bool, Form()] = False,
    ) -> ProcessingJob:
        try:
            with document_http_errors():
                validate_engine(engine)
                return service.create(
                    principal, document_id, file.file, file.filename, engine, extract_fields
                )
        finally:
            file.file.close()

    def detail(
        self, document_id: str, version_id: str, principal: PrincipalDep, service: VersionDep
    ) -> VersionDetail:
        with document_http_errors():
            return service.detail(principal, document_id, version_id)

    def review(
        self,
        document_id: str,
        version_id: str,
        body: VersionReview,
        principal: PrincipalDep,
        service: VersionDep,
    ) -> VersionDetail:
        with document_http_errors():
            return service.review(principal, document_id, version_id, body)

    def publish(
        self,
        document_id: str,
        version_id: str,
        body: PublishRequest,
        principal: PrincipalDep,
        service: VersionDep,
    ) -> VersionDetail:
        with document_http_errors():
            return service.publish(principal, document_id, version_id, body.revision)

    def restore(
        self, document_id: str, version_id: str, principal: PrincipalDep, service: VersionDep
    ) -> VersionDetail:
        with document_http_errors():
            return service.restore(principal, document_id, version_id)

    def create_edit(
        self, document_id: str, version_id: str, principal: PrincipalDep, service: VersionDep
    ) -> VersionDetail:
        with document_http_errors():
            return service.create_edit(principal, document_id, version_id)

    @staticmethod
    def _response(artifact: DocumentInput) -> Response:
        return Response(
            artifact.data,
            media_type=artifact.media_type,
            headers={
                "Cache-Control": "private, no-store",
                "X-Content-Type-Options": "nosniff",
                "Content-Disposition": f"inline; filename*=UTF-8''{quote(artifact.filename)}",
            },
        )

    def file(
        self, document_id: str, version_id: str, principal: PrincipalDep, service: VersionDep
    ) -> Response:
        with document_http_errors():
            return self._response(service.artifact(principal, document_id, version_id))

    def artifact(
        self,
        document_id: str,
        version_id: str,
        artifact_id: str,
        principal: PrincipalDep,
        service: VersionDep,
    ) -> Response:
        with document_http_errors():
            return self._response(service.artifact(principal, document_id, version_id, artifact_id))

    def job(
        self, document_id: str, job_id: str, principal: PrincipalDep, service: VersionDep
    ) -> ProcessingJob:
        with document_http_errors():
            return service.job(principal, document_id, job_id)

    def retry(
        self, document_id: str, job_id: str, principal: PrincipalDep, service: VersionDep
    ) -> ProcessingJob:
        with document_http_errors():
            return service.job(principal, document_id, job_id, retry=True)


router = VersionController()
