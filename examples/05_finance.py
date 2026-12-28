"""Keep decimal ledger inputs in Decimal through the balance query."""

from decimal import Decimal
from balansis.finance import Ledger

ledger = Ledger()
ledger.transfer("cash", "revenue", Decimal("123.4567890123456789"))
assert ledger.decimal_balance() == Decimal(0)
assert ledger.decimal_balance("cash") == Decimal("123.4567890123456789")
assert ledger.decimal_balance("revenue") == Decimal("-123.4567890123456789")
print("Cash (Decimal):", ledger.decimal_balance("cash"))
print("Total (Decimal):", ledger.decimal_balance())
print("Use decimal_balance for decimal precision; balance exposes a float-based value.")
