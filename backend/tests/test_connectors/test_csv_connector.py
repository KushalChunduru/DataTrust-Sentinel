import pytest

from app.connectors.base import ConnectionConfig, QueryBudget
from app.connectors.csv_connector import CSVConnector


@pytest.fixture
def connector(tmp_path):
    (tmp_path / "t.csv").write_text("id,amount\n1,2.5\n2,\n3,4.5\n", encoding="utf-8")
    return CSVConnector(ConnectionConfig(name="c", type="csv"), {"path": str(tmp_path)})


async def test_read_schema_and_profile(connector):
    assert await connector.test_connection()
    assert await connector.get_tables() == ["t.csv"]
    assert [c["column_name"] for c in (await connector.get_schema())["tables"]["t.csv"]] == ["id", "amount"]
    assert await connector.get_row_count("t.csv") == 3
    assert len(await connector.get_sample("t.csv", 10, QueryBudget(max_rows=2))) == 2
    metrics = await connector.get_profiling_metrics("t.csv")
    assert metrics["columns"]["amount"]["null_count"] == 1
    with pytest.raises(NotImplementedError):
        await connector.execute_query("SELECT 1")
