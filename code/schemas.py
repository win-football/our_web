from pydantic import BaseModel, EmailStr
from datetime import datetime
from typing import Optional, List


# ==================== 用户 ====================

class UserBase(BaseModel):
    username: str
    email: EmailStr


class UserCreate(UserBase):
    password: str


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    username: Optional[str] = None
    email: Optional[EmailStr] = None
    password: Optional[str] = None


class User(UserBase):
    id: int
    is_admin: bool
    created_at: datetime

    class Config:
        from_attributes = True


# ==================== 物品（保留） ====================

class ItemBase(BaseModel):
    name: str
    description: Optional[str] = None


class ItemCreate(ItemBase):
    pass


class Item(ItemBase):
    id: int

    class Config:
        from_attributes = True


# ==================== 原材料 ====================

class RawMaterialBase(BaseModel):
    name: str
    unit: str = "个"


class RawMaterialCreate(RawMaterialBase):
    pass


class RawMaterial(RawMaterialBase):
    id: int

    class Config:
        from_attributes = True


# ==================== 加工区 ====================

class ProcessingAreaBase(BaseModel):
    name: str
    location: str
    process_type: str = ""


class ProcessingAreaCreate(ProcessingAreaBase):
    pass


class ProcessingArea(ProcessingAreaBase):
    id: int

    class Config:
        from_attributes = True


# ==================== 存放区 ====================

class StorageAreaBase(BaseModel):
    name: str
    location: str
    capacity: int


class StorageAreaCreate(StorageAreaBase):
    pass


class StorageArea(StorageAreaBase):
    id: int

    class Config:
        from_attributes = True


# ==================== 成品 ====================

class ProductMaterialSchema(BaseModel):
    """BOM — 成品所需原材料"""
    material_id: int
    quantity: float

    class Config:
        from_attributes = True


class ProductProcessSchema(BaseModel):
    """工艺路线步骤"""
    step_order: int
    processing_area_id: int

    class Config:
        from_attributes = True


class ProductBase(BaseModel):
    name: str
    description: Optional[str] = None
    materials: List[ProductMaterialSchema] = []   # BOM
    processes: List[ProductProcessSchema] = []     # 工艺路线


class ProductCreate(ProductBase):
    pass


class ProductMaterialDetail(BaseModel):
    """原材料详情（含名称）"""
    id: int
    material_id: int
    material_name: str = ""
    quantity: float
    unit: str = ""

    class Config:
        from_attributes = True


class ProductProcessDetail(BaseModel):
    """工艺步骤详情（含加工区名称）"""
    id: int
    step_order: int
    processing_area_id: int
    processing_area_name: str = ""
    process_type: str = ""

    class Config:
        from_attributes = True


class Product(ProductBase):
    id: int
    materials: List[ProductMaterialDetail] = []
    processes: List[ProductProcessDetail] = []

    class Config:
        from_attributes = True


# ==================== 订单 ====================

class OrderBase(BaseModel):
    product_id: int
    quantity: int = 1
    storage_area_id: int


class OrderCreate(OrderBase):
    pass


class Order(OrderBase):
    id: int
    user_id: Optional[int] = None
    current_step: int = 1
    status: str
    created_at: datetime
    updated_at: datetime

    class Config:
        from_attributes = True


class OrderWithDetails(Order):
    user: Optional[User] = None
    product: Optional[Product] = None
    storage_area: Optional[StorageArea] = None


# ==================== 令牌 ====================

class Token(BaseModel):
    access_token: str
    token_type: str


class TokenData(BaseModel):
    user_id: Optional[int] = None
