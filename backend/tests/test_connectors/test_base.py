import pytest
from pydantic import ValidationError

from app.connectors.base import BudgetExceededError, ConnectionConfig, QueryBudget
from app.connectors.csv_connector import CSVConnector


def test_budget_limits_are_validated():
    with pytest.raises(ValidationError):
        QueryBudget(max_seconds=0)
    error = BudgetExceededError("max_rows", 10, 11)
    assert error.limit_name == "max_rows" and "11" in str(error)


def test_read_only_budget_blocks_writes(tmp_path):
    connector = CSVConnector(ConnectionConfig(name="c", type="csv"), {"path": str(tmp_path)})
    with pytest.raises(PermissionError):
        connector._enforce_read_only("delete from t", QueryBudget())
    connector._enforce_read_only("select 1", QueryBudget())
