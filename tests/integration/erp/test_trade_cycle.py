"""Run the selling and buying cycles through the ERP API against a test database.

Requires EKE_TEST_DATABASE_URL pointing at a migrated database loaded with
EKE-Infra/mock_data/seed.py.
"""

import os
from decimal import Decimal
from secrets import token_urlsafe
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from eke_ops.api.app import EkeApplication
from eke_ops.core.config import Settings

D = Decimal


@pytest.fixture
def api():
    database_url = os.getenv("EKE_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("set EKE_TEST_DATABASE_URL to a migrated test database")
    app = EkeApplication(
        Settings(
            env={
                "DATABASE_URL": database_url,
                "ENABLE_DEMO_AUTH": "true",
                "JWT_SECRET_KEY": token_urlsafe(48),
            }
        )
    )
    engine = app.state.services.engine
    suffix = uuid4().hex[:8]
    password = token_urlsafe()
    emails = {user: f"{user}-{suffix}@example.test" for user in ("user-admin", "user-eng")}
    with TestClient(app) as client:
        headers = {}
        try:
            for user, email in emails.items():
                client.post(
                    "/api/v1/auth/register",
                    json={"email": email, "password": password, "display_name": "ERP"},
                )
                with engine.begin() as connection:
                    connection.execute(
                        text("UPDATE eke_dev.accounts SET user_id=:user WHERE email=:email"),
                        {"user": user, "email": email},
                    )
                token = client.post(
                    "/api/v1/auth/login", json={"email": email, "password": password}
                ).json()["access_token"]
                headers[user] = {"Authorization": f"Bearer {token}"}
            yield client, headers, suffix
        finally:
            with engine.begin() as connection:
                # Ledgers and lines go with their documents; masters stay referenced until then.
                companies = "SELECT id FROM eke_dev.erp_companies WHERE name LIKE :name"
                documents = (
                    f"SELECT id FROM eke_dev.erp_documents WHERE company_id IN ({companies})"
                )
                for statement in (
                    f"DELETE FROM eke_dev.erp_document_lines WHERE document_id IN ({documents})",
                    f"UPDATE eke_dev.erp_documents SET amended_from = NULL WHERE id IN ({documents})",
                    f"DELETE FROM eke_dev.erp_documents WHERE id IN ({documents})",
                    "DELETE FROM eke_dev.erp_companies WHERE name LIKE :name",
                ):
                    connection.execute(text(statement), {"name": f"%{suffix}"})
                for table, column in (("erp_items", "code"), ("erp_parties", "name")):
                    connection.execute(
                        text(f"DELETE FROM eke_dev.{table} WHERE {column} LIKE :name"),
                        {"name": f"%{suffix}"},
                    )
                connection.execute(
                    text("DELETE FROM eke_dev.accounts WHERE email = ANY(:emails)"),
                    {"emails": list(emails.values())},
                )


def call(client, method, path, headers, expected=200, **kwargs):
    response = client.request(method, f"/api/v1/erp{path}", headers=headers, **kwargs)
    assert response.status_code == expected, response.text
    return response.json() if response.content else None


def document(client, headers, doctype, body, expected=201):
    return call(client, "POST", f"/documents/{doctype}", headers, expected, json=body)


def action(client, headers, doctype, record, name, expected=200):
    return call(client, "POST", f"/documents/{doctype}/{record['id']}/{name}", headers, expected)


def make(client, headers, source_type, source, target):
    return call(
        client, "POST", f"/documents/{source_type}/{source['id']}/make/{target}", headers, 201
    )


def test_trade_cycle_posts_balanced_ledgers_and_stock(api):
    client, headers, suffix = api
    admin = headers["user-admin"]
    company = call(
        client,
        "POST",
        "/companies",
        admin,
        201,
        json={"name": f"Northstar Trading {suffix}", "abbr": f"T{suffix[:4]}"},
    )
    accounts = {
        a["role"]: a["id"]
        for a in call(client, "GET", f"/companies/{company['id']}/accounts", admin)
    }
    assert {"receivable", "payable", "stock", "cogs", "srbnb", "bank"} <= set(accounts)
    company_id = company["id"]
    customer = call(client, "POST", "/customers", admin, 201, json={"name": f"Contoso {suffix}"})
    supplier = call(client, "POST", "/suppliers", admin, 201, json={"name": f"Globex {suffix}"})
    item = call(
        client,
        "POST",
        "/items",
        admin,
        201,
        json={"code": f"W-{suffix}", "name": "Widget", "selling_rate": "50", "buying_rate": "30"},
    )
    line = {"item_id": item["id"], "qty": "10"}

    # Buy ten widgets: order, receive, invoice, pay.
    order = document(
        client,
        admin,
        "purchase-order",
        {"company_id": company_id, "party_id": supplier["id"], "lines": [line]},
    )
    order = action(client, admin, "purchase-order", order, "submit")
    assert order["status"] == "To Receive and Bill"
    receipt = action(
        client,
        admin,
        "purchase-receipt",
        make(client, admin, "purchase-order", order, "purchase-receipt"),
        "submit",
    )
    bill = action(
        client,
        admin,
        "purchase-invoice",
        make(client, admin, "purchase-order", order, "purchase-invoice"),
        "submit",
    )
    assert D(bill["outstanding_amount"]) == D("300")

    # Sell four: order, deliver, invoice, collect part of it.
    sale = document(
        client,
        admin,
        "sales-order",
        {
            "company_id": company_id,
            "party_id": customer["id"],
            "tax_rate": "10",
            "lines": [{"item_id": item["id"], "qty": "4"}],
        },
    )
    sale = action(client, admin, "sales-order", sale, "submit")
    delivery = action(
        client,
        admin,
        "delivery-note",
        make(client, admin, "sales-order", sale, "delivery-note"),
        "submit",
    )
    invoice = action(
        client,
        admin,
        "sales-invoice",
        make(client, admin, "sales-order", sale, "sales-invoice"),
        "submit",
    )
    assert D(invoice["grand_total"]) == D("220")
    payment = make(client, admin, "sales-invoice", invoice, "payment-entry")
    payment = action(client, admin, "payment-entry", payment, "submit")

    reports = f"?company_id={company_id}"
    stock = call(client, "GET", f"/reports/stock-balance{reports}", admin)
    assert [(D(r["actual_qty"]), D(r["stock_value"])) for r in stock] == [(D(6), D("180"))]
    trial = call(client, "GET", f"/reports/trial-balance{reports}", admin)
    assert sum(D(r["closing"]) for r in trial) == 0
    closing = {r["account_id"]: D(r["closing"]) for r in trial}
    assert closing[accounts["cogs"]] == D("120")
    assert closing[accounts["srbnb"]] == 0
    assert closing[accounts["receivable"]] == 0  # Paid in full.
    profit = call(client, "GET", f"/reports/profit-and-loss{reports}", admin)
    assert (D(profit["income"]), D(profit["net_profit"])) == (D("200"), D("80"))
    sheet = call(client, "GET", f"/reports/balance-sheet{reports}", admin)
    assert D(sheet["assets"]) == D(sheet["liabilities"]) + D(sheet["equity"]) + D(
        sheet["unclosed_profit"]
    )
    payables = call(client, "GET", f"/reports/accounts-payable{reports}", admin)
    assert [(r["name"], r["bucket"]) for r in payables] == [(bill["name"], "0-30")]

    # Cancelling needs the chain undone from the end; postings then net to zero.
    action(client, admin, "sales-order", sale, "cancel", expected=409)
    for doctype, record in (
        ("payment-entry", payment),
        ("sales-invoice", invoice),
        ("delivery-note", delivery),
        ("sales-order", sale),
    ):
        assert action(client, admin, doctype, record, "cancel")["status"] == "Cancelled"
    stock = call(client, "GET", f"/reports/stock-balance{reports}", admin)
    assert [D(r["actual_qty"]) for r in stock] == [D(10)]
    ledger = call(
        client, "GET", f"/reports/general-ledger{reports}&voucher_id={receipt['id']}", admin
    )
    assert {r["voucher_name"] for r in ledger} == {receipt["name"]}


def test_erp_access_needs_an_erp_role(api):
    client, headers, suffix = api
    employee = headers["user-eng"]
    call(client, "GET", "/companies", employee, 403)
    call(client, "POST", "/items", employee, 403, json={"code": f"X-{suffix}", "name": "X"})
    call(client, "GET", "/documents/sales-order", employee, 403)
    call(client, "GET", "/documents/unknown-type", headers["user-admin"], 422)
    call(client, "GET", "/documents/sales-order/doc-missing", headers["user-admin"], 404)
