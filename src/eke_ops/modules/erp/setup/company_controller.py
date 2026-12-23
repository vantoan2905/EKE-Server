from typing import Annotated

from fastapi import APIRouter, Depends

from eke_ops.api.dependencies import get_erp_services
from eke_ops.modules.erp.core import erp_http_errors
from eke_ops.modules.erp.erp_services import ErpServices
from eke_ops.modules.identity.policy import Principal
from eke_ops.modules.users.controller import get_demo_principal

from .dto import CompanyInput, CompanyResponse, LedgerAccountInput, LedgerAccountResponse

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
ErpDep = Annotated[ErpServices, Depends(get_erp_services)]


class CompanyController(APIRouter):
    def __init__(self) -> None:
        super().__init__(prefix="/erp/companies", tags=["ERP setup"])
        self.add_api_route("", self.list_companies, methods=["GET"])
        self.add_api_route("", self.create_company, methods=["POST"], status_code=201)
        self.add_api_route("/{company_id}", self.get_company, methods=["GET"])
        self.add_api_route("/{company_id}/accounts", self.list_accounts, methods=["GET"])
        self.add_api_route(
            "/{company_id}/accounts", self.create_account, methods=["POST"], status_code=201
        )

    def list_companies(self, principal: PrincipalDep, erp: ErpDep) -> list[CompanyResponse]:
        with erp_http_errors():
            return [CompanyResponse.of(item) for item in erp.companies.list(principal)]

    def create_company(
        self, body: CompanyInput, principal: PrincipalDep, erp: ErpDep
    ) -> CompanyResponse:
        """Create a company with the standard chart of accounts and a `Stores` warehouse."""
        with erp_http_errors():
            return CompanyResponse.of(erp.companies.create(principal, body))

    def get_company(self, company_id: str, principal: PrincipalDep, erp: ErpDep) -> CompanyResponse:
        with erp_http_errors():
            return CompanyResponse.of(erp.companies.get(principal, company_id))

    def list_accounts(
        self, company_id: str, principal: PrincipalDep, erp: ErpDep
    ) -> list[LedgerAccountResponse]:
        with erp_http_errors():
            return [
                LedgerAccountResponse.of(a) for a in erp.companies.accounts(principal, company_id)
            ]

    def create_account(
        self, company_id: str, body: LedgerAccountInput, principal: PrincipalDep, erp: ErpDep
    ) -> LedgerAccountResponse:
        with erp_http_errors():
            return LedgerAccountResponse.of(erp.companies.add_account(principal, company_id, body))


router = CompanyController()
