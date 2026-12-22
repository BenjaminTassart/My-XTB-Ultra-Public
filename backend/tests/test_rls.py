from sqlalchemy import Column, Integer, MetaData, Table, create_mock_engine

from app import db


def statements(dialect, metadata):
    sql = []

    def record(statement, *args, **kwargs):
        sql.append(str(statement.compile(dialect=engine.dialect)))

    engine = create_mock_engine(dialect + "://", record)
    metadata.create_all(engine)
    return sql


def test_new_postgres_tables_are_protected(monkeypatch):
    metadata = MetaData()
    monkeypatch.setattr(db, "metadata", metadata)
    Table("future table", metadata, Column("id", Integer), schema="Test Schema")
    sql = statements("postgresql", metadata)
    assert len(sql) == 2 and "CREATE TABLE" in sql[0]
    assert sql[1] == 'ALTER TABLE "Test Schema"."future table" ENABLE ROW LEVEL SECURITY'


def test_no_rls_on_sqlite_or_other_metadata():
    assert not any("ROW LEVEL SECURITY" in s for s in statements("sqlite", db.metadata))
    foreign = MetaData()
    Table("unrelated", foreign, Column("id", Integer))
    assert len(statements("postgresql", foreign)) == 1
