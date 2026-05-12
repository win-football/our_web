from database import SessionLocal
from models import User

db = SessionLocal()
try:
    users = db.query(User).all()
    for user in users:
        print(f"ID: {user.id}, Email: {user.email}, Password Hash: {user.password_hash[:50]}...")
except Exception as e:
    print(f"Error: {e}")
finally:
    db.close()