from contextlib import contextmanager
from datetime import date, datetime, timezone
from pathlib import Path
import sqlite3
from typing import Iterator

from wyzeo.models import FlightOffer, TrackedRoute, PriceObservation, AlertRecord
_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS tracked_routes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id INTEGER NOT NULL,
    origin TEXT NOT NULL,
    destination TEXT NOT NULL,
    depart_date TEXT NOT NULL,
    return_date TEXT,
    target_price REAL,
    currency TEXT NOT NULL,
    active INTEGER NOT NULL,  
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS price_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_id INTEGER NOT NULL REFERENCES tracked_routes(id) ON DELETE CASCADE,
    observed_at TEXT NOT NULL,
    price REAL NOT NULL,
    currency TEXT NOT NULL,
    airline TEXT NOT NULL,
    stops INTEGER NOT NULL,
    duration_minutes INTEGER NOT NULL,
    offer_signature TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS alert_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    route_id INTEGER NOT NULL REFERENCES tracked_routes(id) ON DELETE CASCADE,
    triggered_price REAL NOT NULL,
    sent_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_obs_route_time
    ON price_observations(route_id, observed_at);

CREATE INDEX IF NOT EXISTS idx_alerts_route_time
    ON alert_logs(route_id, sent_at);
"""


def _to_iso(dt: datetime) -> str:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).isoformat()


def _from_iso(value: str) -> datetime:
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _row_to_route(row: sqlite3.Row) -> TrackedRoute:
    return TrackedRoute(
        id=int(row["id"]),
        chat_id=int(row["chat_id"]),
        origin=str(row["origin"]),
        destination=str(row["destination"]),
        depart_date=date.fromisoformat(str(row["depart_date"])),
        return_date=date.fromisoformat(str(row["return_date"])) if row["return_date"] else None,
        target_price=float(row["target_price"]) if row["target_price"] is not None else None,
        currency=str(row["currency"]),
        active=bool(row["active"]),
        created_at=_from_iso(str(row["created_at"])),
    )


def _row_to_observation(row: sqlite3.Row) -> PriceObservation:
    return PriceObservation(
        id=int(row["id"]),
        route_id=int(row["route_id"]),
        observed_at=_from_iso(str(row["observed_at"])),
        price=float(row["price"]),
        currency=str(row["currency"]),
        airline=str(row["airline"]),
        stops=int(row["stops"]),
        duration_minutes=int(row["duration_minutes"]),
        offer_signature=str(row["offer_signature"]),
    )


class Database:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self.connection() as conn:
            conn.executescript(_SCHEMA_SQL)

    def add_route(self, route: TrackedRoute) -> TrackedRoute:
        created_at = route.created_at or datetime.now(timezone.utc)
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO tracked_routes (
                    chat_id, origin, destination, depart_date, return_date,
                    target_price, currency, active, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    route.chat_id,
                    route.origin,
                    route.destination,
                    route.depart_date.isoformat(),
                    route.return_date.isoformat() if route.return_date else None,
                    route.target_price,
                    route.currency,
                    1 if route.active else 0,
                    _to_iso(created_at),
                ),
            )
            route_id = int(cursor.lastrowid)
        return TrackedRoute(
            id=route_id,
            chat_id=route.chat_id,
            origin=route.origin,
            destination=route.destination,
            depart_date=route.depart_date,
            return_date=route.return_date,
            target_price=route.target_price,
            currency=route.currency,
            active=route.active,
            created_at=created_at,
        )

    def list_routes(self, chat_id: int | None = None, active_only: bool = True) -> list[TrackedRoute]:
        clauses: list[str] = []
        params: list[object] = []
        if chat_id is not None:
            clauses.append("chat_id = ?")
            params.append(chat_id)
        if active_only:
            clauses.append("active = 1")

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connection() as conn:
            rows = conn.execute(
                f"SELECT * FROM tracked_routes {where_sql} ORDER BY id ASC",
                params,
            ).fetchall()
        return [_row_to_route(r) for r in rows]

    def get_route(self, route_id: int) -> TrackedRoute | None:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM tracked_routes WHERE id = ?",
                (route_id,),
            ).fetchone()
        return _row_to_route(row) if row else None

    def deactivate_route(self, route_id: int, chat_id: int | None = None) -> bool:
        sql = "UPDATE tracked_routes SET active = 0 WHERE id = ? AND active = 1"
        params: list[object] = [route_id]
        if chat_id is not None:
            sql += " AND chat_id = ?"
            params.append(chat_id)

        with self.connection() as conn:
            cursor = conn.execute(sql, params)
        return cursor.rowcount > 0

    def record_observation(self, route_id: int, offer: FlightOffer) -> PriceObservation:
        observed_iso = _to_iso(offer.retrieved_at)
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO price_observations (
                    route_id, observed_at, price, currency,
                    airline, stops, duration_minutes, offer_signature
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    route_id,
                    observed_iso,
                    offer.price,
                    offer.currency,
                    offer.airline,
                    offer.stops,
                    offer.duration_minutes,
                    offer.offer_signature,
                ),
            )
            obs_id = int(cursor.lastrowid)
        return PriceObservation(
            id=obs_id,
            route_id=route_id,
            observed_at=offer.retrieved_at,
            price=offer.price,
            currency=offer.currency,
            airline=offer.airline,
            stops=offer.stops,
            duration_minutes=offer.duration_minutes,
            offer_signature=offer.offer_signature,
        )

    def get_observations(self, route_id: int, limit: int | None = None) -> list[PriceObservation]:
        sql = """
            SELECT * FROM price_observations
            WHERE route_id = ?
            ORDER BY observed_at ASC, id ASC
        """
        params: list[object] = [route_id]
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)

        with self.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [_row_to_observation(r) for r in rows]

    def log_alert(self, route_id: int, triggered_price: float, sent_at: datetime) -> AlertRecord:
        with self.connection() as conn:
            cursor = conn.execute(
                """
                INSERT INTO alert_logs (route_id, triggered_price, sent_at)
                VALUES (?, ?, ?)
                """,
                (route_id, triggered_price, _to_iso(sent_at)),
            )
            alert_id = int(cursor.lastrowid)
        return AlertRecord(
            id=alert_id,
            route_id=route_id,
            triggered_price=triggered_price,
            sent_at=sent_at,
        )

    def get_last_alert(self, route_id: int) -> AlertRecord | None:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT * FROM alert_logs
                WHERE route_id = ?
                ORDER BY sent_at DESC, id DESC
                LIMIT 1
                """,
                (route_id,),
            ).fetchone()
        if not row:
            return None
        return AlertRecord(
            id=int(row["id"]),
            route_id=int(row["route_id"]),
            triggered_price=float(row["triggered_price"]),
            sent_at=_from_iso(str(row["sent_at"])),
        )