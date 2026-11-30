import os
from datetime import datetime
from sqlite3 import connect, Row

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
database: str = os.path.join(BASE_DIR, "store.db")

def createDB() -> None:
    conn = connect(database)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS `products`(
            id integer primary key autoincrement,
            product_id varchar(20) unique,
            name varchar(100),
            category varchar(50),
            sold_by varchar(50),
            price real,
            stock integer,
            image text
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS `users`(
            id integer primary key autoincrement,
            email varchar(100) unique,
            password varchar(100),
            name varchar(100)
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS `sales`(
            id integer primary key autoincrement,
            total real,
            cash_received real,
            change_amount real,
            created_at datetime default current_timestamp
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS `sale_items`(
            id integer primary key autoincrement,
            sale_id integer,
            product_id varchar(20),
            product_name varchar(100),
            qty integer,
            price real,
            subtotal real
        )
    """)

    conn.commit()
    cursor.close()
    conn.close()

def addproduct(**kwargs) -> bool:
    keys = list(kwargs.keys())
    vals = list(kwargs.values())
    fields = ",".join(keys)
    placeholders = ",".join(["?" for _ in vals])
    sql = f"INSERT INTO `products`({fields}) VALUES({placeholders})"

    conn = connect(database)
    cursor = conn.cursor()
    cursor.execute(sql, vals)
    conn.commit()
    rc = cursor.rowcount
    cursor.close()
    conn.close()
    return rc > 0

def adduser(**kwargs) -> bool:
    keys = list(kwargs.keys())
    vals = list(kwargs.values())
    fields = ",".join(keys)
    placeholders = ",".join(["?" for _ in vals])
    sql = f"INSERT INTO `users`({fields}) VALUES({placeholders})"

    conn = connect(database)
    cursor = conn.cursor()
    cursor.execute(sql, vals)
    conn.commit()
    rc = cursor.rowcount
    cursor.close()
    conn.close()
    return rc > 0

def getprocess(sql: str, vals: list) -> list:
    conn = None
    cursor = None
    data = []
    try:
        conn = connect(database)
        conn.row_factory = Row
        cursor = conn.cursor()
        cursor.execute(sql, vals)
        data = cursor.fetchall()
    except Exception as e:
        print(f"Error: {e}")
    finally:
        if cursor:
            cursor.close()
        if conn:
            conn.close()
    return data

def getall(table: str) -> list:
    return getprocess(f"SELECT * FROM `{table}`", [])

def getrecord(table: str, **kwargs) -> list:
    keys = list(kwargs.keys())
    vals = list(kwargs.values())
    fld = " AND ".join([f"`{key}`=?" for key in keys])
    return getprocess(f"SELECT * FROM `{table}` WHERE {fld}", vals)

def updateproduct(product_id: str, **kwargs) -> bool:
    keys = list(kwargs.keys())
    vals = list(kwargs.values())
    set_clause = ", ".join([f"`{k}`=?" for k in keys])
    sql = f"UPDATE `products` SET {set_clause} WHERE `product_id`=?"

    conn = connect(database)
    cursor = conn.cursor()
    cursor.execute(sql, vals + [product_id])
    conn.commit()
    rc = cursor.rowcount
    cursor.close()
    conn.close()
    return rc > 0

def deleterecord(table: str, **kwargs) -> bool:
    keys = list(kwargs.keys())
    vals = list(kwargs.values())
    fld = " AND ".join([f"`{key}`=?" for key in keys])
    sql = f"DELETE FROM `{table}` WHERE {fld}"

    conn = connect(database)
    cursor = conn.cursor()
    cursor.execute(sql, vals)
    conn.commit()
    rc = cursor.rowcount
    cursor.close()
    conn.close()
    return rc > 0

def checkout(items: list, total: float, cash_received: float, change_amount: float) -> bool:
    conn = connect(database)
    cursor = conn.cursor()
    try:
        for item in items:
            cursor.execute(
                "UPDATE `products` SET `stock` = `stock` - ? WHERE `product_id`=? AND `stock` >= ?",
                [item['qty'], item['product_id'], item['qty']]
            )
            if cursor.rowcount == 0:
                conn.rollback()
                return False

        cursor.execute(
            "INSERT INTO `sales`(total, cash_received, change_amount, created_at) VALUES(?,?,?, datetime('now', 'localtime'))",
            [total, cash_received, change_amount]
        )
        sale_id = cursor.lastrowid

        for item in items:
            subtotal = float(item['price']) * int(item['qty'])
            cursor.execute(
                "INSERT INTO `sale_items`(sale_id, product_id, product_name, qty, price, subtotal) VALUES(?,?,?,?,?,?)",
                [sale_id, item['product_id'], item['name'], item['qty'], item['price'], subtotal]
            )

        conn.commit()
        return True
    except Exception as e:
        print(f"Error: {e}")
        conn.rollback()
        return False
    finally:
        cursor.close()
        conn.close()

def get_sales_history() -> dict:
    conn = connect(database)
    conn.row_factory = Row
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM `sales` ORDER BY `id` DESC")
    sales_rows = [dict(row) for row in cursor.fetchall()]

    cursor.execute("SELECT * FROM `sale_items`")
    item_rows = [dict(row) for row in cursor.fetchall()]

    cursor.execute("""
        SELECT product_name, SUM(qty) as total_qty
        FROM `sale_items`
        GROUP BY product_id, product_name
        ORDER BY total_qty DESC
        LIMIT 1
    """)
    top_row = cursor.fetchone()
    cursor.close()
    conn.close()

    items_by_sale = {}
    for item in item_rows:
        items_by_sale.setdefault(item['sale_id'], []).append(item)

    today_str = datetime.now().strftime("%Y-%m-%d")
    today_sales = 0.0
    total_revenue = 0.0

    for sale in sales_rows:
        sale['items'] = items_by_sale.get(sale['id'], [])
        total_revenue += float(sale['total'])
        if str(sale['created_at']).startswith(today_str):
            today_sales += float(sale['total'])

    return {
        "sales": sales_rows,
        "today_sales": today_sales,
        "total_revenue": total_revenue,
        "total_transactions": len(sales_rows),
        "top_product": f"{top_row['product_name']} ({top_row['total_qty']} sold)" if top_row else "No sales yet"
    }