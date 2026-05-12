from database import SessionLocal
from models import User
from passlib.context import CryptContext

# 创建密码上下文
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

db = SessionLocal()
try:
    # 重置管理员密码为admin123
    admin_user = db.query(User).filter(User.email == "admin@example.com").first()
    if admin_user:
        # 生成新的密码哈希
        hashed_password = pwd_context.hash("admin123")
        admin_user.password_hash = hashed_password
        db.commit()
        print("Admin password reset to admin123")
    else:
        print("Admin user not found")
except Exception as e:
    print(f"Error: {e}")
finally:
    db.close()