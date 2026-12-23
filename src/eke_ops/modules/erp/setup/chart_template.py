"""The standard chart of accounts created with every company, after ERPNext's."""

from .account_template import AccountTemplate

ROOT_TYPES = ("Asset", "Liability", "Equity", "Income", "Expense")

# Roles name the default account a posting uses; every role must appear once.
ROLES = (
    "cash",
    "bank",
    "receivable",
    "stock",
    "input_tax",
    "payable",
    "output_tax",
    "srbnb",
    "equity",
    "income",
    "cogs",
    "stock_adjustment",
    "expense",
)

STANDARD_CHART = (
    AccountTemplate("Application of Funds (Assets)", None, "Asset", is_group=True),
    AccountTemplate("Current Assets", "Application of Funds (Assets)", "Asset", is_group=True),
    AccountTemplate("Cash", "Current Assets", "Asset", "Cash", role="cash"),
    AccountTemplate("Bank", "Current Assets", "Asset", "Bank", role="bank"),
    AccountTemplate("Debtors", "Current Assets", "Asset", "Receivable", role="receivable"),
    AccountTemplate("Stock In Hand", "Current Assets", "Asset", "Stock", role="stock"),
    AccountTemplate("Input Tax", "Current Assets", "Asset", "Tax", role="input_tax"),
    AccountTemplate("Source of Funds (Liabilities)", None, "Liability", is_group=True),
    AccountTemplate(
        "Current Liabilities", "Source of Funds (Liabilities)", "Liability", is_group=True
    ),
    AccountTemplate("Creditors", "Current Liabilities", "Liability", "Payable", role="payable"),
    AccountTemplate("Output Tax", "Current Liabilities", "Liability", "Tax", role="output_tax"),
    AccountTemplate(
        "Stock Received But Not Billed",
        "Current Liabilities",
        "Liability",
        "Stock Received But Not Billed",
        role="srbnb",
    ),
    AccountTemplate("Equity", None, "Equity", is_group=True),
    AccountTemplate("Capital Stock", "Equity", "Equity", "Equity", role="equity"),
    AccountTemplate("Income", None, "Income", is_group=True),
    AccountTemplate("Sales", "Income", "Income", "Income Account", role="income"),
    AccountTemplate("Expenses", None, "Expense", is_group=True),
    AccountTemplate("Cost of Goods Sold", "Expenses", "Expense", "Cost of Goods Sold", role="cogs"),
    AccountTemplate(
        "Stock Adjustment", "Expenses", "Expense", "Stock Adjustment", role="stock_adjustment"
    ),
    AccountTemplate("Purchase Expenses", "Expenses", "Expense", "Expense Account", role="expense"),
)
