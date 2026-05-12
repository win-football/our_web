from database import SessionLocal
from models import User

db = SessionLocal()
try:
    users = db.query(User).all()
    print(f"Total users: {len(users)}")
    for user in users:
        print(f"ID: {user.id}, Username: {user.username}, Email: {user.email}, Password Hash: {user.password_hash}")
except Exception as e:
    print(f"Error: {e}")
finally:
    db.close()