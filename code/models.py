from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime, Float
from sqlalchemy.orm import relationship
from database import Base
from datetime import datetime, timezone, timedelta

CST = timezone(timedelta(hours=8))


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True)
    email = Column(String, unique=True, index=True)
    password_hash = Column(String)
    is_admin = Column(Boolean, default=False)
    created_at = Column(DateTime, default=lambda: datetime.now(CST))

    orders = relationship("Order", back_populates="user")


class Item(Base):
    """物品（保留兼容）"""
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    description = Column(String)


class RawMaterial(Base):
    """原材料"""
    __tablename__ = "raw_materials"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    unit = Column(String)  # 单位：块、根、kg等

    product_materials = relationship("ProductMaterial", back_populates="material")


class ProcessingArea(Base):
    """加工区 — 每个加工区对应一种工艺类型"""
    __tablename__ = "processing_areas"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    location = Column(String)
    process_type = Column(String)  # 工艺类型：cutting/welding/assembly/painting

    product_processes = relationship("ProductProcess", back_populates="processing_area")


class StorageArea(Base):
    __tablename__ = "storage_areas"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    location = Column(String)
    capacity = Column(Integer)

    orders = relationship("Order", back_populates="storage_area")


class Product(Base):
    """成品"""
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, unique=True, index=True)
    description = Column(String)

    materials = relationship("ProductMaterial", back_populates="product", cascade="all, delete-orphan")
    processes = relationship("ProductProcess", back_populates="product", cascade="all, delete-orphan",
                             order_by="ProductProcess.step_order")
    orders = relationship("Order", back_populates="product")


class ProductMaterial(Base):
    """成品-原材料关联（BOM）"""
    __tablename__ = "product_materials"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    material_id = Column(Integer, ForeignKey("raw_materials.id"), nullable=False)
    quantity = Column(Float, nullable=False)  # 每单位成品所需原材料数量

    product = relationship("Product", back_populates="materials")
    material = relationship("RawMaterial", back_populates="product_materials")


class ProductProcess(Base):
    """成品-加工工序关联（工艺路线）"""
    __tablename__ = "product_processes"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    step_order = Column(Integer, nullable=False)  # 工序顺序：1, 2, 3...
    processing_area_id = Column(Integer, ForeignKey("processing_areas.id"), nullable=False)

    product = relationship("Product", back_populates="processes")
    processing_area = relationship("ProcessingArea", back_populates="product_processes")


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"))
    product_id = Column(Integer, ForeignKey("products.id"))
    quantity = Column(Integer, default=1)  # 下单数量
    storage_area_id = Column(Integer, ForeignKey("storage_areas.id"))
    current_step = Column(Integer, default=1)  # 当前工序步骤（1-based，对应product_processes.step_order）
    status = Column(String, default="pending")  # pending, processing, completed, cancelled
    created_at = Column(DateTime, default=lambda: datetime.now(CST))
    updated_at = Column(DateTime, default=lambda: datetime.now(CST), onupdate=lambda: datetime.now(CST))

    user = relationship("User", back_populates="orders")
    product = relationship("Product", back_populates="orders")
    storage_area = relationship("StorageArea", back_populates="orders")
