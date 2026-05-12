from database import SessionLocal
from models import User
from auth import get_password_hash

db = SessionLocal()
try:
    # 重置管理员密码为admin
    admin_user = db.query(User).filter(User.email == "admin@example.com").first()
    if admin_user:
        admin_user.password_hash = get_password_hash("admin")
        db.commit()
        print("Admin password reset to admin")
    else:
        print("Admin user not found")
except Exception as e:
    print(f"Error: {e}")
finally:
    db.close()