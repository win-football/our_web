from database import SessionLocal
from models import User

db = SessionLocal()
try:
    # 重置管理员密码为admin123（明文存储）
    admin_user = db.query(User).filter(User.email == "admin@example.com").first()
    if admin_user:
        admin_user.password_hash = "admin123"
        db.commit()
        print("Admin password reset to admin123")
    else:
        print("Admin user not found")
except Exception as e:
    print(f"Error: {e}")
finally:
    db.close()