from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from threading import Lock
from typing import Any

from utils import appointment_datetime


class Database:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = Lock()
        self.connection = sqlite3.connect(self.path, check_same_thread=False)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA foreign_keys = ON")

    @contextmanager
    def _cursor(self) -> Any:
        with self._lock:
            cursor = self.connection.cursor()
            try:
                yield cursor
                self.connection.commit()
            finally:
                cursor.close()

    def init(self) -> None:
        with self._cursor() as cursor:
            cursor.executescript(
                """
                CREATE TABLE IF NOT EXISTS users (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    telegram_id INTEGER NOT NULL UNIQUE,
                    username TEXT,
                    full_name TEXT,
                    phone TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS appointments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    user_id INTEGER NOT NULL,
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    full_name TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    telegram_username TEXT,
                    payment_status TEXT NOT NULL CHECK (payment_status IN ('not_paid', 'paid', 'waiting_payment_confirmation')),
                    appointment_status TEXT NOT NULL CHECK (appointment_status IN ('pending', 'confirmed', 'cancelled')),
                    reminder_time INTEGER,
                    reminder_sent_at TEXT,
                    payment_reference TEXT,
                    expires_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (user_id) REFERENCES users(id)
                );

                CREATE TABLE IF NOT EXISTS blocked_slots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    date TEXT NOT NULL,
                    time TEXT NOT NULL,
                    reason TEXT,
                    created_at TEXT NOT NULL
                );

                CREATE UNIQUE INDEX IF NOT EXISTS idx_users_telegram_id ON users(telegram_id);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_blocked_slots_datetime ON blocked_slots(date, time);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_active_appointments_slot
                ON appointments(date, time)
                WHERE appointment_status != 'cancelled';
                """
            )

    def close(self) -> None:
        with self._lock:
            self.connection.close()

    def _fetchone(self, query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
        with self._cursor() as cursor:
            cursor.execute(query, params)
            row = cursor.fetchone()
        return dict(row) if row else None

    def _fetchall(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        with self._cursor() as cursor:
            cursor.execute(query, params)
            rows = cursor.fetchall()
        return [dict(row) for row in rows]

    def upsert_user(
        self,
        telegram_id: int,
        username: str | None = None,
        full_name: str | None = None,
        phone: str | None = None,
    ) -> int:
        created_at = datetime.utcnow().isoformat()
        with self._cursor() as cursor:
            cursor.execute(
                """
                INSERT INTO users (telegram_id, username, full_name, phone, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(telegram_id) DO UPDATE SET
                    username = COALESCE(excluded.username, users.username),
                    full_name = COALESCE(excluded.full_name, users.full_name),
                    phone = COALESCE(excluded.phone, users.phone)
                """,
                (telegram_id, username, full_name, phone, created_at),
            )
            cursor.execute("SELECT id FROM users WHERE telegram_id = ?", (telegram_id,))
            return int(cursor.fetchone()["id"])

    def get_user_by_telegram_id(self, telegram_id: int) -> dict[str, Any] | None:
        return self._fetchone("SELECT * FROM users WHERE telegram_id = ?", (telegram_id,))

    def get_appointment_by_id(self, appointment_id: int) -> dict[str, Any] | None:
        return self._fetchone(
            """
            SELECT
                a.*,
                u.telegram_id AS user_telegram_id,
                u.username AS user_username
            FROM appointments a
            JOIN users u ON u.id = a.user_id
            WHERE a.id = ?
            """,
            (appointment_id,),
        )

    def create_draft_appointment(
        self,
        *,
        telegram_id: int,
        username: str | None,
        full_name: str,
        phone: str,
        date_value: str,
        time_value: str,
        expires_at: str | None,
    ) -> dict[str, Any] | None:
        user_id = self.upsert_user(
            telegram_id=telegram_id,
            username=username,
            full_name=full_name,
            phone=phone,
        )
        created_at = datetime.utcnow().isoformat()

        if self.slot_is_occupied(date_value, time_value):
            return None

        try:
            with self._cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO appointments (
                        user_id,
                        date,
                        time,
                        full_name,
                        phone,
                        telegram_username,
                        payment_status,
                        appointment_status,
                        reminder_time,
                        reminder_sent_at,
                        payment_reference,
                        expires_at,
                        created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, 'not_paid', 'pending', NULL, NULL, NULL, ?, ?)
                    """,
                    (
                        user_id,
                        date_value,
                        time_value,
                        full_name,
                        phone,
                        username,
                        expires_at,
                        created_at,
                    ),
                )
                appointment_id = int(cursor.lastrowid)
        except sqlite3.IntegrityError:
            return None

        return self.get_appointment_by_id(appointment_id)

    def list_available_slots(self, date_value: str, allowed_slots: tuple[str, ...]) -> list[str]:
        blocked = {
            row["time"]
            for row in self._fetchall("SELECT time FROM blocked_slots WHERE date = ?", (date_value,))
        }
        occupied = {
            row["time"]
            for row in self._fetchall(
                """
                SELECT time
                FROM appointments
                WHERE date = ?
                  AND appointment_status != 'cancelled'
                """,
                (date_value,),
            )
        }
        return [slot for slot in allowed_slots if slot not in blocked and slot not in occupied]

    def set_appointment_waiting_payment_confirmation(self, appointment_id: int) -> bool:
        with self._cursor() as cursor:
            cursor.execute(
                """
                UPDATE appointments
                SET payment_status = 'waiting_payment_confirmation',
                    expires_at = NULL
                WHERE id = ?
                  AND appointment_status != 'cancelled'
                  AND payment_status = 'not_paid'
                """,
                (appointment_id,),
            )
            return cursor.rowcount > 0

    def confirm_appointment_payment(self, appointment_id: int, payment_reference: str | None = None) -> bool:
        with self._cursor() as cursor:
            cursor.execute(
                """
                UPDATE appointments
                SET payment_status = 'paid',
                    appointment_status = 'confirmed',
                    payment_reference = COALESCE(?, payment_reference),
                    expires_at = NULL
                WHERE id = ?
                  AND appointment_status != 'cancelled'
                  AND payment_status != 'paid'
                """,
                (payment_reference, appointment_id),
            )
            return cursor.rowcount > 0

    def confirm_appointment_by_master(self, appointment_id: int) -> bool:
        with self._cursor() as cursor:
            cursor.execute(
                """
                UPDATE appointments
                SET appointment_status = 'confirmed',
                    payment_status = CASE
                        WHEN payment_status = 'waiting_payment_confirmation' THEN 'paid'
                        ELSE payment_status
                    END,
                    expires_at = NULL
                WHERE id = ?
                  AND appointment_status != 'cancelled'
                  AND (appointment_status != 'confirmed' OR payment_status = 'waiting_payment_confirmation')
                """,
                (appointment_id,),
            )
            return cursor.rowcount > 0

    def cancel_appointment(self, appointment_id: int) -> bool:
        with self._cursor() as cursor:
            cursor.execute(
                """
                UPDATE appointments
                SET appointment_status = 'cancelled',
                    expires_at = NULL
                WHERE id = ?
                  AND appointment_status != 'cancelled'
                """,
                (appointment_id,),
            )
            return cursor.rowcount > 0

    def set_reminder(self, appointment_id: int, reminder_hours: int | None) -> bool:
        with self._cursor() as cursor:
            cursor.execute(
                """
                UPDATE appointments
                SET reminder_time = ?,
                    reminder_sent_at = NULL
                WHERE id = ?
                  AND appointment_status != 'cancelled'
                """,
                (reminder_hours, appointment_id),
            )
            return cursor.rowcount > 0

    def mark_reminder_sent(self, appointment_id: int) -> None:
        with self._cursor() as cursor:
            cursor.execute(
                "UPDATE appointments SET reminder_sent_at = ? WHERE id = ?",
                (datetime.utcnow().isoformat(), appointment_id),
            )

    def get_user_upcoming_appointment(
        self,
        telegram_id: int,
        date_from: str | None = None,
        time_from: str | None = None,
    ) -> dict[str, Any] | None:
        query = [
            """
            SELECT
                a.*,
                u.telegram_id AS user_telegram_id
            FROM appointments a
            JOIN users u ON u.id = a.user_id
            WHERE u.telegram_id = ?
              AND a.appointment_status != 'cancelled'
              AND a.payment_status != 'not_paid'
            """
        ]
        params: list[Any] = [telegram_id]

        if date_from and time_from:
            query.append("AND (a.date > ? OR (a.date = ? AND a.time >= ?))")
            params.extend([date_from, date_from, time_from])
        elif date_from:
            query.append("AND a.date >= ?")
            params.append(date_from)

        query.append("ORDER BY a.date ASC, a.time ASC LIMIT 1")
        return self._fetchone(
            " ".join(query),
            tuple(params),
        )

    def get_user_active_appointments(self, telegram_id: int) -> list[dict[str, Any]]:
        return self._fetchall(
            """
            SELECT
                a.*,
                u.telegram_id AS user_telegram_id
            FROM appointments a
            JOIN users u ON u.id = a.user_id
            WHERE u.telegram_id = ?
              AND a.appointment_status != 'cancelled'
            ORDER BY a.date ASC, a.time ASC
            """,
            (telegram_id,),
        )

    def get_future_appointments(
        self,
        *,
        date_from: str | None = None,
        date_to: str | None = None,
        include_cancelled: bool = False,
        payment_statuses: tuple[str, ...] | None = None,
    ) -> list[dict[str, Any]]:
        query = [
            """
            SELECT
                a.*,
                u.telegram_id AS user_telegram_id
            FROM appointments a
            JOIN users u ON u.id = a.user_id
            WHERE 1 = 1
            """
        ]
        params: list[Any] = []

        if date_from:
            query.append("AND a.date >= ?")
            params.append(date_from)
        if date_to:
            query.append("AND a.date <= ?")
            params.append(date_to)
        if not include_cancelled:
            query.append("AND a.appointment_status != 'cancelled'")
        if payment_statuses:
            placeholders = ", ".join("?" for _ in payment_statuses)
            query.append(f"AND a.payment_status IN ({placeholders})")
            params.extend(payment_statuses)

        query.append("ORDER BY a.date ASC, a.time ASC")
        return self._fetchall(" ".join(query), tuple(params))

    def list_due_reminders(self, now_value: datetime, timezone) -> list[dict[str, Any]]:
        rows = self._fetchall(
            """
            SELECT
                a.*,
                u.telegram_id AS user_telegram_id
            FROM appointments a
            JOIN users u ON u.id = a.user_id
            WHERE a.appointment_status != 'cancelled'
              AND a.payment_status = 'paid'
              AND a.reminder_time IS NOT NULL
              AND a.reminder_sent_at IS NULL
            ORDER BY a.date ASC, a.time ASC
            """
        )

        due_rows: list[dict[str, Any]] = []
        for row in rows:
            appointment_dt = appointment_datetime(row["date"], row["time"], timezone)
            reminder_dt = appointment_dt - timedelta(hours=int(row["reminder_time"]))
            if reminder_dt <= now_value < appointment_dt:
                due_rows.append(row)
        return due_rows

    def cleanup_expired_pending_appointments(self, now_iso: str) -> int:
        with self._cursor() as cursor:
            cursor.execute(
                """
                UPDATE appointments
                SET appointment_status = 'cancelled'
                WHERE appointment_status = 'pending'
                  AND payment_status = 'not_paid'
                  AND expires_at IS NOT NULL
                  AND expires_at <= ?
                """,
                (now_iso,),
            )
            return cursor.rowcount

    def add_blocked_slot(self, date_value: str, time_value: str, reason: str | None) -> bool:
        if self.slot_is_occupied(date_value, time_value):
            return False

        try:
            with self._cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO blocked_slots (date, time, reason, created_at)
                    VALUES (?, ?, ?, ?)
                    """,
                    (date_value, time_value, reason, datetime.utcnow().isoformat()),
                )
        except sqlite3.IntegrityError:
            return False
        return True

    def slot_is_occupied(self, date_value: str, time_value: str) -> bool:
        blocked = self._fetchone(
            "SELECT id FROM blocked_slots WHERE date = ? AND time = ?",
            (date_value, time_value),
        )
        active_appointment = self._fetchone(
            """
            SELECT id
            FROM appointments
            WHERE date = ?
              AND time = ?
              AND appointment_status != 'cancelled'
            """,
            (date_value, time_value),
        )
        return bool(blocked or active_appointment)

    def list_blocked_slots(self, date_from: str | None = None) -> list[dict[str, Any]]:
        if date_from:
            return self._fetchall(
                "SELECT * FROM blocked_slots WHERE date >= ? ORDER BY date ASC, time ASC",
                (date_from,),
            )
        return self._fetchall("SELECT * FROM blocked_slots ORDER BY date ASC, time ASC")

    def remove_blocked_slot(self, blocked_slot_id: int) -> bool:
        with self._cursor() as cursor:
            cursor.execute("DELETE FROM blocked_slots WHERE id = ?", (blocked_slot_id,))
            return cursor.rowcount > 0
