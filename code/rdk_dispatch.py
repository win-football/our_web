"""
网站 -> RDK 主控 的任务/路径下发路由

前端通过这套接口向 RDK 小车下发:
- 移动到指定坐标
- 执行某个订单(自动解析工艺路径)
- 急停
- 查询 RDK 状态
"""

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

from sqlalchemy.orm import Session, joinedload
from auth import get_db
from models import Order, Product, ProductProcess, ProcessingArea
from rdk_client import rdk_send_command, rdk_get_status, rdk_health, rdk_launch_nav2, rdk_stop_nav2

dispatch_router = APIRouter(prefix="/api/rdk", tags=["rdk"])


# ============== 请求/响应模型 ==============

class MoveToRequest(BaseModel):
    x: float = Field(..., description="目标 x 坐标(米)")
    y: float = Field(..., description="目标 y 坐标(米)")
    theta: Optional[float] = Field(0.0, description="目标朝向(弧度)")
    speed: Optional[float] = Field(0.5, description="最大速度 m/s")


class DispatchOrderRequest(BaseModel):
    order_id: int = Field(..., description="订单 ID")


class GenericCmdRequest(BaseModel):
    type: str = Field(..., description="指令类型,如 move_to / stop / pick / place")
    payload: Optional[Dict[str, Any]] = Field(default_factory=dict)


# ============== 接口 ==============

@dispatch_router.get("/health")
async def check_rdk():
    """检查 RDK 主控是否在线"""
    return await rdk_health()


@dispatch_router.get("/status")
async def get_rdk_status():
    """获取 RDK 小车当前状态（含导航进度）"""
    res = await rdk_get_status()
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"RDK 不可达: {res['error']}")
    data = res["data"]
    # 兼容旧版 bridge（无 progress/yaw 字段）和新版 bridge
    return {
        "x": data.get("x", 0),
        "y": data.get("y", 0),
        "yaw": data.get("yaw", 0),
        "battery": data.get("battery", 100),
        "state": data.get("state", "unknown"),
        "progress": data.get("progress", ""),
        "nav2_running": data.get("nav2_running", False),
        "nav2_launching": data.get("nav2_launching", False),
    }


@dispatch_router.post("/move_to")
async def move_to(req: MoveToRequest):
    """下发移动到指定坐标指令"""
    cmd = {
        "type": "move_to",
        "x": req.x,
        "y": req.y,
        "theta": req.theta,
        "speed": req.speed,
    }
    res = await rdk_send_command(cmd)
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"下发失败: {res['error']}")
    return {"message": "已下发移动指令", "command": cmd, "rdk_response": res["data"]}


@dispatch_router.post("/stop")
async def emergency_stop():
    """急停"""
    res = await rdk_send_command({"type": "stop"})
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"急停失败: {res['error']}")
    return {"message": "急停指令已下发", "rdk_response": res["data"]}


@dispatch_router.post("/dispatch_order/{order_id}")
async def dispatch_order(order_id: int, db: Session = Depends(get_db)):
    """
    下发一个订单的执行任务。
    自动从数据库读取订单的工艺路径,生成加工区坐标序列发给 RDK。
    """
    order = db.query(Order).options(
        joinedload(Order.product).joinedload(Product.processes).joinedload(ProductProcess.processing_area),
        joinedload(Order.storage_area),
    ).filter(Order.id == order_id).first()

    if not order:
        raise HTTPException(status_code=404, detail="订单不存在")
    if order.status not in ("pending", "processing"):
        raise HTTPException(status_code=400, detail=f"订单状态 {order.status} 不可执行")

    # 构造路径点:起点 -> 各加工区 -> 终点(存储区)
    waypoints: List[Dict[str, Any]] = []

    # 起点(默认原点或加工区入口)
    waypoints.append({"x": 0.0, "y": 0.0, "label": "start"})

    if order.product:
        for pp in sorted(order.product.processes, key=lambda x: x.step_order):
            area: ProcessingArea = pp.processing_area
            if area and area.x is not None and area.y is not None:
                waypoints.append({
                    "x": area.x,
                    "y": area.y,
                    "label": f"step{pp.step_order}:{area.name}",
                    "process_type": area.process_type,
                })

    if order.storage_area and order.storage_area.x is not None:
        waypoints.append({
            "x": order.storage_area.x,
            "y": order.storage_area.y,
            "label": f"end:{order.storage_area.name}",
        })

    cmd = {
        "type": "execute_path",
        "order_id": order.id,
        "waypoints": waypoints,
    }
    res = await rdk_send_command(cmd)
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"下发失败: {res['error']}")

    # 把订单置为 processing
    if order.status == "pending":
        order.status = "processing"
        db.commit()

    return {
        "message": f"订单 {order_id} 任务已下发",
        "waypoints": waypoints,
        "rdk_response": res["data"],
    }


@dispatch_router.post("/cmd")
async def generic_cmd(req: GenericCmdRequest):
    """通用指令下发(高级用法)"""
    res = await rdk_send_command({"type": req.type, **req.payload})
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"下发失败: {res['error']}")
    return {"rdk_response": res["data"]}


@dispatch_router.post("/launch_nav2")
async def launch_nav2():
    """远程启动小车 Nav2 导航栈"""
    res = await rdk_launch_nav2()
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"启动 Nav2 失败: {res['error']}")
    return {"message": "Nav2 启动指令已发送", "rdk_response": res["data"]}


@dispatch_router.post("/stop_nav2")
async def stop_nav2():
    """远程停止小车 Nav2 导航栈"""
    res = await rdk_stop_nav2()
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"停止 Nav2 失败: {res['error']}")
    return {"message": "Nav2 停止指令已发送", "rdk_response": res["data"]}


class InitialPoseRequest(BaseModel):
    x: float = Field(..., description="x 坐标(米)")
    y: float = Field(..., description="y 坐标(米)")
    theta: float = Field(0.0, description="朝向(弧度)")


@dispatch_router.post("/initial_pose")
async def set_initial_pose(req: InitialPoseRequest):
    """设置 AMCL 初始位姿 (等同 RViz 2D Pose Estimate)"""
    cmd = {
        "type": "initial_pose",
        "x": req.x,
        "y": req.y,
        "theta": req.theta,
    }
    res = await rdk_send_command(cmd)
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"初始位姿下发失败: {res['error']}")
    return {"message": "初始位姿已下发", "rdk_response": res["data"]}


class WaypointItem(BaseModel):
    x: float
    y: float
    theta: float = 0.0


class ExecuteWaypointsRequest(BaseModel):
    waypoints: List[WaypointItem] = Field(..., min_length=1, description="航点列表")


@dispatch_router.post("/execute_waypoints")
async def execute_waypoints(req: ExecuteWaypointsRequest):
    """多点导航: 按顺序依次导航到多个航点"""
    wp_list = [{"x": w.x, "y": w.y, "theta": w.theta} for w in req.waypoints]
    cmd = {
        "type": "execute_path",
        "order_id": 0,
        "waypoints": wp_list,
    }
    res = await rdk_send_command(cmd)
    if not res["ok"]:
        raise HTTPException(status_code=502, detail=f"航点下发失败: {res['error']}")
    return {"message": f"{len(wp_list)} 个航点已下发", "rdk_response": res["data"]}
