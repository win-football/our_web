from database import engine, Base, SessionLocal
from models import User, Item, RawMaterial, ProcessingArea, StorageArea, Product, ProductMaterial, ProductProcess

# 删除旧表并重新创建（开发环境专用）
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

db = SessionLocal()

try:
    # ==================== 加工区（4个，各对应一种工艺） ====================
    processing_areas = [
        ProcessingArea(name="切割车间", location="A区", process_type="cutting"),
        ProcessingArea(name="焊接车间", location="B区", process_type="welding"),
        ProcessingArea(name="组装车间", location="C区", process_type="assembly"),
        ProcessingArea(name="喷涂车间", location="D区", process_type="painting"),
    ]
    db.add_all(processing_areas)
    db.flush()
    print("已插入4个加工区（切割/焊接/组装/喷涂）")

    # ==================== 原材料（3种） ====================
    raw_materials = [
        RawMaterial(name="钢板", unit="块"),
        RawMaterial(name="铝材", unit="根"),
        RawMaterial(name="塑料颗粒", unit="kg"),
    ]
    db.add_all(raw_materials)
    db.flush()
    print("已插入3种原材料（钢板/铝材/塑料颗粒）")

    # ==================== 存放区（3个） ====================
    storage_areas = [
        StorageArea(name="存放区1", location="C区", capacity=100),
        StorageArea(name="存放区2", location="D区", capacity=200),
        StorageArea(name="存放区3", location="E区", capacity=150),
    ]
    db.add_all(storage_areas)
    db.flush()
    print("已插入3个存放区")

    # ==================== 成品（5种，含BOM和工艺路线） ====================
    # 获取已插入的ID引用
    cutting_id = processing_areas[0].id   # 切割车间
    welding_id = processing_areas[1].id   # 焊接车间
    assembly_id = processing_areas[2].id  # 组装车间
    painting_id = processing_areas[3].id  # 喷涂车间

    steel_id = raw_materials[0].id    # 钢板
    aluminum_id = raw_materials[1].id # 铝材
    plastic_id = raw_materials[2].id  # 塑料颗粒

    products_data = [
        {
            "name": "机箱外壳",
            "description": "金属机箱外壳，用于电子设备防护",
            "materials": [
                {"material_id": steel_id, "quantity": 2},
            ],
            "processes": [
                {"step_order": 1, "processing_area_id": cutting_id},
                {"step_order": 2, "processing_area_id": welding_id},
                {"step_order": 3, "processing_area_id": painting_id},
            ],
        },
        {
            "name": "散热器",
            "description": "铝合金散热器，用于设备散热",
            "materials": [
                {"material_id": aluminum_id, "quantity": 1},
            ],
            "processes": [
                {"step_order": 1, "processing_area_id": cutting_id},
                {"step_order": 2, "processing_area_id": assembly_id},
            ],
        },
        {
            "name": "控制面板",
            "description": "电子设备控制面板，塑料+金属混合",
            "materials": [
                {"material_id": plastic_id, "quantity": 3},
                {"material_id": steel_id, "quantity": 1},
            ],
            "processes": [
                {"step_order": 1, "processing_area_id": cutting_id},
                {"step_order": 2, "processing_area_id": assembly_id},
                {"step_order": 3, "processing_area_id": painting_id},
            ],
        },
        {
            "name": "支架",
            "description": "金属支撑架，结构简单",
            "materials": [
                {"material_id": steel_id, "quantity": 1},
            ],
            "processes": [
                {"step_order": 1, "processing_area_id": cutting_id},
                {"step_order": 2, "processing_area_id": welding_id},
            ],
        },
        {
            "name": "防护罩",
            "description": "铝塑复合防护罩，耐候性好",
            "materials": [
                {"material_id": aluminum_id, "quantity": 2},
                {"material_id": plastic_id, "quantity": 1},
            ],
            "processes": [
                {"step_order": 1, "processing_area_id": cutting_id},
                {"step_order": 2, "processing_area_id": welding_id},
                {"step_order": 3, "processing_area_id": assembly_id},
                {"step_order": 4, "processing_area_id": painting_id},
            ],
        },
    ]

    for pdata in products_data:
        product = Product(name=pdata["name"], description=pdata["description"])
        db.add(product)
        db.flush()

        for m in pdata["materials"]:
            db.add(ProductMaterial(product_id=product.id, **m))

        for p in pdata["processes"]:
            db.add(ProductProcess(product_id=product.id, **p))

        step_names = "→".join(
            processing_areas[s["processing_area_id"] - cutting_id].name
            for s in pdata["processes"]
        )
        print(f"  成品「{pdata['name']}」: {len(pdata['materials'])}种原材料, 工艺: {step_names}")

    # ==================== 用户 ====================
    admin_user = User(
        username="123",
        email="123@qq.com",
        password_hash="123456",
        is_admin=True,
    )
    db.add(admin_user)

    test_user = User(
        username="1234",
        email="1234@qq.com",
        password_hash="123456",
    )
    db.add(test_user)
    db.flush()  # 立即获取用户ID，供后续示例订单使用
    print("已创建管理员 123@qq.com / 123456")
    print("已创建测试用户 1234@qq.com / 123456")

    # ==================== 示例订单 ====================
    from models import Order
    demo_order = Order(
        user_id=test_user.id,
        product_id=1,  # 机箱外壳
        quantity=5,
        storage_area_id=storage_areas[0].id,
        current_step=1,
        status="pending",
    )
    db.add(demo_order)
    print("已创建1个示例订单")

    db.commit()
    print("\n数据库初始化完成！")

except Exception as e:
    print(f"数据库初始化失败: {e}")
    db.rollback()
    import traceback
    traceback.print_exc()
finally:
    db.close()
