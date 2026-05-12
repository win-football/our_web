from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session, joinedload
from auth import get_db, get_admin_user
from models import Order, Product, ProductProcess

agv_router = APIRouter()


@agv_router.get("/api/agv/orders")
async def get_pending_orders(db: Session = Depends(get_db)):
    """AGV获取待处理订单（含完整产品工艺信息）"""
    orders = db.query(Order).options(
        joinedload(Order.product).joinedload(Product.processes).joinedload(ProductProcess.processing_area),
        joinedload(Order.storage_area),
    ).filter(Order.status == "pending").all()

    result = []
    for order in orders:
        product = order.product
        processes = []
        if product and product.processes:
            for pp in sorted(product.processes, key=lambda x: x.step_order):
                processes.append({
                    "step_order": pp.step_order,
                    "processing_area_id": pp.processing_area_id,
                    "processing_area_name": pp.processing_area.name if pp.processing_area else "",
                    "process_type": pp.processing_area.process_type if pp.processing_area else "",
                })

        # 当前工序对应的加工区
        current_proc = None
        if product:
            for pp in product.processes:
                if pp.step_order == order.current_step:
                    current_proc = {
                        "step_order": pp.step_order,
                        "processing_area_id": pp.processing_area_id,
                        "processing_area_name": pp.processing_area.name if pp.processing_area else "",
                    }
                    break

        result.append({
            "id": order.id,
            "product_name": product.name if product else "",
            "quantity": order.quantity,
            "current_step": order.current_step,
            "total_steps": len(processes),
            "current_process": current_proc,
            "processes": processes,
            "storage_area": order.storage_area.name if order.storage_area else "",
            "status": order.status,
        })

    return result


@agv_router.put("/api/agv/orders/{order_id}/process")
async def process_order(order_id: int, db: Session = Depends(get_db)):
    """AGV开始处理订单（将状态从pending改为processing）"""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "pending":
        raise HTTPException(status_code=400, detail="Order is not in pending status")
    order.status = "processing"
    db.commit()
    db.refresh(order)
    return {"message": "Order processing started", "order_id": order.id}


@agv_router.put("/api/agv/orders/{order_id}/complete")
async def complete_order(order_id: int, db: Session = Depends(get_db)):
    """AGV完成当前工序。如果是最后工序则标记订单完成，否则推进到下一工序"""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "processing":
        raise HTTPException(status_code=400, detail="Order is not in processing status")

    product = db.query(Product).filter(Product.id == order.product_id).first()
    total_steps = len(product.processes) if product else 0

    if order.current_step >= total_steps:
        order.status = "completed"
        db.commit()
        db.refresh(order)
        return {"message": "All steps completed, order finished", "order_id": order.id, "status": "completed"}

    order.current_step += 1
    order.status = "pending"  # 等待下一工序被取走
    db.commit()
    db.refresh(order)
    return {
        "message": f"Step {order.current_step - 1} completed, advanced to step {order.current_step}",
        "order_id": order.id,
        "current_step": order.current_step,
    }


@agv_router.put("/api/agv/orders/{order_id}/cancel")
async def cancel_order(order_id: int, db: Session = Depends(get_db)):
    """AGV取消订单"""
    order = db.query(Order).filter(Order.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status not in ["pending", "processing"]:
        raise HTTPException(status_code=400, detail="Order cannot be cancelled")
    order.status = "cancelled"
    db.commit()
    db.refresh(order)
    return {"message": "Order cancelled", "order_id": order.id}
