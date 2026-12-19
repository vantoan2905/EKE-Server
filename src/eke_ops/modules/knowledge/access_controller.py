from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_document_access_service
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.knowledge.dto.document_access_settings import DocumentAccessSettings
from eke_ops.modules.knowledge.service.document_access_service import DocumentAccessService
from eke_ops.modules.knowledge.service.document_not_found import DocumentNotFound
from eke_ops.modules.users.controller import get_demo_principal

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
AccessDep = Annotated[DocumentAccessService, Depends(get_document_access_service)]


class DocumentAccessController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/documents", tags=["Identity and access"])
        self.add_api_route(
            "/{document_id}/access",
            self.get,
            methods=["GET"],
            response_model=DocumentAccessSettings,
        )
        self.add_api_route(
            "/{document_id}/access",
            self.update,
            methods=["PATCH"],
            response_model=DocumentAccessSettings,
        )

    def get(
        self, document_id: str, principal: PrincipalDep, service: AccessDep
    ) -> DocumentAccessSettings:
        try:
            return service.get(principal, document_id)
        except DocumentNotFound as exc:
            raise HTTPException(404, "Document not found") from exc
        except AuthorizationDenied as exc:
            raise HTTPException(403, "Document access management denied") from exc

    def update(
        self,
        document_id: str,
        body: DocumentAccessSettings,
        principal: PrincipalDep,
        service: AccessDep,
    ) -> DocumentAccessSettings:
        try:
            return service.update(principal, document_id, body)
        except DocumentNotFound as exc:
            raise HTTPException(404, "Document not found") from exc
        except AuthorizationDenied as exc:
            raise HTTPException(403, "Document access management denied") from exc


router = DocumentAccessController()
