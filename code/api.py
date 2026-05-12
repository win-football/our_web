from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session, joinedload
from auth import get_db, verify_password, get_password_hash, create_access_token, get_current_active_user, get_admin_user
from models import User, Item, RawMaterial, ProcessingArea, StorageArea, Product, ProductMaterial, ProductProcess, Order
from schemas import (
    UserCreate, UserLogin, UserUpdate, User as UserSchema,
    ItemCreate, Item as ItemSchema,
    RawMaterialCreate, RawMaterial as RawMaterialSchema,
    ProcessingAreaCreate, ProcessingArea as ProcessingAreaSchema,
    StorageAreaCreate, StorageArea as StorageAreaSchema,
    ProductCreate, Product as ProductSchema,
    OrderCreate, Order as OrderSchema, OrderWithDetails,
    Token,
)
from datetime import timedelta
from auth import ACCESS_TOKEN_EXPIRE_MINUTES
from prediction import get_forecast_data

api = APIRouter()

# ==================== 认证 ====================

@api.post("/auth/register", response_model=UserSchema)
async def register(user: UserCreate, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.email == user.email).first()
    if db_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email already registered"
        )
    hashed_password = get_password_hash(user.password)
    db_user = User(
        username=user.username,
        email=user.email,
        password_hash=hashed_password
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


@api.post("/auth/login", response_model=Token)
async def login(user: UserLogin, db: Session = Depends(get_db)):
    db_user = db.query(User).filter(User.email == user.email).first()
    if not db_user or not verify_password(user.password, db_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": str(db_user.id)},
        expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}


# ==================== 用户 ====================

@api.get("/users/me", response_model=UserSchema)
async def read_users_me(current_user: User = Depends(get_current_active_user)):
    return current_user


@api.put("/users/me", response_model=UserSchema)
async def update_users_me(user_update: UserUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    if user_update.username:
        existing_user = db.query(User).filter(User.username == user_update.username, User.id != current_user.id).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Username already exists"
            )
        current_user.username = user_update.username

    if user_update.email:
        existing_user = db.query(User).filter(User.email == user_update.email, User.id != current_user.id).first()
        if existing_user:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        current_user.email = user_update.email

    if user_update.password:
        current_user.password_hash = get_password_hash(user_update.password)

    db.commit()
    db.refresh(current_user)
    return current_user


@api.get("/users", response_model=list[UserSchema])
async def read_users(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    users = db.query(User).offset(skip).limit(limit).all()
    return users


# ==================== 物品（保留兼容） ====================

@api.post("/items", response_model=ItemSchema)
async def create_item(item: ItemCreate, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    db_item = Item(**item.model_dump())
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


@api.get("/items", response_model=list[ItemSchema])
async def read_items(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    items = db.query(Item).offset(skip).limit(limit).all()
    return items


# ==================== 原材料 ====================

@api.post("/raw-materials", response_model=RawMaterialSchema)
async def create_raw_material(material: RawMaterialCreate, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    db_material = RawMaterial(**material.model_dump())
    db.add(db_material)
    db.commit()
    db.refresh(db_material)
    return db_material


@api.get("/raw-materials", response_model=list[RawMaterialSchema])
async def read_raw_materials(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    materials = db.query(RawMaterial).offset(skip).limit(limit).all()
    return materials


# ==================== 加工区 ====================

@api.post("/processing-areas", response_model=ProcessingAreaSchema)
async def create_processing_area(processing_area: ProcessingAreaCreate, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    db_processing_area = ProcessingArea(**processing_area.model_dump())
    db.add(db_processing_area)
    db.commit()
    db.refresh(db_processing_area)
    return db_processing_area


@api.get("/processing-areas", response_model=list[ProcessingAreaSchema])
async def read_processing_areas(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    processing_areas = db.query(ProcessingArea).offset(skip).limit(limit).all()
    return processing_areas


# ==================== 存放区 ====================

@api.post("/storage-areas", response_model=StorageAreaSchema)
async def create_storage_area(storage_area: StorageAreaCreate, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    db_storage_area = StorageArea(**storage_area.model_dump())
    db.add(db_storage_area)
    db.commit()
    db.refresh(db_storage_area)
    return db_storage_area


@api.get("/storage-areas", response_model=list[StorageAreaSchema])
async def read_storage_areas(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    storage_areas = db.query(StorageArea).offset(skip).limit(limit).all()
    return storage_areas


# ==================== 成品 ====================

def _build_product_response(db_product: Product) -> dict:
    """将 Product ORM 对象转为包含 BOM 和工艺路线详情的字典"""
    materials = []
    for pm in db_product.materials:
        materials.append({
            "id": pm.id,
            "material_id": pm.material_id,
            "material_name": pm.material.name if pm.material else "",
            "quantity": pm.quantity,
            "unit": pm.material.unit if pm.material else "",
        })

    processes = []
    for pp in db_product.processes:
        processes.append({
            "id": pp.id,
            "step_order": pp.step_order,
            "processing_area_id": pp.processing_area_id,
            "processing_area_name": pp.processing_area.name if pp.processing_area else "",
            "process_type": pp.processing_area.process_type if pp.processing_area else "",
        })

    return {
        "id": db_product.id,
        "name": db_product.name,
        "description": db_product.description or "",
        "materials": materials,
        "processes": processes,
    }


@api.post("/products", response_model=ProductSchema)
async def create_product(product: ProductCreate, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    # 创建成品
    db_product = Product(name=product.name, description=product.description)
    db.add(db_product)
    db.flush()  # 获取 product.id

    # 创建 BOM
    for m in product.materials:
        db.add(ProductMaterial(
            product_id=db_product.id,
            material_id=m.material_id,
            quantity=m.quantity,
        ))

    # 创建工艺路线
    for p in product.processes:
        db.add(ProductProcess(
            product_id=db_product.id,
            step_order=p.step_order,
            processing_area_id=p.processing_area_id,
        ))

    db.commit()
    db.refresh(db_product)
    return _build_product_response(db_product)


@api.get("/products", response_model=list[ProductSchema])
async def read_products(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    products = db.query(Product).options(
        joinedload(Product.materials).joinedload(ProductMaterial.material),
        joinedload(Product.processes).joinedload(ProductProcess.processing_area),
    ).offset(skip).limit(limit).all()
    return [_build_product_response(p) for p in products]


@api.get("/products/{product_id}", response_model=ProductSchema)
async def read_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).options(
        joinedload(Product.materials).joinedload(ProductMaterial.material),
        joinedload(Product.processes).joinedload(ProductProcess.processing_area),
    ).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return _build_product_response(product)


# ==================== 订单 ====================

@api.post("/orders", response_model=OrderSchema)
async def create_order(order: OrderCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    # 验证成品存在
    product = db.query(Product).filter(Product.id == order.product_id).first()
    if not product:
        raise HTTPException(status_code=400, detail="成品不存在")

    # 验证存放区存在
    storage_area = db.query(StorageArea).filter(StorageArea.id == order.storage_area_id).first()
    if not storage_area:
        raise HTTPException(status_code=400, detail="存放区不存在")

    db_order = Order(
        user_id=current_user.id,
        product_id=order.product_id,
        quantity=order.quantity,
        storage_area_id=order.storage_area_id,
        current_step=1,
    )
    db.add(db_order)
    db.commit()
    db.refresh(db_order)
    return db_order


@api.get("/orders", response_model=list[OrderWithDetails])
async def read_orders(skip: int = 0, limit: int = 100, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    query = db.query(Order).options(
        joinedload(Order.user),
        joinedload(Order.product).joinedload(Product.materials).joinedload(ProductMaterial.material),
        joinedload(Order.product).joinedload(Product.processes).joinedload(ProductProcess.processing_area),
        joinedload(Order.storage_area),
    )
    if not current_user.is_admin:
        query = query.filter(Order.user_id == current_user.id)
    orders = query.order_by(Order.id.desc()).offset(skip).limit(limit).all()

    result = []
    for order in orders:
        result.append(_build_order_detail(order))
    return result


def _build_order_detail(order: Order) -> dict:
    """构建包含完整产品信息的订单详情"""
    product_data = _build_product_response(order.product) if order.product else None
    return {
        "id": order.id,
        "user_id": order.user_id,
        "product_id": order.product_id,
        "quantity": order.quantity,
        "storage_area_id": order.storage_area_id,
        "current_step": order.current_step,
        "status": order.status,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "user": {
            "id": order.user.id,
            "username": order.user.username,
            "email": order.user.email,
            "is_admin": order.user.is_admin,
            "created_at": order.user.created_at,
        } if order.user else None,
        "product": product_data,
        "storage_area": {
            "id": order.storage_area.id,
            "name": order.storage_area.name,
            "location": order.storage_area.location,
            "capacity": order.storage_area.capacity,
        } if order.storage_area else None,
    }


@api.get("/orders/forecast")
async def read_order_forecast(db: Session = Depends(get_db)):
    history, forecast = get_forecast_data(db)
    return {
        "history": history,
        "forecast": forecast,
        "message": "预测成功"
    }


@api.get("/orders/{order_id}", response_model=OrderWithDetails)
async def read_order(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    order = db.query(Order).options(
        joinedload(Order.user),
        joinedload(Order.product).joinedload(Product.materials).joinedload(ProductMaterial.material),
        joinedload(Order.product).joinedload(Product.processes).joinedload(ProductProcess.processing_area),
        joinedload(Order.storage_area),
    ).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if not current_user.is_admin and order.user_id != current_user.id:
        raise HTTPException(status_code=403, detail="Not enough permissions")
    return _build_order_detail(order)


@api.put("/orders/{order_id}/status", response_model=OrderSchema)
async def update_order_status(
    order_id: int,
    new_status: str = Query(..., alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    """管理员修改订单状态。当状态变为 completed 时自动推进工序。"""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    order.status = new_status
    db.commit()
    db.refresh(order)
    return order


@api.put("/orders/{order_id}/advance-step")
async def advance_order_step(
    order_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_admin_user),
):
    """推进订单到下一道工序。如果已是最后工序则自动完成订单。"""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    product = db.query(Product).options(
        joinedload(Product.processes)
    ).filter(Product.id == order.product_id).first()

    total_steps = len(product.processes) if product else 0

    if order.current_step >= total_steps:
        order.status = "completed"
    else:
        order.current_step += 1
        order.status = "processing"

    db.commit()
    db.refresh(order)
    return {
        "message": f"订单 {order_id} 已推进",
        "current_step": order.current_step,
        "total_steps": total_steps,
        "status": order.status,
    }


@api.delete("/orders/{order_id}", response_model=dict)
async def delete_order(order_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_admin_user)):
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    db.delete(order)
    db.commit()
    return {"message": "Order deleted successfully"}
