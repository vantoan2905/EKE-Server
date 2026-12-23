from sqlalchemy import select
from sqlalchemy.orm import Session

from eke_ops.infrastructure.database.models import ErpCompany

from .company import Company


def to_company(row: ErpCompany) -> Company:
    return Company(
        id=row.id,
        organization_id=row.organization_id,
        name=row.name,
        abbr=row.abbr,
        currency=row.currency,
        default_warehouse_id=row.default_warehouse_id,
        created_at=row.created_at,
    )


class CompanyRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, organization_id: str, company_id: str) -> Company | None:
        row = self.session.get(ErpCompany, company_id)
        return to_company(row) if row and row.organization_id == organization_id else None

    def add(self, company: Company) -> Company:
        self.session.add(
            ErpCompany(
                id=company.id,
                organization_id=company.organization_id,
                name=company.name,
                abbr=company.abbr,
                currency=company.currency,
            )
        )
        self.session.flush()
        return company

    def set_default_warehouse(self, company_id: str, warehouse_id: str) -> None:
        self.session.get_one(ErpCompany, company_id).default_warehouse_id = warehouse_id
        self.session.flush()

    def list(self, organization_id: str) -> list[Company]:
        rows = self.session.scalars(
            select(ErpCompany)
            .where(ErpCompany.organization_id == organization_id)
            .order_by(ErpCompany.name)
        )
        return [to_company(row) for row in rows]
