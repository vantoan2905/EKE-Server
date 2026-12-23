from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response

from eke_ops.api.dependencies import get_erp_services
from eke_ops.modules.erp.core import erp_http_errors
from eke_ops.modules.erp.erp_services import ErpServices
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import ErpDocumentInput, ErpDocumentResponse, ErpDocumentSummary

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
ErpDep = Annotated[ErpServices, Depends(get_erp_services)]
Doctype = Literal[
    "quotation",
    "sales-order",
    "delivery-note",
    "sales-invoice",
    "purchase-order",
    "purchase-receipt",
    "purchase-invoice",
    "stock-entry",
    "payment-entry",
]


class DocumentController(APIRouter):
    """One API for every ERP document type: `/erp/documents/{doctype}`."""

    def __init__(self) -> None:
        super().__init__(prefix="/erp/documents/{doctype}", tags=["ERP documents"])
        self.add_api_route("", self.list_documents, methods=["GET"])
        self.add_api_route("", self.create_document, methods=["POST"], status_code=201)
        self.add_api_route("/{document_id}", self.get_document, methods=["GET"])
        self.add_api_route("/{document_id}", self.update_document, methods=["PUT"])
        self.add_api_route(
            "/{document_id}", self.delete_document, methods=["DELETE"], status_code=204
        )
        for action in ("submit", "cancel", "amend"):
            self.add_api_route(
                f"/{{document_id}}/{action}", getattr(self, action), methods=["POST"]
            )
        self.add_api_route(
            "/{document_id}/make/{target}", self.make, methods=["POST"], status_code=201
        )

    def list_documents(
        self,
        doctype: Doctype,
        principal: PrincipalDep,
        erp: ErpDep,
        company_id: str | None = None,
        status: str | None = None,
        party_id: str | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0)] = 0,
    ) -> list[ErpDocumentSummary]:
        with erp_http_errors():
            documents = erp.documents.list(
                principal, doctype, company_id, status, party_id, limit, offset
            )
            return [ErpDocumentSummary.of(document) for document in documents]

    def create_document(
        self, doctype: Doctype, body: ErpDocumentInput, principal: PrincipalDep, erp: ErpDep
    ) -> ErpDocumentResponse:
        """Save a draft. Totals, rates and default accounts are filled in."""
        with erp_http_errors():
            return ErpDocumentResponse.of(erp.documents.create(principal, doctype, body))

    def get_document(
        self, doctype: Doctype, document_id: str, principal: PrincipalDep, erp: ErpDep
    ) -> ErpDocumentResponse:
        with erp_http_errors():
            return ErpDocumentResponse.of(erp.documents.get(principal, doctype, document_id))

    def update_document(
        self,
        doctype: Doctype,
        document_id: str,
        body: ErpDocumentInput,
        principal: PrincipalDep,
        erp: ErpDep,
    ) -> ErpDocumentResponse:
        """Replace a draft's fields and lines."""
        with erp_http_errors():
            return ErpDocumentResponse.of(
                erp.documents.update(principal, doctype, document_id, body)
            )

    def delete_document(
        self, doctype: Doctype, document_id: str, principal: PrincipalDep, erp: ErpDep
    ) -> Response:
        with erp_http_errors():
            erp.documents.delete(principal, doctype, document_id)
        return Response(status_code=204)

    def submit(
        self, doctype: Doctype, document_id: str, principal: PrincipalDep, erp: ErpDep
    ) -> ErpDocumentResponse:
        """Make the document final and post its ledger and stock entries."""
        with erp_http_errors():
            return ErpDocumentResponse.of(erp.documents.submit(principal, doctype, document_id))

    def cancel(
        self, doctype: Doctype, document_id: str, principal: PrincipalDep, erp: ErpDep
    ) -> ErpDocumentResponse:
        """Reverse the postings. Documents made from this one must be cancelled first."""
        with erp_http_errors():
            return ErpDocumentResponse.of(erp.documents.cancel(principal, doctype, document_id))

    def amend(
        self, doctype: Doctype, document_id: str, principal: PrincipalDep, erp: ErpDep
    ) -> ErpDocumentResponse:
        """Copy a cancelled document into a new draft."""
        with erp_http_errors():
            return ErpDocumentResponse.of(erp.documents.amend(principal, doctype, document_id))

    def make(
        self,
        doctype: Doctype,
        document_id: str,
        target: Doctype,
        principal: PrincipalDep,
        erp: ErpDep,
    ) -> ErpDocumentResponse:
        """Create the next document, such as a delivery note from a sales order."""
        with erp_http_errors():
            return ErpDocumentResponse.of(
                erp.documents.make(principal, doctype, document_id, target)
            )


router = DocumentController()
