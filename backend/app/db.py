"""Base de donnees : favoris, cache des donnees, compteur d'appels aux API."""
import time
from datetime import datetime, timezone

from sqlalchemy import (Boolean, false, inspect, Column, DDL, Float, Integer, MetaData, String, Table, Text, create_engine,
                        delete, event, insert, select, update)

from . import config

_kw = {"pool_pre_ping": True}
if config.DATABASE_URL.startswith("postgresql"):
    _kw["connect_args"] = {"prepare_threshold": None}  # compatible avec le pooler de Supabase
elif config.DATABASE_URL.startswith("sqlite"):
    _kw["connect_args"] = {"check_same_thread": False}

engine = create_engine(config.DATABASE_URL, **_kw)
if engine.dialect.name == 'postgresql':
    from sqlalchemy.dialects.postgresql import insert as upsert
else:
    from sqlalchemy.dialects.sqlite import insert as upsert
metadata = MetaData()


@event.listens_for(Table, "after_create")
def _protect_new_table(table, connection, **kwargs):
    """Protect new application tables in the same transaction as CREATE TABLE."""
    if table.metadata is metadata and connection.dialect.name == "postgresql":
        connection.execute(DDL("ALTER TABLE %(fullname)s ENABLE ROW LEVEL SECURITY").against(table))

favorites = Table("favorites", metadata,
                  Column("symbol", String(32), primary_key=True),
                  Column("added_at", Float, nullable=False))
cache = Table("cache", metadata,
              Column("key", String(200), primary_key=True),
              Column("payload", Text, nullable=False),
              Column("fetched_at", Float, nullable=False))
usage = Table("usage", metadata,
              Column("provider", String(32), primary_key=True),
              Column("day", String(10), primary_key=True),
              Column("count", Integer, nullable=False))


def ping():
    with engine.connect() as connection:
        connection.execute(select(1)).scalar_one()


def init():
    with engine.begin() as conn:
        metadata.create_all(conn)
        if 'portfolio_name' not in {col['name'] for col in inspect(conn).get_columns('positions')}:
            conn.exec_driver_sql("ALTER TABLE positions ADD COLUMN portfolio_name VARCHAR(48) NOT NULL DEFAULT 'Principal'")
        # Les montants antérieurs à la v8 sont communs, sans attribution implicite.
        if 'portfolio_name' not in {col['name'] for col in inspect(conn).get_columns('cash')}:
            conn.exec_driver_sql("ALTER TABLE cash ADD COLUMN portfolio_name VARCHAR(48)")
        columns = {col['name'] for col in inspect(conn).get_columns('alerts')}
        # Les alertes antérieures restent à usage unique, même si déjà déclenchées.
        if 'recurring' not in columns:
            conn.exec_driver_sql("ALTER TABLE alerts ADD COLUMN recurring BOOLEAN NOT NULL DEFAULT FALSE")
        if 'observed_at' not in columns:
            conn.exec_driver_sql("ALTER TABLE alerts ADD COLUMN observed_at DOUBLE PRECISION")


        for name in ('alerts', 'alert_events'):
            fields = {col['name'] for col in inspect(conn).get_columns(name)}
            if 'daily' not in fields:
                conn.exec_driver_sql(f"ALTER TABLE {name} ADD COLUMN daily BOOLEAN NOT NULL DEFAULT FALSE")
            if 'daily_change' not in fields:
                conn.exec_driver_sql(f"ALTER TABLE {name} ADD COLUMN daily_change DOUBLE PRECISION")


def today():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


# ---- favoris
def list_favorites():
    with engine.connect() as c:
        rows = c.execute(select(favorites.c.symbol).order_by(favorites.c.added_at)).all()
    return [r[0] for r in rows]


def is_favorite(symbol):
    with engine.connect() as c:
        return c.execute(select(favorites.c.symbol).where(favorites.c.symbol == symbol)).first() is not None


def add_favorite(symbol):
    if is_favorite(symbol):
        return
    with engine.begin() as c:
        c.execute(insert(favorites).values(symbol=symbol, added_at=time.time()))


def remove_favorite(symbol):
    with engine.begin() as c:
        c.execute(delete(favorites).where(favorites.c.symbol == symbol))


# ---- cache
def cache_get(key):
    with engine.connect() as c:
        row = c.execute(select(cache.c.payload, cache.c.fetched_at).where(cache.c.key == key)).first()
    return (row[0], row[1]) if row else None


def cache_set(key, payload):
    values = {'payload': payload, 'fetched_at': time.time()}
    statement = upsert(cache).values(key=key, **values)
    with engine.begin() as c:
        c.execute(statement.on_conflict_do_update(index_elements=[cache.c.key], set_=values))


# ---- compteur d'appels (par fournisseur et par jour UTC)
def usage_get(provider):
    with engine.connect() as c:
        row = c.execute(select(usage.c.count).where(usage.c.provider == provider,
                                                    usage.c.day == today())).first()
    return row[0] if row else 0


def usage_set(provider, n):
    with engine.begin() as c:
        r = c.execute(update(usage).where(usage.c.provider == provider, usage.c.day == today())
                      .values(count=n))
        if r.rowcount == 0:
            c.execute(insert(usage).values(provider=provider, day=today(), count=n))


def increment(provider, n=1, limit=None, search_limit=None):
    """Réservation journalière en une seule écriture, y compris au premier appel."""
    if limit is not None and n > limit:
        return False
    day = today()
    statement = upsert(usage).values(provider=provider, day=day, count=n)
    statement = statement.on_conflict_do_update(
        index_elements=[usage.c.provider, usage.c.day],
        set_={'count': usage.c.count + n},
        where=usage.c.count + n <= limit if limit is not None else None)
    with engine.begin() as c:
        # Une seule transaction réserve les deux compteurs, même entre processus.
        if search_limit is not None:
            counter = 'screener_av' if provider == 'alphavantage' else 'screener'
            search = upsert(usage).values(provider=counter, day=day, count=n)
            search = search.on_conflict_do_update(
                index_elements=[usage.c.provider, usage.c.day], set_={'count': usage.c.count + n},
                where=usage.c.count + n <= search_limit)
            if n > search_limit or c.execute(search.returning(usage.c.count)).scalar_one_or_none() is None:
                return False
        if c.execute(statement.returning(usage.c.count)).scalar_one_or_none() is None:
            c.rollback()
            return False
        return True


def usage_add(provider, n=1):
    increment(provider, n)

# Étape 3 : données personnelles persistantes.
positions = Table('positions', metadata,
    Column('portfolio_name', String(48), nullable=False, server_default='Principal'),
    Column('id', String(36), primary_key=True), Column('symbol', String(32), nullable=False),
    Column('quantity', Float, nullable=False), Column('entry_price', Float, nullable=False),
    Column('currency', String(3), nullable=False))
alerts = Table('alerts', metadata,
    Column('id', String(36), primary_key=True), Column('symbol', String(32), nullable=False),
    Column('threshold', Float, nullable=False), Column('direction', String(8), nullable=False),
    Column('currency', String(3), nullable=False), Column('triggered_at', Float), Column('price', Float),
    Column('recurring', Boolean, nullable=False, server_default=false()),
    Column('daily', Boolean, nullable=False, server_default=false()), Column('daily_change', Float),
    Column('observed_at', Float))
alert_events = Table('alert_events', metadata,
    Column('id', String(36), primary_key=True),
    Column('daily', Boolean, nullable=False, server_default=false()), Column('daily_change', Float),
    Column('alert_id', String(36), nullable=False, index=True),
    Column('symbol', String(32), nullable=False), Column('direction', String(8), nullable=False),
    Column('threshold', Float, nullable=False), Column('price', Float, nullable=False),
    Column('currency', String(3), nullable=False), Column('triggered_at', Float, nullable=False),
    Column('market_time', String(64), nullable=False))
subscriptions = Table('push_subscriptions', metadata,
    Column('id', String(64), primary_key=True), Column('payload', Text, nullable=False))
deliveries = Table('push_deliveries', metadata,
    Column('id', String(110), primary_key=True), Column('sent_at', Float, nullable=False))


def records(table):
    with engine.connect() as c:
        return [dict(r) for r in c.execute(select(table)).mappings()]

screener = Table('screener', metadata,
    Column('symbol', String(32), primary_key=True),
    Column('attempted_at', Float, nullable=False), Column('updated_at', Float),
    Column('payload', Text), Column('sector', String(80)), Column('country', String(8)),
    Column('market_cap', Float), Column('error', Text))

# Tables additives. Une position existante reste le lot d'achat initial.
ledger = Table('ledger', metadata,
    Column('id', String(36), primary_key=True),
    Column('position_id', String(36), nullable=False, index=True),
    Column('kind', String(10), nullable=False), Column('day', String(10)),
    Column('quantity', Float), Column('price', Float, nullable=False),
    Column('fees', Float, nullable=False))

valuations = Table('valuations', metadata,
    Column('day', String(10), primary_key=True),
    Column('currency', String(3), primary_key=True),
    Column('value', Float, nullable=False))

cash = Table('cash', metadata,
    Column('portfolio_name', String(48)),
    Column('id', String(36), primary_key=True),
    Column('day', String(10), nullable=False),
    Column('currency', String(3), nullable=False),
    Column('kind', String(10), nullable=False),
    Column('amount', String(24), nullable=False))

cash_values = Table('cash_values', metadata,
    Column('day', String(10), primary_key=True),
    Column('currency', String(3), primary_key=True),
    Column('value', Float, nullable=False))

portfolio_values = Table('portfolio_values', metadata,
    Column('portfolio_name', String(48), primary_key=True),
    Column('currency', String(3), primary_key=True),
    Column('day', String(10), primary_key=True),
    Column('value', Float, nullable=False),
    Column('cash', Float),
    Column('journal', String(64), nullable=False))
