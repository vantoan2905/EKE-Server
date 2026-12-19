"""Manage user membership and account links in one database transaction."""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import Account, User, Workspace
from eke_ops.modules.users.dto.member_response import MemberResponse
from eke_ops.modules.users.dto.membership_settings import MembershipSettings
from eke_ops.modules.users.dto.workspace_summary import WorkspaceSummary


class MembershipRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def members(self, organization_id: str) -> list[MemberResponse]:
        rows = self.session.execute(
            select(User, Account.email)
            .outerjoin(Account, Account.user_id == User.id)
            .where(User.organization_id == organization_id)
            .order_by(User.name, User.id)
        ).all()
        return [self._member(user, email) for user, email in rows]

    def workspaces(self, organization_id: str) -> list[WorkspaceSummary]:
        return [
            WorkspaceSummary(id=row.id, name=row.name)
            for row in self.session.scalars(
                select(Workspace)
                .where(Workspace.organization_id == organization_id)
                .order_by(Workspace.name)
            )
        ]

    def assign(
        self, organization_id: str, email: str, settings: MembershipSettings
    ) -> MemberResponse | None:
        account = self.session.scalar(
            select(Account).where(Account.email == email.strip().lower()).with_for_update()
        )
        if account is None or account.user_id is not None:
            return None
        user = User(id=str(uuid4()), organization_id=organization_id, name=account.display_name)
        self._apply(user, settings)
        self.session.add(user)
        self.session.flush()
        account.user_id = user.id
        return self._member(user, account.email)

    def update(
        self,
        organization_id: str,
        user_id: str,
        settings: MembershipSettings,
        *,
        may_manage_platform: bool,
    ) -> MemberResponse | None:
        user = self.session.scalar(
            select(User)
            .where(User.id == user_id, User.organization_id == organization_id)
            .with_for_update()
        )
        if user is None or (user.role == "Platform Admin" and not may_manage_platform):
            return None
        self._apply(user, settings)
        email = self.session.scalar(select(Account.email).where(Account.user_id == user.id))
        return self._member(user, email)

    @staticmethod
    def _apply(user: User, settings: MembershipSettings) -> None:
        user.role = settings.role
        user.departments = sorted(set(settings.departments))
        user.projects = sorted(set(settings.projects))

    @staticmethod
    def _member(user: User, email: str | None) -> MemberResponse:
        return MemberResponse(
            user_id=user.id,
            name=user.name,
            email=email,
            role=user.role,
            departments=user.departments,
            projects=user.projects,
        )
