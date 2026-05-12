import random, math
from datetime import datetime, timedelta
from database import SessionLocal
from models import Order, User, Item, ProcessingArea, StorageArea

def seed():
    db = SessionLocal()
    # 获取基础外键
    u = db.query(User).first()
    i = db.query(Item).first()
    p = db.query(ProcessingArea).first()
    s = db.query(StorageArea).first()

    for day in range(30):
        # 模拟日期：从30天前到今天
        date = datetime.now() - timedelta(days=30-day)
        # 模拟正弦波动：基础值10 + 周期波动 + 随机噪点
        count = int(10 + 5 * math.sin(day * 0.5) + random.randint(0, 5))
        for _ in range(count):
            db.add(Order(user_id=u.id, item_id=i.id, processing_area_id=p.id, 
                         storage_area_id=s.id, status="completed", created_at=date))
    db.commit()
    print("历史订单数据模拟完成！")

if __name__ == "__main__":
    seed()