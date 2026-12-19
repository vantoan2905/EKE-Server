from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from eke_ops.api.dependencies import get_membership_service
from eke_ops.modules.identity.policy import AuthorizationDenied, Principal
from eke_ops.modules.users.controller import get_demo_principal
from eke_ops.modules.users.dto.identity_response import IdentityResponse
from eke_ops.modules.users.dto.member_response import MemberResponse
from eke_ops.modules.users.dto.membership_create import MembershipCreate
from eke_ops.modules.users.dto.membership_settings import MembershipSettings
from eke_ops.modules.users.service.membership_service import MembershipService

PrincipalDep = Annotated[Principal, Depends(get_demo_principal)]
MembershipDep = Annotated[MembershipService, Depends(get_membership_service)]


class MembershipController(APIRouter):
    def __init__(self) -> None:
        super().__init__(tags=["Identity and access"])
        self.add_api_route(
            "/identity/me", self.identity, methods=["GET"], response_model=IdentityResponse
        )
        self.add_api_route(
            "/organizations/{organization_id}/members",
            self.members,
            methods=["GET"],
            response_model=list[MemberResponse],
        )
        self.add_api_route(
            "/organizations/{organization_id}/members",
            self.assign,
            methods=["POST"],
            response_model=MemberResponse,
            status_code=201,
        )
        self.add_api_route(
            "/organizations/{organization_id}/members/{user_id}",
            self.update,
            methods=["PATCH"],
            response_model=MemberResponse,
        )

    def identity(self, principal: PrincipalDep, service: MembershipDep) -> IdentityResponse:
        return service.identity(principal)

    def members(
        self, organization_id: str, principal: PrincipalDep, service: MembershipDep
    ) -> list[MemberResponse]:
        try:
            return service.list(principal, organization_id)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "Membership administration denied") from exc

    def assign(
        self,
        organization_id: str,
        body: MembershipCreate,
        principal: PrincipalDep,
        service: MembershipDep,
    ) -> MemberResponse:
        try:
            return service.assign(principal, organization_id, body)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "Membership administration denied") from exc
        except ValueError as exc:
            raise HTTPException(409, "Account unavailable for membership assignment") from exc

    def update(
        self,
        organization_id: str,
        user_id: str,
        body: MembershipSettings,
        principal: PrincipalDep,
        service: MembershipDep,
    ) -> MemberResponse:
        try:
            return service.update(principal, organization_id, user_id, body)
        except AuthorizationDenied as exc:
            raise HTTPException(403, "Membership administration denied") from exc
        except LookupError as exc:
            raise HTTPException(404, "Member not found") from exc


router = MembershipController()
