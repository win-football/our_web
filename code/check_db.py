import sqlite3
import os

# 检查当前目录
print(f"Current directory: {os.getcwd()}")

# 检查根目录下的agv.db文件
root_db_path = 'd:/our_web/agv.db'
print(f"Root DB path: {root_db_path}")
print(f"Root DB exists: {os.path.exists(root_db_path)}")

# 连接根目录下的数据库并检查订单数据
try:
    conn = sqlite3.connect(root_db_path)
    cursor = conn.cursor()
    print("Connected to root DB successfully")
    
    # 检查orders表是否存在
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='orders';")
    if cursor.fetchone():
        print("Orders table exists")
        
        # 检查订单数据
        cursor.execute("SELECT COUNT(*) FROM orders;")
        count = cursor.fetchone()[0]
        print(f"Orders count: {count}")
        
        # 查看前5条订单数据
        cursor.execute("SELECT * FROM orders LIMIT 5;")
        orders = cursor.fetchall()
        print(f"Orders data: {orders}")
    else:
        print("Orders table does not exist")
    
    conn.close()
except Exception as e:
    print(f"Error accessing root DB: {e}")
