"""DB 연결. 로컬 PostgreSQL(127.0.0.1)에 읽기 전용으로 붙는다. 비밀번호는 .env의 GEO_DB_PASSWORD.

연결 하나를 프로세스 전체가 같이 쓴다(끊겼으면 다시 연다). API에 동시에 요청이 오면 이 연결에서 차례로 처리된다.
"""
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
_conn = None


def conn() -> psycopg.Connection:
    global _conn
    if _conn is None or _conn.closed:
        _conn = psycopg.connect(host="127.0.0.1", port=5432, dbname="geo", user="geo",
                                password=os.environ["GEO_DB_PASSWORD"], autocommit=True)
        _conn.read_only = True   # 엔진은 읽기만 한다
    return _conn
