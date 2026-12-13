import random, psycopg2
from psycopg2.extras import execute_values
from faker import Faker

fake = Faker()
import os
conn = psycopg2.connect(os.getenv("DATABASE_URL", "postgresql://postgres:admin@127.0.0.1:5432/shop"))
cur = conn.cursor()
cur.execute("""
DROP TABLE IF EXISTS orders; DROP TABLE IF EXISTS products;
CREATE TABLE products(id SERIAL PRIMARY KEY, name TEXT, category TEXT, price NUMERIC(10,2), description TEXT);
CREATE TABLE orders(id SERIAL PRIMARY KEY, product_id INT, quantity INT, order_date DATE);
""")
cats = ["Electronics", "Books", "Clothing", "Home", "Sports"]
products = [(fake.catch_phrase(), random.choice(cats), round(random.uniform(5, 500), 2), fake.text(300))
            for _ in range(10_000)]
execute_values(cur, "INSERT INTO products(name,category,price,description) VALUES %s", products)
orders = [(random.randint(1, 10_000), random.randint(1, 5), fake.date_between("-2y", "today"))
          for _ in range(500_000)]
execute_values(cur, "INSERT INTO orders(product_id,quantity,order_date) VALUES %s", orders, page_size=10_000)
conn.commit()
print("Done: 10,000 products, 500,000 orders")