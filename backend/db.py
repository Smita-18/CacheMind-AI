import os
from psycopg2.pool import ThreadedConnectionPool
from psycopg2.extras import RealDictCursor

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:admin@127.0.0.1:5432/shop")
pool = ThreadedConnectionPool(1, 10, dsn=DATABASE_URL)

def query_one(sql, params):
    conn = pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(sql, params)
            row = cur.fetchone()
        conn.commit()
        return row
    finally:
        pool.putconn(conn)