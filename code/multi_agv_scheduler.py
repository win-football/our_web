"""
Multi-AGV Scheduling Optimization Module
改进遗传算法 (IGA) + 粒子群优化 (PSO) + 贪心基线
柔性车间场景: 多产品类型、多步工艺路线、BOM原料、容量约束、加工时间
纯 Python 实现，零外部依赖，适配 Web 可视化展示
"""
from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import List, Dict, Optional, Tuple
import random
import math
import json

router = APIRouter()

# ==================== 数据模型 ====================

class ScheduleRequest(BaseModel):
    scale: str = "medium"          # "small" | "medium" | "large" | "custom"
    algorithm: str = "both"        # "iga" | "pso" | "both" | "greedy"
    population_size: int = 60
    generations: int = 120
    use_capacity: bool = True      # 是否启用 AGV 容量约束
    use_priority: bool = True      # 是否启用优先级与交货期
    custom_orders: Optional[int] = None  # 自定义订单数 (scale="custom"时生效)
    custom_agvs: Optional[int] = None    # 自定义AGV数 (scale="custom"时生效)
    order_mode: str = "random"     # "random"=系统随机生成 | "custom"=按产品构成生成
    product_counts: Optional[Dict[str, int]] = None  # 自定义构成 {产品名: 份数}
    mode: str = "one_order"  # "one_order" = 一单到底 | "fjsp" = 柔性作业车间调度(穿插)

# ==================== 车间配置 ====================

GRID_W, GRID_H = 20, 15
AGV_SPEED = 1.0                    # m/s
AGV_CAPACITY = 10                  # 最大载重 (原材料单位)

# ---- 站点坐标（从左到右四带式布局: 充电区→原料仓→加工区→存放区）----
RAW_MATERIAL_WAREHOUSES = [
    {"id": "rm_steel",   "name": "原料仓-钢",   "material": "steel",   "x": 7,  "y": 3},
    {"id": "rm_aluminum","name": "原料仓-铝",   "material": "aluminum","x": 7,  "y": 7},
    {"id": "rm_plastic", "name": "原料仓-塑料", "material": "plastic",  "x": 7,  "y": 11},
]

PROCESSING_AREAS = [
    {"id": "pa_cutting",  "name": "切割车间", "process_type": "cutting",  "x": 11, "y": 5},
    {"id": "pa_welding",  "name": "焊接车间", "process_type": "welding",  "x": 14, "y": 5},
    {"id": "pa_assembly", "name": "组装车间", "process_type": "assembly", "x": 11, "y": 10},
    {"id": "pa_painting", "name": "喷涂车间", "process_type": "painting", "x": 14, "y": 10},
]

STORAGE_AREAS = [
    {"id": "sa_a", "name": "存放区A", "x": 18, "y": 3,  "capacity": 100},
    {"id": "sa_b", "name": "存放区B", "x": 18, "y": 7,  "capacity": 200},
    {"id": "sa_c", "name": "存放区C", "x": 18, "y": 11, "capacity": 150},
]

def _get_charging_zone(num_agvs: int) -> List[Tuple[float,float]]:
    """
    动态生成矩形充电区车位（左侧 x=1..5, y=3..12），车位数 >= AGV数，上限50
    四带式布局最左带，与原料仓(x=7)隔一列缓冲(x=6)
    """
    num_agvs = max(1, min(num_agvs, 50))
    # y=3..12 (10行)，x从1往右扩展列
    #   ≤40台：4列 (x=1..4) = 40 车位
    #   ≤50台：5列 (x=1..5) = 50 车位
    cols = 5 if num_agvs > 40 else 4
    spots = []
    for y in range(3, 13):           # y=3,4,5,6,7,8,9,10,11,12
        for x in range(1, 1 + cols):  # x=1..4 或 1..5
            spots.append((float(x), float(y)))
    return spots[:num_agvs]

def _get_agv_positions(num_agvs: int):
    """
    AGV初始位置 = 充电区车位（每台AGV-k 分配第 k 个车位，不再使用车间中央硬编码坐标）
    支持1~50台，车位不足时自动扩展充电区列数
    """
    return _get_charging_zone(num_agvs)

CHARGING_STATION = {"id": "charge", "name": "充电站", "x": 3, "y": 7}  # 保留向后兼容（充电区中心）

# ---- 工艺加工时间 ----
PROCESSING_TIMES = {
    "cutting":  10,
    "welding":  15,
    "assembly": 8,
    "painting": 12,
}

# ---- 产品定义 (与 init_db.py 对应) ----
PRODUCTS = [
    {
        "id": 0, "name": "机箱外壳",
        "materials": [("steel", 2)],
        "process_route": ["cutting", "welding", "painting"],
    },
    {
        "id": 1, "name": "散热器",
        "materials": [("aluminum", 1)],
        "process_route": ["cutting", "assembly"],
    },
    {
        "id": 2, "name": "控制面板",
        "materials": [("plastic", 3), ("steel", 1)],
        "process_route": ["cutting", "assembly", "painting"],
    },
    {
        "id": 3, "name": "支架",
        "materials": [("steel", 1)],
        "process_route": ["cutting", "welding"],
    },
    {
        "id": 4, "name": "防护罩",
        "materials": [("aluminum", 2), ("plastic", 1)],
        "process_route": ["cutting", "welding", "assembly", "painting"],
    },
]

# ---- AGV 初始位置与颜色 ----
DEFAULT_AGV_POSITIONS = [(8,6), (10,6), (12,6), (9,8), (11,8),
                          (7,4), (13,4), (8,10), (12,10), (10,10)]
AGV_COLORS = [
    "#e74c3c", "#3498db", "#2ecc71", "#f39c12", "#9b59b6",
    "#1abc9c", "#e67e22", "#2980b9", "#c0392b", "#16a085",
    "#8e44ad", "#27ae60", "#d35400", "#2c3e50", "#f1c40f",
    "#7f8c8d", "#e91e63", "#00bcd4", "#ff5722", "#607d8b",
]

def _get_agv_colors(num_agvs: int):
    """动态生成AGV颜色（色相均匀分布）"""
    import colorsys
    colors = list(AGV_COLORS)
    if num_agvs <= len(colors):
        return colors[:num_agvs]
    for i in range(len(colors), num_agvs):
        hue = (i * 0.618033988749895) % 1.0  # 黄金比例分布
        r, g, b = colorsys.hsv_to_rgb(hue, 0.7, 0.85)
        colors.append(f"#{int(r*255):02x}{int(g*255):02x}{int(b*255):02x}")
    return colors

# ==================== 工具函数 ====================

def manhattan(a: Tuple[float,float], b: Tuple[float,float]) -> float:
    return abs(a[0]-b[0]) + abs(a[1]-b[1])

def get_station_by_name(name: str) -> Optional[dict]:
    """按名称查找站点坐标"""
    for s in RAW_MATERIAL_WAREHOUSES + PROCESSING_AREAS + STORAGE_AREAS:
        if s["name"] == name:
            return s
    return None

def get_station_by_process_type(ptype: str) -> Optional[dict]:
    """按工艺类型查找加工区坐标"""
    for pa in PROCESSING_AREAS:
        if pa["process_type"] == ptype:
            return pa
    return None

def get_material_warehouse(mat_type: str) -> Optional[dict]:
    """按原材料类型查找原料仓坐标"""
    for rm in RAW_MATERIAL_WAREHOUSES:
        if rm["material"] == mat_type:
            return rm
    return None

# ==================== 场景生成器 ====================

# 优先级权重定义（订单生成共用）
PRIORITY_LEVELS = [
    {"priority": 3, "weight": 0.30, "name": "紧急"},
    {"priority": 2, "weight": 0.50, "name": "普通"},
    {"priority": 1, "weight": 0.20, "name": "低优"},
]


def _build_order(product: dict, order_id: int, use_priority: bool = True) -> dict:
    """根据产品定义构建单个订单（下单数量/优先级/交货期/存放区随机生成）。"""
    material_weight = sum(qty for _, qty in product["materials"])
    # 数量: 1-5，但受AGV单次载重容量约束（保证单订单载重 <= AGV_CAPACITY）
    max_qty = max(1, AGV_CAPACITY // material_weight) if material_weight > 0 else 5
    quantity = random.randint(1, min(5, max_qty))

    # 优先级
    if use_priority:
        r = random.random()
        cumulative = 0
        priority = 2  # 默认普通
        for pl in PRIORITY_LEVELS:
            cumulative += pl["weight"]
            if r <= cumulative:
                priority = pl["priority"]
                break
    else:
        priority = 2

    # 交货期: 基于工序步数和加工时间估算最短完成时间，加上随机缓冲
    total_proc_time = sum(PROCESSING_TIMES.get(pt, 10) for pt in product["process_route"])
    base_transport = len(product["process_route"]) * 15  # 粗略运输时间
    min_possible = (total_proc_time + base_transport) * quantity * 0.7 / AGV_SPEED
    due_time = round(min_possible + random.uniform(20, 80), 1)

    # 存放区: 随机分配
    storage = random.choice(STORAGE_AREAS)

    return {
        "id": order_id,
        "product_id": product["id"],
        "product_name": product["name"],
        "quantity": quantity,
        "priority": priority,
        "priority_name": [pl["name"] for pl in PRIORITY_LEVELS if pl["priority"] == priority][0],
        "due_time": due_time,
        "material_weight": material_weight,
        "process_route": product["process_route"],
        "materials": product["materials"],
        "storage_area": storage["name"],
        "storage_x": storage["x"],
        "storage_y": storage["y"],
    }


def generate_scenario(scale: str = "medium", use_priority: bool = True):
    """
    生成柔性车间调度场景（系统随机：产品类型随机抽取）。
    scale: 'small' (K=5, M=3) / 'medium' (K=20, M=5) / 'large' (K=50, M=10)
    返回: orders 列表, num_agvs
    """
    scale_config = {
        "small":  {"num_orders": 5,  "num_agvs": 3},
        "medium": {"num_orders": 20, "num_agvs": 5},
        "large":  {"num_orders": 50, "num_agvs": 10},
    }
    cfg = scale_config.get(scale, scale_config["medium"])
    K, M = cfg["num_orders"], cfg["num_agvs"]

    orders = []
    for i in range(K):
        product = random.choice(PRODUCTS)
        orders.append(_build_order(product, i, use_priority))

    return orders, M


def generate_custom_scenario(product_counts: dict, num_agvs: int, use_priority: bool = True,
                             total_orders: int = None):
    """
    按指定产品构成生成订单（自定义构成：用户指定每种产品生成几份订单）。
    product_counts: {产品名: 订单份数}，例如 {"支架": 3, "散热器": 2}
    total_orders: 目标总订单数（如提供则自动截断超出部分，保证总数一致）。
    返回: orders 列表, num_agvs
    """
    orders = []
    oid = 0
    for pname, cnt in product_counts.items():
        product = next((p for p in PRODUCTS if p["name"] == pname), None)
        if not product:
            continue
        for _ in range(int(cnt)):
            if total_orders and oid >= total_orders:
                break
            orders.append(_build_order(product, oid, use_priority))
            oid += 1
    return orders, num_agvs


def expand_order_tasks(order: dict) -> List[dict]:
    """
    将一个订单展开为运输任务链。
    第1段: 原料仓 → 第一道加工区 (可能经多个原料仓)
    第j段 (j>1, j<=S): 第j-1道加工区 → 第j道加工区
    最后一段: 最后一道加工区 → 存放区
    """
    tasks = []
    route = order["process_route"]       # ["cutting", "welding", "assembly", ...]
    materials = order["materials"]       # [("steel", 2), ...]
    storage_name = order["storage_area"]
    storage = get_station_by_name(storage_name)

    S = len(route)

    # 段1: 原料仓 → 第一道加工区
    first_pa = get_station_by_process_type(route[0])
    # 收集所有需要的原料仓坐标，按就近原则排序（从第一道加工区的角度）
    warehouses = []
    for mat_type, qty in materials:
        wh = get_material_warehouse(mat_type)
        if wh:
            warehouses.append((wh["x"], wh["y"], wh["name"]))

    if warehouses:
        # 按离第一道加工区的距离排序（最近的先取）
        warehouses.sort(key=lambda w: manhattan((w[0], w[1]), (first_pa["x"], first_pa["y"])))
        pickup = (warehouses[0][0], warehouses[0][1])
        pickup_name = warehouses[0][2]
        # 如果有多种原料，取料点是最后一个仓库
        if len(warehouses) > 1:
            pickup = (warehouses[-1][0], warehouses[-1][1])
            pickup_name = "、".join(w[2] for w in warehouses)
    else:
        pickup = (first_pa["x"], first_pa["y"])
        pickup_name = "原料仓"

    tasks.append({
        "task_id": f"{order['id']}_s0",
        "order_id": order["id"],
        "step": 0,
        "pickup_x": pickup[0], "pickup_y": pickup[1],
        "pickup_name": pickup_name,
        "delivery_x": first_pa["x"], "delivery_y": first_pa["y"],
        "delivery_name": first_pa["name"],
        "process_type": route[0],
        "processing_time": PROCESSING_TIMES.get(route[0], 10),
        "is_last_step": (S == 1),
    })

    # 中间段: 加工区(j-1) → 加工区(j)
    for j in range(1, S):
        prev_pa = get_station_by_process_type(route[j-1])
        curr_pa = get_station_by_process_type(route[j])
        tasks.append({
            "task_id": f"{order['id']}_s{j}",
            "order_id": order["id"],
            "step": j,
            "pickup_x": prev_pa["x"], "pickup_y": prev_pa["y"],
            "pickup_name": prev_pa["name"],
            "delivery_x": curr_pa["x"], "delivery_y": curr_pa["y"],
            "delivery_name": curr_pa["name"],
            "process_type": route[j],
            "processing_time": PROCESSING_TIMES.get(route[j], 10),
            "is_last_step": (j == S - 1),
        })

    # 最后一段: 最后一道加工区 → 存放区
    last_pa = get_station_by_process_type(route[-1])
    if storage:
        tasks.append({
            "task_id": f"{order['id']}_s{S}",
            "order_id": order["id"],
            "step": S,
            "pickup_x": last_pa["x"], "pickup_y": last_pa["y"],
            "pickup_name": last_pa["name"],
            "delivery_x": storage["x"], "delivery_y": storage["y"],
            "delivery_name": storage["name"],
            "process_type": None,
            "processing_time": 0,
            "is_last_step": True,
        })

    return tasks


# ==================== 仿真引擎 ====================

def simulate(assignment: List[int], orders: List[dict],
             agv_positions: List[Tuple[float,float]],
             use_capacity: bool = True,
             use_priority: bool = True) -> dict:
    """
    给定订单→AGV分配方案，模拟每台AGV的完整时间线。

    assignment[i] = AGV编号 (0 ~ M-1)

    返回:
    {
        makespan, tardiness, load_imbalance, total_distance,
        capacity_violations, gantt, agv_routes, agv_final_times,
        agv_loads, fitness
    }
    """
    M = max(assignment) + 1 if assignment else 1
    agv_time = [0.0] * M
    agv_pos = [list(p) for p in agv_positions]
    agv_load = [0.0] * M

    gantt = []
    agv_routes = {i: [] for i in range(M)}
    order_end_times = {}   # order_id → end_time
    capacity_violations = 0

    # 按 AGV 分组订单，按分配顺序处理
    for agv_id in range(M):
        # 获取分配给该 AGV 的订单（保持原顺序）
        assigned_orders = [(i, orders[i]) for i, a in enumerate(assignment) if a == agv_id]

        for oi, order in assigned_orders:
            order_weight = order["material_weight"] * order["quantity"]

            # 容量检查（一单一送语义：单订单载重不得超过AGV容量上限）
            if use_capacity and order_weight > AGV_CAPACITY:
                capacity_violations += 1
                # 仍然模拟，但标记为超限（适应度中惩罚）

            # 展开为运输任务链
            tasks = expand_order_tasks(order)
            prev_task_end = agv_time[agv_id]

            for task in tasks:
                px, py = task["pickup_x"], task["pickup_y"]
                dx, dy = task["delivery_x"], task["delivery_y"]
                cx, cy = agv_pos[agv_id]

                # 空载行驶: 当前位置 → 取料点
                empty_dist = manhattan((cx, cy), (px, py))
                empty_time = empty_dist / AGV_SPEED

                # 负载行驶: 取料点 → 卸料点
                loaded_dist = manhattan((px, py), (dx, dy))
                loaded_time = loaded_dist / AGV_SPEED

                # 工序顺序约束: 最早可开始时间
                earliest_start = prev_task_end
                if task["step"] == 0:
                    earliest_start = agv_time[agv_id]

                t_start = max(earliest_start, agv_time[agv_id])
                t_pickup = t_start + empty_time
                t_delivery = t_pickup + loaded_time

                gantt.append({
                    "agv_id": agv_id,
                    "order_id": task["order_id"],
                    "task_id": task["task_id"],
                    "step": task["step"],
                    "product_name": order["product_name"],
                    "start_time": round(t_start, 2),
                    "pickup_time": round(t_pickup, 2),
                    "end_time": round(t_delivery, 2),
                    "pickup_name": task["pickup_name"],
                    "delivery_name": task["delivery_name"],
                    "process_type": task["process_type"],
                    "processing_time": task["processing_time"],
                    "empty_time": round(empty_time, 2),
                    "loaded_time": round(loaded_time, 2),
                })

                agv_routes[agv_id].append({
                    "order_id": task["order_id"],
                    "task_id": task["task_id"],
                    "step": task["step"],
                    "from": [cx, cy],
                    "pickup": [px, py],
                    "delivery": [dx, dy],
                    "start_time": round(t_start, 2),
                    "pickup_time": round(t_pickup, 2),
                    "end_time": round(t_delivery, 2),
                })

                agv_time[agv_id] = t_delivery
                agv_pos[agv_id] = [dx, dy]

                # 加工时间等待
                if task["processing_time"] > 0:
                    prev_task_end = t_delivery + task["processing_time"]
                else:
                    prev_task_end = t_delivery

                # 如果这是最后一步（送达存放区），记录订单完成时间
                if task["is_last_step"] and task["process_type"] is None:
                    order_end_times[task["order_id"]] = t_delivery

            agv_load[agv_id] += order_weight

    # ---- 任务完成后：AGV 返回充电区 ----
    charging_zone = _get_charging_zone(M)  # M台AGV的充电车位
    for agv_id in range(M):
        if agv_time[agv_id] == 0:
            continue  # 没有任务的AGV，不用返回
        cx, cy = agv_pos[agv_id]                        # 最后一趟送达点
        spot_x, spot_y = charging_zone[agv_id]          # 这台AGV的车位
        return_dist = abs(cx - spot_x) + abs(cy - spot_y)
        return_time = return_dist / AGV_SPEED
        if return_dist > 0:
            gantt.append({
                "agv_id": agv_id,
                "order_id": -1,
                "task_id": -1,
                "step": -1,
                "product_name": "返回充电区",
                "start_time": round(agv_time[agv_id], 2),
                "pickup_time": round(agv_time[agv_id], 2),
                "end_time": round(agv_time[agv_id] + return_time, 2),
                "pickup_name": f"AGV-{agv_id+1}位置",
                "delivery_name": f"充电区-{agv_id+1}",
                "process_type": "返回",
                "processing_time": 0,
                "empty_time": round(return_time, 2),
                "loaded_time": 0,
            })
            agv_routes[agv_id].append({
                "order_id": -1,
                "task_id": -1,
                "step": -1,
                "from": [cx, cy],
                "pickup": [cx, cy],
                "delivery": [spot_x, spot_y],
                "start_time": round(agv_time[agv_id], 2),
                "pickup_time": round(agv_time[agv_id], 2),
                "end_time": round(agv_time[agv_id] + return_time, 2),
            })
        agv_time[agv_id] += return_time
        agv_pos[agv_id] = [spot_x, spot_y]

    # ---- 计算指标 ----
    makespan = round(max(agv_time), 2) if any(agv_time) else 0

    # 超时惩罚
    tardiness = 0.0
    if use_priority:
        for order in orders:
            oid = order["id"]
            if oid in order_end_times:
                end_t = order_end_times[oid]
                delay = max(0, end_t - order["due_time"])
                tardiness += order["priority"] * delay
    tardiness = round(tardiness, 2)

    # 负载不均衡度
    mean_load = sum(agv_load) / M if M > 0 else 0
    load_imbalance = round(sum(abs(l - mean_load) for l in agv_load), 2)

    # 总行驶距离
    total_distance = round(sum(
        g["empty_time"] + g["loaded_time"] for g in gantt
    ), 2)

    return {
        "makespan": makespan,
        "tardiness": tardiness,
        "load_imbalance": load_imbalance,
        "total_distance": total_distance,
        "capacity_violations": capacity_violations,
        "gantt": gantt,
        "agv_routes": agv_routes,
        "agv_final_times": [round(t, 2) for t in agv_time],
        "agv_loads": [round(l, 2) for l in agv_load],
    }


# ==================== 适应度函数 ====================

def fitness(sim_result: dict, weights: dict = None) -> tuple:
    """
    字典序多目标适应度 (越小越好)

    返回元组，Python 元组比较天然为字典序:
      (makespan, tardiness, load_imbalance, total_distance, capacity_violations)

    优化顺序严格为:
      1. makespan (完工时间) ← 第一优先级，算法不可为其他指标牺牲此目标
      2. tardiness (超时惩罚) ← 完工时间相同时比此项
      3. load_imbalance (负载均衡) ← 前两项相同时比此项
      4. total_distance (行驶距离) ← 最后参考
      5. capacity_violations ← 硬约束

    元组比较等价于:
      if a.makespan != b.makespan: return a.makespan < b.makespan
      if a.tardiness != b.tardiness: return a.tardiness < b.tardiness
      ...
    """
    return (
        sim_result["makespan"],
        sim_result["tardiness"],
        sim_result["load_imbalance"],
        sim_result["total_distance"],
        sim_result["capacity_violations"],
    )


def fitness_scalar(sim_result: dict, weights: dict = None) -> float:
    """
    将字典序适应度映射为标量，仅用于结果展示（如前端显示一个数值）。
    算法内部比较使用 fitness() 元组比较，不使用此函数。
    """
    if weights is None:
        weights = {
            "w_makespan": 1000000.0,
            "w_tardiness": 1.0,
            "w_imbalance": 0.0001,
            "w_distance": 0.00001,
            "w_capacity_pen": 100.0,
        }
    return (
        weights["w_makespan"] * sim_result["makespan"]
        + weights["w_tardiness"] * sim_result["tardiness"]
        + weights["w_imbalance"] * sim_result["load_imbalance"]
        + weights["w_distance"] * sim_result["total_distance"]
        + weights["w_capacity_pen"] * sim_result["capacity_violations"]
    )


# ==================== 贪心基线 ====================

def greedy_schedule(orders: List[dict], agv_positions: List[Tuple[float,float]],
                    use_capacity: bool = True, use_priority: bool = True,
                    sort_key: str = "priority"):
    """
    按指定排序策略逐个分配，每次选择完成最早的 AGV。
    sort_key: "priority" | "due_time" | "weight" | "random"
    返回: (assignment, sim_result)
    """
    K = len(orders)
    M = len(agv_positions)

    # 按指定策略排序
    if sort_key == "priority":
        sorted_indices = sorted(range(K), key=lambda i: orders[i]["priority"], reverse=True)
    elif sort_key == "due_time":
        sorted_indices = sorted(range(K), key=lambda i: orders[i]["due_time"])
    elif sort_key == "weight":
        sorted_indices = sorted(range(K),
            key=lambda i: orders[i]["material_weight"] * orders[i]["quantity"], reverse=True)
    else:  # random
        sorted_indices = list(range(K))
        random.shuffle(sorted_indices)
    assignment = [-1] * K

    agv_time = [0.0] * M
    agv_pos = [list(p) for p in agv_positions]
    agv_load = [0.0] * M

    for idx in sorted_indices:
        order = orders[idx]
        order_weight = order["material_weight"] * order["quantity"]

        best_agv = -1
        best_end = float("inf")

        for k in range(M):
            # 容量检查（一单一送语义：单订单载重不得超过AGV容量上限）
            if use_capacity and order_weight > AGV_CAPACITY:
                continue

            # 估算该订单分配给AGV-k的完成时间
            tasks = expand_order_tasks(order)
            current_time = agv_time[k]
            current_pos = list(agv_pos[k])
            prev_end = current_time

            for task in tasks:
                px, py = task["pickup_x"], task["pickup_y"]
                dx, dy = task["delivery_x"], task["delivery_y"]
                empty_dist = manhattan(tuple(current_pos), (px, py))
                loaded_dist = manhattan((px, py), (dx, dy))
                empty_time = empty_dist / AGV_SPEED
                loaded_time = loaded_dist / AGV_SPEED

                earliest = prev_end if task["step"] > 0 else current_time
                t_start = max(earliest, current_time)
                t_end = t_start + empty_time + loaded_time
                current_time = t_end
                current_pos = [dx, dy]
                prev_end = t_end + task["processing_time"]

            if current_time < best_end:
                best_end = current_time
                best_agv = k

        # 如果所有 AGV 容量都不够，选完成最早的（允许超限）
        if best_agv == -1:
            for k in range(M):
                tasks = expand_order_tasks(order)
                current_time = agv_time[k]
                current_pos = list(agv_pos[k])
                prev_end = current_time
                for task in tasks:
                    px, py = task["pickup_x"], task["pickup_y"]
                    dx, dy = task["delivery_x"], task["delivery_y"]
                    empty_dist = manhattan(tuple(current_pos), (px, py))
                    loaded_dist = manhattan((px, py), (dx, dy))
                    empty_time = empty_dist / AGV_SPEED
                    loaded_time = loaded_dist / AGV_SPEED
                    earliest = prev_end if task["step"] > 0 else current_time
                    t_start = max(earliest, current_time)
                    t_end = t_start + empty_time + loaded_time
                    current_time = t_end
                    prev_end = t_end + task["processing_time"]
                if current_time < best_end:
                    best_end = current_time
                    best_agv = k

        assignment[idx] = best_agv
        agv_time[best_agv] = best_end
        agv_pos[best_agv] = [order["storage_x"], order["storage_y"]]
        agv_load[best_agv] += order_weight

    sim_result = simulate(assignment, orders, agv_positions, use_capacity, use_priority)
    return assignment, sim_result


# ==================== IGA (改进遗传算法) ====================

def iga_optimize(orders: List[dict], agv_positions: List[Tuple[float,float]],
                 pop_size: int = 60, generations: int = 120,
                 use_capacity: bool = True, use_priority: bool = True) -> dict:
    """
    改进遗传算法 (IGA) — 2025-07 重写
    - 整数编码（订单→AGV分配）
    - 均匀交叉（适合分配问题，替代OX）
    - 锦标赛选择 + 精英保留
    - 自适应变异率 + 贪心种子注入
    """
    K = len(orders)
    M = len(agv_positions)

    # ---- 初始化种群（多起点贪心种子）----
    greedy_assign, greedy_sim = greedy_schedule(orders, agv_positions, use_capacity, use_priority)
    greedy_ms = greedy_sim["makespan"]
    population = [list(greedy_assign)]  # 种子0: 默认贪心（按优先级）

    # 种子1~3: 不同排序策略的贪心解
    for sk in ["due_time", "weight", "random"]:
        alt_assign, _ = greedy_schedule(orders, agv_positions, use_capacity, use_priority, sort_key=sk)
        population.append(list(alt_assign))

    # 种子4+: 贪心解的局部扰动变体
    for _ in range(max(0, pop_size // 5 - 3)):
        variant = list(greedy_assign)
        for i in range(K):
            if random.random() < 0.15:
                variant[i] = random.randint(0, M-1)
        population.append(variant)

    # 剩余: 均匀随机
    while len(population) < pop_size:
        population.append([random.randint(0, M-1) for _ in range(K)])

    def evaluate(chromosome):
        sim = simulate(chromosome, orders, agv_positions, use_capacity, use_priority)
        return fitness(sim)

    elite_size = max(2, pop_size // 10)
    tournament_size = 3
    crossover_rate = 0.9
    base_mutation_rate = 0.15

    # 收敛曲线: 起点=贪心基线makespan，后续每代记录最优个体makespan
    convergence = [round(greedy_ms, 1)]
    prev_best = float('inf')

    for gen in range(generations):
        scores = [evaluate(p) for p in population]
        best_idx = min(range(pop_size), key=lambda i: scores[i])
        best_score = scores[best_idx]
        # 记录makespan（用户关心的主目标），而非原始fitness
        best_sim = simulate(population[best_idx], orders, agv_positions, use_capacity, use_priority)
        convergence.append(round(best_sim["makespan"], 1))

        # 精英保留
        ranked = sorted(range(pop_size), key=lambda i: scores[i])
        elites = [population[i][:] for i in ranked[:elite_size]]

        # 自适应变异率: 连续N代无改善则增大变异
        no_improve = (len(convergence) > 10 and
                      convergence[-1] >= convergence[-10])
        mutation_rate = base_mutation_rate * (3.0 if no_improve else 1.0)

        new_population = list(elites)

        while len(new_population) < pop_size:
            # 锦标赛选择
            def tournament():
                cand = random.sample(range(pop_size), tournament_size)
                return population[min(cand, key=lambda i: scores[i])]

            parent1 = tournament()
            parent2 = tournament()

            # 均匀交叉: 每个基因独立从任一父代继承
            if random.random() < crossover_rate:
                child = [parent1[i] if random.random() < 0.5 else parent2[i]
                         for i in range(K)]
            else:
                child = parent1[:]

            # 变异: 随机重分配少数基因
            for i in range(K):
                if random.random() < mutation_rate:
                    child[i] = random.randint(0, M-1)

            new_population.append(child)

        population = new_population[:pop_size]

    # 最终评估
    final_scores = [evaluate(p) for p in population]
    best_idx = min(range(pop_size), key=lambda i: final_scores[i])
    best_assign = population[best_idx]
    best_sim = simulate(best_assign, orders, agv_positions, use_capacity, use_priority)

    return {
        "makespan": best_sim["makespan"],
        "tardiness": best_sim["tardiness"],
        "load_imbalance": best_sim["load_imbalance"],
        "total_distance": best_sim["total_distance"],
        "capacity_violations": best_sim["capacity_violations"],
        "fitness": round(fitness_scalar(best_sim), 2),
        "assignment": best_assign,
        "gantt": best_sim["gantt"],
        "agv_routes": best_sim["agv_routes"],
        "agv_final_times": best_sim["agv_final_times"],
        "agv_loads": best_sim["agv_loads"],
        "convergence": convergence,
    }


# ==================== PSO (粒子群优化) ====================

def softmax(arr):
    """数值稳定的 softmax"""
    mx = max(arr)
    exps = [math.exp(v - mx) for v in arr]
    s = sum(exps)
    return [e / s for e in exps]


def pso_optimize(orders: List[dict], agv_positions: List[Tuple[float,float]],
                 pop_size: int = 60, generations: int = 120,
                 use_capacity: bool = True, use_priority: bool = True) -> dict:
    """
    粒子群优化 (PSO) — 2025-07 重写
    - 连续松弛 + softmax归一化 + 环形邻域
    - 贪心种子注入 + 增大高斯扰动 + 自适应惯性
    """
    K = len(orders)
    M = len(agv_positions)

    def decode(particle_x):
        """将 K×M 实数矩阵解码为整数分配"""
        assign = []
        for i in range(K):
            assign.append(max(range(M), key=lambda k: particle_x[i][k]))
        return assign

    def evaluate_particle(particle_x):
        assign = decode(particle_x)
        sim = simulate(assign, orders, agv_positions, use_capacity, use_priority)
        return fitness(sim)

    def assignment_to_softmax(assign):
        """将整数分配转为one-hot softmax向量"""
        x = [[0.0]*M for _ in range(K)]
        for i in range(K):
            x[i][assign[i]] = 1.0
        return x

    # ---- 初始化（多起点贪心种子）----
    greedy_assign, greedy_sim = greedy_schedule(orders, agv_positions, use_capacity, use_priority)
    greedy_ms = greedy_sim["makespan"]

    particles_x = []
    particles_v = []

    # 粒子0: 默认贪心解（one-hot）
    particles_x.append(assignment_to_softmax(greedy_assign))
    particles_v.append([[random.uniform(-0.05, 0.05) for _ in range(M)] for _ in range(K)])

    # 粒子1~3: 不同排序策略的贪心解
    for sk in ["due_time", "weight", "random"]:
        alt_assign, _ = greedy_schedule(orders, agv_positions, use_capacity, use_priority, sort_key=sk)
        particles_x.append(assignment_to_softmax(alt_assign))
        particles_v.append([[random.uniform(-0.05, 0.05) for _ in range(M)] for _ in range(K)])

    # 粒子4~P/4: 贪心解的扰动变体
    for _ in range(max(0, pop_size // 4 - 3)):
        variant = list(greedy_assign)
        for i in range(K):
            if random.random() < 0.15:
                variant[i] = random.randint(0, M-1)
        particles_x.append(assignment_to_softmax(variant))
        particles_v.append([[random.uniform(-0.1, 0.1) for _ in range(M)] for _ in range(K)])

    # 剩余: 随机初始化
    while len(particles_x) < pop_size:
        x = [[random.random() for _ in range(M)] for _ in range(K)]
        for i in range(K):
            x[i] = softmax(x[i])
        particles_x.append(x)
        particles_v.append([[random.uniform(-0.1, 0.1) for _ in range(M)] for _ in range(K)])

    particles_best_x = [[row[:] for row in p] for p in particles_x]
    particles_best_score = [evaluate_particle(p) for p in particles_x]

    global_best_idx = min(range(pop_size), key=lambda i: particles_best_score[i])
    global_best_score = particles_best_score[global_best_idx]
    global_best_x = [row[:] for row in particles_x[global_best_idx]]

    # PSO 参数
    w_start, w_end = 0.9, 0.3
    c1, c2 = 1.8, 1.8

    # 收敛曲线: 起点=贪心基线makespan
    convergence = [round(greedy_ms, 1)]

    for gen in range(generations):
        w = w_start - (w_start - w_end) * gen / generations

        # 评估
        for p_idx in range(pop_size):
            score = evaluate_particle(particles_x[p_idx])
            if score < particles_best_score[p_idx]:
                particles_best_score[p_idx] = score
                particles_best_x[p_idx] = [row[:] for row in particles_x[p_idx]]

            if score < global_best_score:
                global_best_score = score
                global_best_x = [row[:] for row in particles_x[p_idx]]

        convergence.append(round(simulate(decode(global_best_x), orders, agv_positions, use_capacity, use_priority)["makespan"], 1))

        # 更新速度与位置
        for p_idx in range(pop_size):
            neighbors = [(p_idx-2)%pop_size, (p_idx-1)%pop_size,
                         (p_idx+1)%pop_size, (p_idx+2)%pop_size]
            local_best_idx = min(neighbors, key=lambda n: particles_best_score[n])
            local_best = particles_best_x[local_best_idx]

            for i in range(K):
                for k in range(M):
                    r1, r2 = random.random(), random.random()
                    particles_v[p_idx][i][k] = (
                        w * particles_v[p_idx][i][k]
                        + c1 * r1 * (particles_best_x[p_idx][i][k] - particles_x[p_idx][i][k])
                        + c2 * r2 * (local_best[i][k] - particles_x[p_idx][i][k])
                    )
                    particles_x[p_idx][i][k] += particles_v[p_idx][i][k]
                particles_x[p_idx][i] = softmax(particles_x[p_idx][i])

        # 高斯扰动 (每5代，增大扰动幅度)
        if gen % 5 == 0 and gen > 0:
            for p_idx in range(pop_size):
                if particles_best_score[p_idx] == global_best_score:
                    continue
                for i in range(K):
                    for k in range(M):
                        particles_x[p_idx][i][k] += random.gauss(0, 0.1)
                    particles_x[p_idx][i] = softmax(particles_x[p_idx][i])

    # 最优解
    best_assign = decode(global_best_x)
    best_sim = simulate(best_assign, orders, agv_positions, use_capacity, use_priority)

    return {
        "makespan": best_sim["makespan"],
        "tardiness": best_sim["tardiness"],
        "load_imbalance": best_sim["load_imbalance"],
        "total_distance": best_sim["total_distance"],
        "capacity_violations": best_sim["capacity_violations"],
        "fitness": round(fitness_scalar(best_sim), 2),
        "assignment": best_assign,
        "gantt": best_sim["gantt"],
        "agv_routes": best_sim["agv_routes"],
        "agv_final_times": best_sim["agv_final_times"],
        "agv_loads": best_sim["agv_loads"],
        "convergence": convergence,
    }


# ==================== FJSP 柔性作业车间调度 ====================

def _expand_all_tasks(orders: List[dict]) -> List[dict]:
    """
    将所有订单展开为全局任务列表，每个任务有全局唯一索引。
    返回: [{global_idx, order_id, step, pickup_x, pickup_y, pickup_name,
            delivery_x, delivery_y, delivery_name, process_type, processing_time,
            is_last_step, prev_proc_time}, ...]
    prev_proc_time: 前序工序的加工时间(如果step>0), 用于前序约束
    """
    all_tasks = []
    for order in orders:
        tasks = expand_order_tasks(order)
        for t in tasks:
            step = t["step"]
            prev_proc = 0
            if step > 0:
                prev_proc_type = order["process_route"][step - 1]
                prev_proc = PROCESSING_TIMES.get(prev_proc_type, 10)
            all_tasks.append({
                "global_idx": len(all_tasks),
                "order_id": t["order_id"],
                "step": step,
                "pickup_x": t["pickup_x"],
                "pickup_y": t["pickup_y"],
                "pickup_name": t["pickup_name"],
                "delivery_x": t["delivery_x"],
                "delivery_y": t["delivery_y"],
                "delivery_name": t["delivery_name"],
                "process_type": t["process_type"],
                "processing_time": t["processing_time"],
                "is_last_step": t["is_last_step"],
                "prev_proc_time": prev_proc,
            })
    return all_tasks


def simulate_fjsp(ms: List[int], os_vec: List[int],
                  orders: List[dict], agv_positions: List[Tuple[float, float]],
                  use_capacity: bool = True,
                  use_priority: bool = True) -> dict:
    """
    FJSP事件驱动仿真引擎。

    ms: 任务→AGV分配向量, ms[i] = AGV编号 (0~M-1), 长度=总任务数
    os_vec: 工序排序向量, os_vec[i] = order_id, 表示第i个执行的是该order_id的下一个任务
            (同order_id多次出现, 按出现顺序对应step 0,1,2...)

    返回与 simulate() 相同格式的结果dict。
    """
    all_tasks = _expand_all_tasks(orders)
    N = len(all_tasks)  # 总任务数
    M = max(ms) + 1 if ms else 1

    # 按order_id分组任务, 每组按step排序
    tasks_by_order = {}
    for t in all_tasks:
        tasks_by_order.setdefault(t["order_id"], []).append(t)
    for oid in tasks_by_order:
        tasks_by_order[oid].sort(key=lambda t: t["step"])

    # 任务指针: 每个order的下一个待处理任务索引
    task_pointer = {oid: 0 for oid in tasks_by_order}
    # 任务完成时间
    task_end_time = {}
    # 全局任务索引 → order_id中的step
    global_to_task = {t["global_idx"]: t for t in all_tasks}

    agv_time = [0.0] * M
    agv_pos = [list(p) for p in agv_positions]
    agv_load = [0.0] * M

    gantt = []
    agv_routes = {i: [] for i in range(M)}
    order_end_times = {}
    capacity_violations = 0
    total_distance = 0.0

    # 按OS顺序处理任务
    for job_ref in os_vec:
        order_id = job_ref
        if task_pointer[order_id] >= len(tasks_by_order[order_id]):
            continue  # 该订单所有任务已完成(不应发生)

        task = tasks_by_order[order_id][task_pointer[order_id]]
        task_pointer[order_id] += 1
        gidx = task["global_idx"]

        agv_id = ms[gidx]

        # 容量检查
        order = orders[order_id]
        order_weight = order["material_weight"] * order["quantity"]
        if use_capacity and order_weight > AGV_CAPACITY:
            capacity_violations += 1

        # 前序约束: 如果step>0, 需要前序任务完成 + 加工时间
        if task["step"] > 0:
            prev_task = tasks_by_order[order_id][task["step"] - 1]
            prev_end = task_end_time.get(prev_task["global_idx"], 0)
            earliest_start = prev_end + task["prev_proc_time"]
        else:
            earliest_start = 0.0

        # AGV可用时间
        agv_ready = agv_time[agv_id]

        # 实际开始时间 = max(前序就绪, AGV空闲)
        start_time = max(earliest_start, agv_ready)

        # 空载行驶: AGV当前位置 → 取料点
        pickup = (task["pickup_x"], task["pickup_y"])
        delivery = (task["delivery_x"], task["delivery_y"])
        empty_dist = manhattan(tuple(agv_pos[agv_id]), pickup)
        empty_time = empty_dist / AGV_SPEED

        # 负载行驶: 取料点 → 卸料点
        loaded_dist = manhattan(pickup, delivery)
        loaded_time = loaded_dist / AGV_SPEED

        arrive_pickup = start_time + empty_time
        arrive_delivery = arrive_pickup + loaded_time

        total_distance += empty_dist + loaded_dist

        # 甘特图记录
        gantt_entry = {
            "agv_id": agv_id,
            "order_id": order_id,
            "product_name": order["product_name"],
            "start_time": round(start_time, 2),
            "end_time": round(arrive_delivery, 2),
            "pickup_name": task["pickup_name"],
            "delivery_name": task["delivery_name"],
            "process_type": task["process_type"] or "送达",
            "empty_time": round(empty_time, 2),
            "loaded_time": round(loaded_time, 2),
            "step": task["step"],
        }
        gantt.append(gantt_entry)

        # 路线记录
        agv_routes[agv_id].append({
            "order_id": order_id,
            "from": [agv_pos[agv_id][0], agv_pos[agv_id][1]],
            "pickup": [task["pickup_x"], task["pickup_y"]],
            "delivery": [task["delivery_x"], task["delivery_y"]],
            "process_type": task["process_type"] or "送达",
        })

        # 更新状态
        agv_time[agv_id] = arrive_delivery
        agv_pos[agv_id] = [task["delivery_x"], task["delivery_y"]]
        agv_load[agv_id] += order_weight
        task_end_time[gidx] = arrive_delivery

        if task["is_last_step"]:
            order_end_times[order_id] = arrive_delivery

    # AGV返回充电区
    charging_zone = _get_charging_zone(M)
    for agv_id in range(M):
        if agv_time[agv_id] == 0:
            continue
        cx, cy = agv_pos[agv_id]
        spot_x, spot_y = charging_zone[agv_id]
        return_dist = abs(cx - spot_x) + abs(cy - spot_y)
        return_time = return_dist / AGV_SPEED
        if return_dist > 0:
            gantt.append({
                "agv_id": agv_id,
                "order_id": -1,
                "product_name": "返回充电区",
                "start_time": round(agv_time[agv_id], 2),
                "end_time": round(agv_time[agv_id] + return_time, 2),
                "pickup_name": f"AGV-{agv_id+1}位置",
                "delivery_name": f"充电区-{agv_id+1}",
                "process_type": "返回",
                "empty_time": round(return_time, 2),
                "loaded_time": 0,
                "step": -1,
            })
            agv_routes[agv_id].append({
                "order_id": -1,
                "from": [agv_pos[agv_id][0], agv_pos[agv_id][1]],
                "pickup": [agv_pos[agv_id][0], agv_pos[agv_id][1]],
                "delivery": [spot_x, spot_y],
                "process_type": "返回",
            })
            total_distance += return_dist
            agv_time[agv_id] += return_time
            agv_pos[agv_id] = [float(spot_x), float(spot_y)]

    # 计算指标
    makespan = round(max(agv_time), 2) if agv_time else 0
    tardiness = 0.0
    if use_priority:
        for oid, end_time in order_end_times.items():
            order = orders[oid]
            if end_time > order["due_time"]:
                tardiness += order["priority"] * (end_time - order["due_time"])

    loads = [agv_load[a] for a in range(M)]
    avg_load = sum(loads) / M if M > 0 else 0
    load_imbalance = sum(abs(l - avg_load) for l in loads)

    return {
        "makespan": makespan,
        "tardiness": round(tardiness, 2),
        "load_imbalance": round(load_imbalance, 2),
        "total_distance": round(total_distance, 2),
        "capacity_violations": capacity_violations,
        "gantt": gantt,
        "agv_routes": agv_routes,
        "agv_final_times": [round(t, 2) for t in agv_time],
        "agv_loads": loads,
    }


def _gen_random_os(orders: List[dict]) -> List[int]:
    """生成随机OS向量(满足前序约束的job-reference序列)"""
    job_refs = []
    for order in orders:
        num_steps = len(order["process_route"]) + 1  # S+1段
        job_refs.extend([order["id"]] * num_steps)
    random.shuffle(job_refs)
    return job_refs


def greedy_fjsp(orders: List[dict], agv_positions: List[Tuple[float, float]],
                use_capacity: bool = True, use_priority: bool = True) -> Tuple[List[int], dict]:
    """
    FJSP贪心基线: 按优先级排序订单, 每个任务分配给最早完成的AGV。
    返回: (ms, sim_result)
    """
    all_tasks = _expand_all_tasks(orders)
    N = len(all_tasks)
    M = len(agv_positions)

    # 按订单优先级降序, 同优先级按交货期升序
    sorted_orders = sorted(range(len(orders)), key=lambda i: (-orders[i]["priority"], orders[i]["due_time"]))

    ms = [0] * N
    os_vec = []

    # 逐任务贪心: 按订单顺序, 每个订单按step顺序
    agv_time = [0.0] * M
    agv_pos = [list(p) for p in agv_positions]
    task_end_time = {}

    for oid in sorted_orders:
        order = orders[oid]
        tasks_for_order = [t for t in all_tasks if t["order_id"] == oid]
        tasks_for_order.sort(key=lambda t: t["step"])

        for task in tasks_for_order:
            gidx = task["global_idx"]
            os_vec.append(oid)

            # 前序就绪时间
            if task["step"] > 0:
                prev_task = tasks_for_order[task["step"] - 1]
                prev_end = task_end_time.get(prev_task["global_idx"], 0)
                earliest_start = prev_end + task["prev_proc_time"]
            else:
                earliest_start = 0.0

            # 选择最早完成的AGV
            best_agv = 0
            best_finish = float('inf')
            for a in range(M):
                start = max(earliest_start, agv_time[a])
                empty_dist = manhattan(tuple(agv_pos[a]), (task["pickup_x"], task["pickup_y"]))
                loaded_dist = manhattan((task["pickup_x"], task["pickup_y"]), (task["delivery_x"], task["delivery_y"]))
                finish = start + (empty_dist + loaded_dist) / AGV_SPEED
                if finish < best_finish:
                    best_finish = finish
                    best_agv = a

            ms[gidx] = best_agv
            start = max(earliest_start, agv_time[best_agv])
            empty_dist = manhattan(tuple(agv_pos[best_agv]), (task["pickup_x"], task["pickup_y"]))
            loaded_dist = manhattan((task["pickup_x"], task["pickup_y"]), (task["delivery_x"], task["delivery_y"]))
            finish = start + (empty_dist + loaded_dist) / AGV_SPEED

            agv_time[best_agv] = finish
            agv_pos[best_agv] = [task["delivery_x"], task["delivery_y"]]
            task_end_time[gidx] = finish

    sim = simulate_fjsp(ms, os_vec, orders, agv_positions, use_capacity, use_priority)
    sim["os_vec"] = list(os_vec)
    sim["ms_vec"] = list(ms)
    return ms, sim


def _pox_crossover(parent1_os: List[int], parent2_os: List[int],
                   orders: List[dict]) -> Tuple[List[int], List[int]]:
    """
    POX (Precedence Operation Crossover) for OS vector.
    将订单分为两组J1/J2, 子代1保留父本1中J1的工序位置, 其余用父本2的J2填充。
    """
    order_ids = list(set(parent1_os))
    random.shuffle(order_ids)
    split = len(order_ids) // 2
    j1 = set(order_ids[:split])
    j2 = set(order_ids[split:])

    # Child1: J1 from parent1 (keep positions), J2 from parent2 (fill in order)
    child1 = []
    p2_idx = 0
    for gene in parent1_os:
        if gene in j1:
            child1.append(gene)
        else:
            # 从parent2找下一个属于J2的基因
            while p2_idx < len(parent2_os) and parent2_os[p2_idx] not in j2:
                p2_idx += 1
            if p2_idx < len(parent2_os):
                child1.append(parent2_os[p2_idx])
                p2_idx += 1

    # Child2: J2 from parent2 (keep positions), J1 from parent1 (fill in order)
    child2 = []
    p1_idx = 0
    for gene in parent2_os:
        if gene in j2:
            child2.append(gene)
        else:
            while p1_idx < len(parent1_os) and parent1_os[p1_idx] not in j1:
                p1_idx += 1
            if p1_idx < len(parent1_os):
                child2.append(parent1_os[p1_idx])
                p1_idx += 1

    return child1, child2


def _os_swap_mutation(os_vec: List[int], orders: List[dict]) -> List[int]:
    """OS交换变异: 随机交换两个不同订单的位置(保持前序约束)"""
    mutated = list(os_vec)
    if len(mutated) < 2:
        return mutated
    i, j = random.sample(range(len(mutated)), 2)
    if mutated[i] != mutated[j]:
        mutated[i], mutated[j] = mutated[j], mutated[i]
    return mutated


def _ms_replace_mutation(ms: List[int], M: int, prob: float = 0.15) -> List[int]:
    """MS替换变异: 每个基因以概率prob随机重分配AGV"""
    mutated = list(ms)
    for i in range(len(mutated)):
        if random.random() < prob:
            mutated[i] = random.randint(0, M - 1)
    return mutated


def iga_fjsp(orders: List[dict], agv_positions: List[Tuple[float, float]],
             pop_size: int = 60, generations: int = 120,
             use_capacity: bool = True, use_priority: bool = True) -> dict:
    """
    FJSP改进遗传算法: 双层编码(MS+OS), POX交叉, 自适应变异, 精英保留。
    """
    all_tasks = _expand_all_tasks(orders)
    N = len(all_tasks)
    M = len(agv_positions)
    weights = {"w_makespan": 1000000.0, "w_tardiness": 1.0, "w_imbalance": 0.0001,
               "w_distance": 0.00001, "w_capacity_pen": 100.0}

    # 贪心基线
    _, greedy_sim = greedy_fjsp(orders, agv_positions, use_capacity, use_priority)
    greedy_ms_val = greedy_sim["makespan"]

    # 种群初始化: (ms, os, fitness)
    population = []
    # 种子0: 贪心解
    greedy_ms_vec = greedy_sim["ms_vec"]
    greedy_os_vec = greedy_sim["os_vec"]
    population.append((list(greedy_ms_vec), list(greedy_os_vec), 0))
    # 种子1+: 贪心解的扰动变体
    for i in range(min(10, pop_size // 4)):
        ms_var = _ms_replace_mutation(greedy_ms_vec, M, 0.15)
        os_var = _os_swap_mutation(greedy_os_vec, orders)
        sim = simulate_fjsp(ms_var, os_var, orders, agv_positions, use_capacity, use_priority)
        population.append((ms_var, os_var, fitness(sim, weights)))
    # 剩余: 随机
    for i in range(pop_size - len(population)):
        ms_rand = [random.randint(0, M - 1) for _ in range(N)]
        os_rand = _gen_random_os(orders)
        sim = simulate_fjsp(ms_rand, os_rand, orders, agv_positions, use_capacity, use_priority)
        population.append((ms_rand, os_rand, fitness(sim, weights)))

    # 评估种子0
    sim0 = simulate_fjsp(population[0][0], population[0][1], orders, agv_positions, use_capacity, use_priority)
    population[0] = (population[0][0], population[0][1], fitness(sim0, weights))

    # 精英数
    E = max(2, pop_size // 10)
    best_individual = min(population, key=lambda x: x[2])
    best_sim = simulate_fjsp(best_individual[0], best_individual[1], orders, agv_positions, use_capacity, use_priority)
    best_makespan = best_sim["makespan"]

    convergence = [round(greedy_ms_val, 1)]
    no_improve = 0
    mut_rate = 0.15

    for gen in range(generations):
        population.sort(key=lambda x: x[2])
        elites = population[:E]

        new_pop = list(elites)
        while len(new_pop) < pop_size:
            # 锦标赛选择
            t1 = random.sample(population, min(3, len(population)))
            p1 = min(t1, key=lambda x: x[2])
            t2 = random.sample(population, min(3, len(population)))
            p2 = min(t2, key=lambda x: x[2])

            # 交叉
            if random.random() < 0.9:
                c1_os, c2_os = _pox_crossover(p1[1], p2[1], orders)
            else:
                c1_os, c2_os = list(p1[1]), list(p2[1])
            # MS均匀交叉
            c1_ms = [p1[0][i] if random.random() < 0.5 else p2[0][i] for i in range(N)]
            c2_ms = [p2[0][i] if random.random() < 0.5 else p1[0][i] for i in range(N)]

            # 变异
            if random.random() < mut_rate:
                c1_os = _os_swap_mutation(c1_os, orders)
            c1_ms = _ms_replace_mutation(c1_ms, M, mut_rate)
            sim1 = simulate_fjsp(c1_ms, c1_os, orders, agv_positions, use_capacity, use_priority)
            new_pop.append((c1_ms, c1_os, fitness(sim1, weights)))

            if len(new_pop) < pop_size:
                if random.random() < mut_rate:
                    c2_os = _os_swap_mutation(c2_os, orders)
                c2_ms = _ms_replace_mutation(c2_ms, M, mut_rate)
                sim2 = simulate_fjsp(c2_ms, c2_os, orders, agv_positions, use_capacity, use_priority)
                new_pop.append((c2_ms, c2_os, fitness(sim2, weights)))

        population = new_pop
        population.sort(key=lambda x: x[2])

        if population[0][2] < best_individual[2] and best_individual[2][0] - population[0][2][0] > 0.01:
            best_individual = population[0]
            best_sim = simulate_fjsp(best_individual[0], best_individual[1], orders, agv_positions, use_capacity, use_priority)
            best_makespan = best_sim["makespan"]
            no_improve = 0
            mut_rate = 0.15
        else:
            no_improve += 1
            if no_improve >= 10:
                mut_rate = min(0.45, mut_rate * 3)
                no_improve = 0

        convergence.append(round(best_makespan, 1))

    best_sim = simulate_fjsp(best_individual[0], best_individual[1], orders, agv_positions, use_capacity, use_priority)
    return {
        "makespan": best_sim["makespan"],
        "tardiness": best_sim["tardiness"],
        "load_imbalance": best_sim["load_imbalance"],
        "total_distance": best_sim["total_distance"],
        "capacity_violations": best_sim["capacity_violations"],
        "fitness": round(fitness_scalar(best_sim, weights), 2),
        "gantt": best_sim["gantt"],
        "agv_routes": best_sim["agv_routes"],
        "agv_loads": best_sim["agv_loads"],
        "convergence": convergence,
        "mode": "fjsp",
    }


def pso_fjsp(orders: List[dict], agv_positions: List[Tuple[float, float]],
             pop_size: int = 60, generations: int = 120,
             use_capacity: bool = True, use_priority: bool = True) -> dict:
    """
    FJSP粒子群优化: 连续松弛编码。
    MS部分: N维连续向量, argmax解码为AGV分配
    OS部分: N维连续向量, 按值排序得到优先级, 用拓扑排序解码
    """
    all_tasks = _expand_all_tasks(orders)
    N = len(all_tasks)
    M = len(agv_positions)
    weights = {"w_makespan": 1000000.0, "w_tardiness": 1.0, "w_imbalance": 0.0001,
               "w_distance": 0.00001, "w_capacity_pen": 100.0}

    # 贪心基线
    _, greedy_sim = greedy_fjsp(orders, agv_positions, use_capacity, use_priority)
    greedy_ms_val = greedy_sim["makespan"]

    def decode_particle(pos_ms, pos_os):
        """解码粒子位置为(ms, os_vec)"""
        # MS: argmax over M AGVs
        ms = [int(pos_ms[i] * M) % M for i in range(N)]
        ms = [min(m, M - 1) for m in ms]

        # OS: 按优先级拓扑排序
        # pos_os[i] 是任务i的优先级, 按优先级降序处理, 但需满足前序约束
        priorities = [(pos_os[i], i) for i in range(N)]
        priorities.sort(reverse=True)  # 高优先级先处理

        # 构建前序依赖: 每个任务的前序任务global_idx
        task_deps = {}
        for t in all_tasks:
            if t["step"] > 0:
                prev_tasks = [x for x in all_tasks if x["order_id"] == t["order_id"] and x["step"] == t["step"] - 1]
                if prev_tasks:
                    task_deps[t["global_idx"]] = prev_tasks[0]["global_idx"]

        # 拓扑排序: 按优先级处理, 但必须等前序任务已调度
        completed = set()
        os_sequence = []  # 存储global_idx的顺序
        order_step_counter = {}  # order_id -> next step to process

        remaining = set(range(N))
        while remaining:
            # 找出所有前序已完成的任务, 按优先级选最高的
            ready = []
            for gidx in remaining:
                if gidx in task_deps:
                    if task_deps[gidx] in completed:
                        ready.append(gidx)
                else:
                    ready.append(gidx)
            if not ready:
                # 死锁(不应发生), 随便选一个
                ready = list(remaining)

            # 按优先级排序
            ready.sort(key=lambda x: -pos_os[x])
            chosen = ready[0]
            os_sequence.append(chosen)
            completed.add(chosen)
            remaining.remove(chosen)

        # 转换os_sequence为job-reference格式
        os_vec = [all_tasks[gidx]["order_id"] for gidx in os_sequence]
        return ms, os_vec

    # 初始化粒子
    particles = []
    # 种子0: 贪心解
    g_ms = greedy_sim["ms_vec"]
    g_os = greedy_sim["os_vec"]
    g_sim = simulate_fjsp(g_ms, g_os, orders, agv_positions, use_capacity, use_priority)
    g_fit = fitness(g_sim, weights)
    # 转贪心ms为连续位置
    seed_pos_ms = [float(m) / M + 0.5 / M for m in g_ms]
    seed_pos_os = [float(N - i) for i in range(N)]  # 贪心顺序的优先级
    particles.append({
        'pos_ms': seed_pos_ms, 'pos_os': seed_pos_os,
        'vel_ms': [0.0] * N, 'vel_os': [0.0] * N,
        'pbest_ms': list(seed_pos_ms), 'pbest_os': list(seed_pos_os),
        'pbest_fit': g_fit,
    })

    # 随机粒子
    for i in range(1, pop_size):
        pms = [random.random() for _ in range(N)]
        pos = [random.random() for _ in range(N)]
        ms, os_vec = decode_particle(pms, pos)
        sim = simulate_fjsp(ms, os_vec, orders, agv_positions, use_capacity, use_priority)
        fit = fitness(sim, weights)
        particles.append({
            'pos_ms': pms, 'pos_os': pos,
            'vel_ms': [0.0] * N, 'vel_os': [0.0] * N,
            'pbest_ms': list(pms), 'pbest_os': list(pos),
            'pbest_fit': fit,
        })

    gbest = min(particles, key=lambda p: p['pbest_fit'])
    gbest_ms_pos = list(gbest['pbest_ms'])
    gbest_os_pos = list(gbest['pbest_os'])
    gbest_fit = gbest['pbest_fit']

    w_start, w_end = 0.9, 0.3
    c1, c2 = 1.8, 1.8

    convergence = [round(greedy_ms_val, 1)]

    for gen in range(generations):
        w = w_start - (w_start - w_end) * gen / generations
        for p in particles:
            for i in range(N):
                r1, r2 = random.random(), random.random()
                p['vel_ms'][i] = w * p['vel_ms'][i] + c1 * r1 * (p['pbest_ms'][i] - p['pos_ms'][i]) + c2 * r2 * (gbest_ms_pos[i] - p['pos_ms'][i])
                p['vel_os'][i] = w * p['vel_os'][i] + c1 * r1 * (p['pbest_os'][i] - p['pos_os'][i]) + c2 * r2 * (gbest_os_pos[i] - p['pos_os'][i])
                p['pos_ms'][i] = max(0, min(0.999, p['pos_ms'][i] + p['vel_ms'][i]))
                p['pos_os'][i] = p['pos_os'][i] + p['vel_os'][i]

            ms, os_vec = decode_particle(p['pos_ms'], p['pos_os'])
            sim = simulate_fjsp(ms, os_vec, orders, agv_positions, use_capacity, use_priority)
            fit = fitness(sim, weights)

            if fit < p['pbest_fit']:
                p['pbest_fit'] = fit
                p['pbest_ms'] = list(p['pos_ms'])
                p['pbest_os'] = list(p['pos_os'])

            if fit < gbest_fit:
                gbest_fit = fit
                gbest_ms_pos = list(p['pos_ms'])
                gbest_os_pos = list(p['pos_os'])

        # 高斯扰动(每5代)
        if (gen + 1) % 5 == 0:
            for p in particles:
                if p['pbest_fit'] > gbest_fit:  # 非全局最优
                    for i in range(N):
                        p['pos_ms'][i] = max(0, min(0.999, p['pos_ms'][i] + random.gauss(0, 0.1)))
                        p['pos_os'][i] += random.gauss(0, 0.1)

        # 记录收敛
        ms, os_vec = decode_particle(gbest_ms_pos, gbest_os_pos)
        sim = simulate_fjsp(ms, os_vec, orders, agv_positions, use_capacity, use_priority)
        convergence.append(round(sim["makespan"], 1))

    ms, os_vec = decode_particle(gbest_ms_pos, gbest_os_pos)
    best_sim = simulate_fjsp(ms, os_vec, orders, agv_positions, use_capacity, use_priority)
    return {
        "makespan": best_sim["makespan"],
        "tardiness": best_sim["tardiness"],
        "load_imbalance": best_sim["load_imbalance"],
        "total_distance": best_sim["total_distance"],
        "capacity_violations": best_sim["capacity_violations"],
        "fitness": round(fitness_scalar(best_sim, weights), 2),
        "gantt": best_sim["gantt"],
        "agv_routes": best_sim["agv_routes"],
        "agv_loads": best_sim["agv_loads"],
        "convergence": convergence,
        "mode": "fjsp",
    }


# ==================== API 端点 ====================

@router.post("/optimize")
async def run_optimization(req: ScheduleRequest):
    """
    运行多AGV调度优化。

    参数:
    - scale: 场景规模 "small"(5订单/3AGV) | "medium"(20/5) | "large"(50/10)
    - algorithm: "iga" | "pso" | "both" | "greedy"
    - population_size: 种群大小 (默认60)
    - generations: 迭代代数 (默认120)
    - use_capacity: 启用AGV容量约束 (默认true)
    - use_priority: 启用优先级与交货期 (默认true)

    返回各算法的 makespan、超时惩罚、负载均衡度、甘特图、收敛曲线等。
    """
    # 确定 AGV 数量和规模订单总数
    scale_agv = {"small": 3, "medium": 5, "large": 10}
    scale_total = {"small": 5, "medium": 20, "large": 50}
    if req.scale == "custom" and req.custom_agvs:
        num_agvs = min(req.custom_agvs, 20)  # 上限20台
    else:
        num_agvs = scale_agv.get(req.scale, 5)
    # 自定义规模时总数由用户指定，否则用预设值
    scale_order_total = (min(req.custom_orders, 200) if req.custom_orders else scale_total.get(req.scale, 20))

    # 生成订单：自定义构成优先，其次自定义规模，最后按预设规模随机生成
    if req.order_mode == "custom" and req.product_counts:
        orders, num_agvs = generate_custom_scenario(req.product_counts, num_agvs,
                                                    req.use_priority, total_orders=scale_order_total)
    elif req.scale == "custom" and req.custom_orders:
        K = req.custom_orders
        orders = [_build_order(random.choice(PRODUCTS), i, req.use_priority) for i in range(K)]
    else:
        orders, num_agvs = generate_scenario(req.scale, req.use_priority)
    agv_positions = _get_agv_positions(num_agvs)

    uc = req.use_capacity
    up = req.use_priority
    mode = req.mode  # "one_order" or "fjsp"

    # 汇总场景信息
    product_counts = {}
    for o in orders:
        pn = o["product_name"]
        product_counts[pn] = product_counts.get(pn, 0) + 1

    result = {
        "config": {
            "scale": req.scale,
            "num_orders": len(orders),
            "num_agvs": num_agvs,
            "grid_width": GRID_W,
            "grid_height": GRID_H,
            "agv_speed": AGV_SPEED,
            "agv_capacity": AGV_CAPACITY if uc else None,
            "use_capacity": uc,
            "use_priority": up,
            "mode": mode,
            "stations": {
                "raw_materials": RAW_MATERIAL_WAREHOUSES,
                "processing_areas": PROCESSING_AREAS,
                "storage_areas": STORAGE_AREAS,
                "charging_station": CHARGING_STATION,
            },
            "products_defined": [{"name": p["name"], "route": "→".join(p["process_route"])} for p in PRODUCTS],
            "product_distribution": product_counts,
            "agv_colors": _get_agv_colors(num_agvs),
            "orders": orders,
        }
    }

    # 贪心基线
    if req.algorithm in ("greedy", "both"):
        if mode == "fjsp":
            _, greedy_result = greedy_fjsp(orders, agv_positions, uc, up)
        else:
            _, greedy_result = greedy_schedule(orders, agv_positions, uc, up)
        result["greedy"] = {
            "makespan": greedy_result["makespan"],
            "tardiness": greedy_result["tardiness"],
            "load_imbalance": greedy_result["load_imbalance"],
            "total_distance": greedy_result["total_distance"],
            "capacity_violations": greedy_result["capacity_violations"],
            "fitness": round(fitness_scalar(greedy_result), 2),
            "gantt": greedy_result["gantt"],
            "agv_routes": greedy_result["agv_routes"],
            "agv_loads": greedy_result["agv_loads"],
        }
        result["greedy"]["mode"] = mode

    # IGA
    if req.algorithm in ("iga", "both"):
        if mode == "fjsp":
            result["iga"] = iga_fjsp(orders, agv_positions,
                                     req.population_size, req.generations,
                                     uc, up)
        else:
            result["iga"] = iga_optimize(orders, agv_positions,
                                         req.population_size, req.generations,
                                         uc, up)
        result["iga"]["mode"] = mode

    # PSO
    if req.algorithm in ("pso", "both"):
        if mode == "fjsp":
            result["pso"] = pso_fjsp(orders, agv_positions,
                                     req.population_size, req.generations,
                                     uc, up)
        else:
            result["pso"] = pso_optimize(orders, agv_positions,
                                         req.population_size, req.generations,
                                         uc, up)
        result["pso"]["mode"] = mode

    # 对比汇总
    if req.algorithm == "both":
        comp = {}
        for alg_name in ["greedy", "iga", "pso"]:
            if alg_name in result:
                comp[f"{alg_name}_makespan"] = result[alg_name].get("makespan", 0)
                comp[f"{alg_name}_tardiness"] = result[alg_name].get("tardiness", 0)
                comp[f"{alg_name}_fitness"] = result[alg_name].get("fitness", 0)
                comp[f"{alg_name}_capacity_violations"] = result[alg_name].get("capacity_violations", 0)

        baseline_fit = comp.get("greedy_fitness", comp.get("iga_fitness", 1))
        if baseline_fit > 0:
            comp["iga_vs_greedy_pct"] = round(
                (comp.get("greedy_fitness", 0) - comp.get("iga_fitness", 0)) / baseline_fit * 100, 1
            )
            comp["pso_vs_greedy_pct"] = round(
                (comp.get("greedy_fitness", 0) - comp.get("pso_fitness", 0)) / baseline_fit * 100, 1
            )

        if comp.get("greedy_makespan", 0) > 0:
            comp["iga_makespan_improve_pct"] = round(
                (comp["greedy_makespan"] - comp.get("iga_makespan", 0)) / comp["greedy_makespan"] * 100, 1
            )
            comp["pso_makespan_improve_pct"] = round(
                (comp["greedy_makespan"] - comp.get("pso_makespan", 0)) / comp["greedy_makespan"] * 100, 1
            )

        result["comparison"] = comp

    return result


@router.get("/config")
async def get_config():
    """获取车间默认配置"""
    return {
        "grid_width": GRID_W,
        "grid_height": GRID_H,
        "agv_speed": AGV_SPEED,
        "agv_capacity": AGV_CAPACITY,
        "raw_material_warehouses": RAW_MATERIAL_WAREHOUSES,
        "processing_areas": PROCESSING_AREAS,
        "storage_areas": STORAGE_AREAS,
        "charging_station": CHARGING_STATION,
        "products": PRODUCTS,
        "processing_times": PROCESSING_TIMES,
        "default_agv_positions": DEFAULT_AGV_POSITIONS,
        "agv_colors": AGV_COLORS,
        "scales": {
            "small":  {"num_orders": 5,  "num_agvs": 3,  "description": "小规模验证"},
            "medium": {"num_orders": 20, "num_agvs": 5,  "description": "中规模典型"},
            "large":  {"num_orders": 50, "num_agvs": 10, "description": "大规模压力测试"},
        },
    }
