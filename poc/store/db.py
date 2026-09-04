"""Operational store access. Postgres, loopback, one connection per request.

The cockpit connects as `billecart_app`, which cannot INSERT into member or
registration: people enter only through the `register()` function and leave only
through `erase_member()`, both SECURITY DEFINER in poc/store/schema.sql. That is
the deck's guardrail enforced by the database role, not by application code.
"""
from __future__ import annotations

import hashlib
import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row

STORE_URL = os.environ.get("BILLECART_STORE_URL", "")


class StoreUnavailable(RuntimeError):
    pass


@contextmanager
def conn():
    if not STORE_URL:
        raise StoreUnavailable("BILLECART_STORE_URL not set")
    try:
        c = psycopg.connect(STORE_URL, row_factory=dict_row, connect_timeout=5)
    except psycopg.OperationalError as e:
        raise StoreUnavailable(str(e)[:200]) from e
    try:
        yield c
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()


def new_id(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:32]


def q(sql: str, params: tuple = ()) -> list[dict]:
    with conn() as c:
        cur = c.execute(sql, params)
        return cur.fetchall() if cur.description else []


def one(sql: str, params: tuple = ()) -> dict | None:
    rows = q(sql, params)
    return rows[0] if rows else None
