from collections.abc import Callable
from contextlib import AbstractContextManager

from eke_ops.modules.identity.dto import DocumentScope
from eke_ops.modules.identity.policy import (
    ROLE_PERMISSIONS,
    AuthorizationDenied,
    Principal,
    require_authorization,
)
from eke_ops.modules.identity.ports import AuditDecision
from eke_ops.modules.users.dto.identity_response import IdentityResponse
from eke_ops.modules.users.dto.member_response import MemberResponse
from eke_ops.modules.users.dto.membership_create import MembershipCreate
from eke_ops.modules.users.dto.membership_settings import MembershipSettings
from eke_ops.modules.users.membership_repository import MembershipRepository


class MembershipService:
    def __init__(
        self,
        open_memberships: Callable[[], AbstractContextManager[MembershipRepository]],
        audit: AuditDecision,
    ) -> None:
        self.open_memberships = open_memberships
        self.audit = audit

    def identity(self, principal: Principal) -> IdentityResponse:
        with self.open_memberships() as repo:
            workspaces = repo.workspaces(principal.organization_id)
        return IdentityResponse(
            user_id=principal.user_id,
            organization_id=principal.organization_id,
            role=principal.role,
            departments=sorted(principal.departments),
            projects=sorted(principal.projects),
            capabilities=sorted(ROLE_PERMISSIONS.get(principal.role, ())),
            workspaces=workspaces,
        )

    def _require(
        self, principal: Principal, organization_id: str, settings: MembershipSettings | None = None
    ) -> None:
        action = "identity:membership:manage"
        try:
            require_authorization(
                principal, action, DocumentScope(organization_id, organization_id)
            )
            if settings:
                if (
                    not set(settings.departments) <= principal.departments
                    or not set(settings.projects) <= principal.projects
                ):
                    raise AuthorizationDenied("scope_denied")
                if settings.role == "Platform Admin" and principal.role != "Platform Admin":
                    raise AuthorizationDenied("role_denied")
        except AuthorizationDenied as exc:
            self.audit(principal, action, "organization", organization_id, False, exc.reason)
            raise

    def list(self, principal: Principal, organization_id: str) -> list[MemberResponse]:
        self._require(principal, organization_id)
        with self.open_memberships() as repo:
            result = repo.members(organization_id)
        self.audit(
            principal, "identity:membership:manage", "organization", organization_id, True, "listed"
        )
        return result

    def assign(
        self, principal: Principal, organization_id: str, settings: MembershipCreate
    ) -> MemberResponse:
        self._require(principal, organization_id, settings)
        with self.open_memberships() as repo:
            member = repo.assign(organization_id, settings.email, settings)
            if member is None:
                raise ValueError("Account is unavailable for membership assignment")
        self.audit(
            principal, "identity:membership:manage", "user", member.user_id, True, "assigned"
        )
        return member

    def update(
        self, principal: Principal, organization_id: str, user_id: str, settings: MembershipSettings
    ) -> MemberResponse:
        self._require(principal, organization_id, settings)
        if user_id == principal.user_id:
            self.audit(
                principal,
                "identity:membership:manage",
                "user",
                user_id,
                False,
                "self_change_denied",
            )
            raise AuthorizationDenied("self_change_denied")
        with self.open_memberships() as repo:
            member = repo.update(
                organization_id,
                user_id,
                settings,
                may_manage_platform=principal.role == "Platform Admin",
            )
            if member is None:
                raise LookupError("Member not found")
        self.audit(principal, "identity:membership:manage", "user", user_id, True, "updated")
        return member
