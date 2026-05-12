import sqlite3
import os

# 检查根目录下的agv.db文件
root_db_path = 'd:/our_web/agv.db'
print('Checking root DB...')
print(f'Path: {root_db_path}')
print(f'Exists: {os.path.exists(root_db_path)}')

# 尝试连接数据库
try:
    conn = sqlite3.connect(root_db_path)
    print('Connected to root DB successfully')
    conn.close()
except Exception as e:
    print(f'Error: {e}')
