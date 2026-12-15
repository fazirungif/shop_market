from __future__ import annotations
from contextlib import contextmanager
from typing import Iterator
import mysql.connector
from mysql.connector import Error

DB_CONFIG = {
    "host": "localhost",
    "user": "root",
    "password": "root1234",
    "database": "internet_shop",
    "charset": "utf8mb4",
}


def _to_mysql(sql: str) -> str:
    return sql.replace("?", "%s")


class Database:

    def __init__(self, config: dict | None = None) -> None:
        self.config = config if config is not None else DB_CONFIG

    def connect(self):
        return mysql.connector.connect(**self.config)

    @contextmanager
    def session(self) -> Iterator:
        connection = self.connect()
        cursor = connection.cursor(dictionary=True, buffered=True)
        try:
            yield connection, cursor
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            cursor.close()
            connection.close()

    def initialize(self, seed: bool = True) -> None:
        try:
            connection = self.connect()
            cursor = connection.cursor(buffered=True)
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            connection.close()
        except Error as e:
            raise RuntimeError(
                f"Не удалось подключиться к MySQL.\n"
                f"Проверь настройки в DB_CONFIG.\n"
                f"Ошибка: {e}"
            ) from e

    def query(self, sql: str, params: tuple = ()) -> list[dict]:
        with self.session() as (connection, cursor):
            cursor.execute(_to_mysql(sql), params)
            rows = cursor.fetchall()
            return list(rows) if rows else []

    def query_one(self, sql: str, params: tuple = ()) -> dict | None:
        with self.session() as (connection, cursor):
            cursor.execute(_to_mysql(sql), params)
            row = cursor.fetchone()
            return row if row is not None else None

    def insert(self, sql: str, params: tuple = ()) -> int:
        with self.session() as (connection, cursor):
            cursor.execute(_to_mysql(sql), params)
            return int(cursor.lastrowid)

    def execute(self, sql: str, params: tuple = ()) -> int:
        with self.session() as (connection, cursor):
            cursor.execute(_to_mysql(sql), params)
            return int(cursor.rowcount)