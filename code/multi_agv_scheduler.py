"""
Multi-AGV Scheduling Optimization Module
融合方案1与方案2优点：IGA (改进遗传算法) + PSO (粒子群优化) + 贪心基线
纯 Python 实现，零外部依赖，适配 Web 可视化展示
"""
from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import List, Dict, Optional, Tuple
import random
import math
import json

router = APIRouter()

# ===================== 数据模型 =====================

class ScheduleRequest(BaseModel):
    num_orders: int = 30
    num_agvs: int = 5
    algorithm: str = "both"       # "iga" | "pso" | "both" | "greedy"
    population_size: int = 60
    generations: int = 120

# ===================== 车间配置 =====================

GRID_W, GRID_H = 20, 15          # 车间尺寸 (米)
AGV_SPEED = 1.0                   # AGV 速度 (m/s)

PICKUP_STATIONS = [
    {"id": 0, "name": "取料站A", "x": 2,  "y": 2},
    {"id": 1, "name": "取料站B", "x": 18, "y": 2},
    {"id": 2, "name": "取料站C", "x": 2,  "y": 13},
    {"id": 3, "name": "取料站D", "x": 18, "y": 13},
]
DELIVERY_STATIONS = [
    {"id": 4, "name": "卸料站A", "x": 10, "y": 2},
    {"id": 5, "name": "卸料站B", "x": 2,  "y": 7},
    {"id": 6, "name": "卸料站C", "x": 18, "y": 7},
    {"id": 7, "name": "卸料站D", "x": 10, "y": 13},
    {"id": 8, "name": "卸料站E", "x": 10, "y": 7},
]
ALL_STATIONS = PICKUP_STATIONS + DELIVERY_STATIONS

DEFAULT_AGV_POSITIONS = [(8,6), (10,6), (12,6), (9,8), (11,8)]

AGV_COLORS = [
    "#e74c3c", "#3498db", "#2ecc71", "#f39c12", "#9b59b6",
    "#1abc9c", "#e67e22", "#2980b9", "#c0392b", "#16a085",
]

# ===================== 工具函数 =====================

def manhattan(a: Tuple[float,float], b: Tuple[float,float]) -> float:
    return abs(a[0]-b[0]) + abs(a[1]-b[1])

def generate_orders(K: int) -> List[dict]:
    """随机生成 K 个订单，每个订单有取料站和卸料站"""
    orders = []
    for i in range(K):
        p = random.choice(PICKUP_STATIONS)
        d = random.choice(DELIVERY_STATIONS)
        orders.append({
            "id": i,
            "pickup_id": p["id"],
            "pickup_name": p["name"],
            "pickup_x": p["x"], "pickup_y": p["y"],
            "delivery_id": d["id"],
            "delivery_name": d["name"],
            "delivery_x": d["x"], "delivery_y": d["y"],
        })
    return orders


# ===================== 调度仿真引擎 =====================

def simulate(assignment: List[int], orders: List[dict], agv_positions: List[Tuple[float,float]]) -> dict:
    """
    给定订单→AGV分配，计算每个AGV的执行时间线，返回 makespan 和甘特数据。
    assignment[i] = AGV编号 (0 ~ M-1)
    """
    M = max(assignment) + 1 if assignment else 1
    agv_time = [0.0] * M
    agv_pos = [list(p) for p in agv_positions]
    gantt = []
    agv_routes = {i: [] for i in range(M)}

    for agv_id in range(M):
        order_indices = [i for i, a in enumerate(assignment) if a == agv_id]
        for oi in order_indices:
            o = orders[oi]
            px, py = o["pickup_x"], o["pickup_y"]
            dx, dy = o["delivery_x"], o["delivery_y"]
            cx, cy = agv_pos[agv_id]

            empty_dist = manhattan((cx,cy), (px,py))
            loaded_dist = manhattan((px,py), (dx,dy))
            empty_time = empty_dist / AGV_SPEED
            loaded_time = loaded_dist / AGV_SPEED

            t_start = agv_time[agv_id]
            t_pickup = t_start + empty_time
            t_end = t_pickup + loaded_time

            gantt.append({
                "agv_id": agv_id,
                "order_id": oi,
                "start_time": round(t_start, 2),
                "end_time": round(t_end, 2),
                "pickup_name": o["pickup_name"],
                "delivery_name": o["delivery_name"],
                "empty_time": round(empty_time, 2),
                "loaded_time": round(loaded_time, 2),
            })
            agv_routes[agv_id].append({
                "order_id": oi,
                "from": [cx, cy],
                "pickup": [px, py],
                "delivery": [dx, dy],
                "start_time": round(t_start, 2),
                "pickup_time": round(t_pickup, 2),
                "end_time": round(t_end, 2),
            })

            agv_time[agv_id] = t_end
            agv_pos[agv_id] = [dx, dy]

    makespan = round(max(agv_time), 2) if any(agv_time) else 0
    total_dist = sum(
        g["empty_time"] + g["loaded_time"] for g in gantt
    )
    return {
        "makespan": makespan,
        "total_distance": round(total_dist, 2),
        "gantt": gantt,
        "agv_routes": agv_routes,
        "agv_final_times": [round(t, 2) for t in agv_time],
    }


# ===================== 贪心基线 =====================

def greedy_schedule(orders: List[dict], agv_positions: List[Tuple[float,float]]) -> Tuple[List[int], dict]:
    """每次将新订单分配给能最早完成的AGV"""
    M = len(agv_positions)
    assignment = []
    agv_time = [0.0] * M
    agv_pos = [list(p) for p in agv_positions]

    for o in orders:
        best_agv, best_end = -1, float("inf")
        px, py = o["pickup_x"], o["pickup_y"]
        dx, dy = o["delivery_x"], o["delivery_y"]
        for a in range(M):
            empty = manhattan(tuple(agv_pos[a]), (px,py)) / AGV_SPEED
            loaded = manhattan((px,py), (dx,dy)) / AGV_SPEED
            finish = agv_time[a] + empty + loaded
            if finish < best_end:
                best_end, best_agv = finish, a
        assignment.append(best_agv)
        empty = manhattan(tuple(agv_pos[best_agv]), (px,py)) / AGV_SPEED
        loaded = manhattan((px,py), (dx,dy)) / AGV_SPEED
        agv_time[best_agv] += empty + loaded
        agv_pos[best_agv] = [dx, dy]

    result = simulate(assignment, orders, agv_positions)
    return assignment, result


# ===================== IGA: 改进遗传算法 =====================

def iga_optimize(orders: List[dict], agv_positions: List[Tuple[float,float]],
                 pop_size: int, generations: int) -> dict:
    """
    方案1+2融合的改进遗传算法：
    - 整数编码 assignment[i] = AGV_id
    - 轮盘赌选择 + 精英保留
    - 多点交叉 + 自适应变异率
    - 局部搜索：负载均衡算子
    """
    K = len(orders)
    M = len(agv_positions)

    def fitness(assignment):
        r = simulate(assignment, orders, agv_positions)
        return 1.0 / (r["makespan"] + 0.1)

    def repair(assignment):
        """修复算子：确保每台AGV至少分配到一个订单"""
        arr = list(assignment)
        assigned = set(arr)
        for a in range(M):
            if a not in assigned:
                arr[random.randrange(K)] = a
        return arr

    # 初始化种群
    pop = []
    for _ in range(pop_size):
        indiv = [random.randrange(M) for _ in range(K)]
        pop.append(repair(indiv))

    best_indiv = None
    best_makespan = float("inf")
    convergence = []

    for gen in range(generations):
        # 适应度计算
        fits = [fitness(ind) for ind in pop]
        for i, ind in enumerate(pop):
            r = simulate(ind, orders, agv_positions)
            if r["makespan"] < best_makespan:
                best_makespan = r["makespan"]
                best_indiv = list(ind)
        convergence.append(best_makespan)

        # 精英保留 (top 5)
        ranked = sorted(zip(fits, pop), key=lambda x: -x[0])
        elite = [list(ind) for _, ind in ranked[:5]]

        # 动态参数 (方案2: p_c 0.9→0.6, p_m 0.01→0.1)
        p_c = 0.9 - 0.3 * (gen / generations)
        p_m = 0.01 + 0.09 * (gen / generations)

        # 轮盘赌选择
        total_fit = sum(fits)
        probs = [f / total_fit for f in fits]

        new_pop = list(elite)
        while len(new_pop) < pop_size:
            # 选择父代
            p1 = pop[_roulette(probs)]
            p2 = pop[_roulette(probs)]

            # 两点交叉
            if random.random() < p_c:
                a, b = sorted(random.sample(range(K), 2))
                c1 = p1[:a] + p2[a:b] + p1[b:]
                c2 = p2[:a] + p1[a:b] + p2[b:]
            else:
                c1, c2 = list(p1), list(p2)

            # 变异
            for c in (c1, c2):
                if random.random() < p_m:
                    c[random.randrange(K)] = random.randrange(M)

            new_pop.append(repair(c1))
            if len(new_pop) < pop_size:
                new_pop.append(repair(c2))

        pop = new_pop[:pop_size]

        # 局部搜索：每5代对精英做负载均衡 (方案2)
        if gen % 5 == 0 and gen > 0:
            for e in elite:
                loads = [e.count(a) for a in range(M)]
                if max(loads) - min(loads) > K // M:
                    max_agv = loads.index(max(loads))
                    min_agv = loads.index(min(loads))
                    for j in range(K-1, -1, -1):
                        if e[j] == max_agv:
                            e[j] = min_agv
                            break

    final = simulate(best_indiv, orders, agv_positions)
    return {
        "makespan": final["makespan"],
        "total_distance": final["total_distance"],
        "assignment": best_indiv,
        "gantt": final["gantt"],
        "agv_routes": final["agv_routes"],
        "agv_final_times": final["agv_final_times"],
        "convergence": convergence,
    }

def _roulette(probs: List[float]) -> int:
    r = random.random()
    acc = 0.0
    for i, p in enumerate(probs):
        acc += p
        if r <= acc:
            return i
    return len(probs) - 1


# ===================== PSO: 改进粒子群算法 =====================

def pso_optimize(orders: List[dict], agv_positions: List[Tuple[float,float]],
                 pop_size: int, generations: int) -> dict:
    """
    方案2的PSO实现：
    - K×M 概率矩阵 + softmax 归一化
    - 环形邻域拓扑
    - 自适应惯性权重 + 变异扰动
    """
    K = len(orders)
    M = len(agv_positions)
    w_start, w_end = 0.9, 0.4
    c1 = c2 = 2.0

    def softmax(arr):
        max_val = max(arr)
        exps = [math.exp(v - max_val) for v in arr]
        total = sum(exps)
        return [e / total for e in exps]

    def decode(prob_matrix):
        """概率矩阵 → 离散分配"""
        assignment = []
        for i in range(K):
            probs = prob_matrix[i]
            assignment.append(_roulette(probs))
        # 修复：确保每台AGV至少一个任务
        assigned = set(assignment)
        for a in range(M):
            if a not in assigned:
                assignment[random.randrange(K)] = a
        return assignment

    def evaluate(assignment):
        r = simulate(assignment, orders, agv_positions)
        return r["makespan"]

    # 初始化粒子
    particles_x = []   # probability matrices
    particles_v = []   # velocity matrices
    particles_best_x = []
    particles_best_score = []

    for _ in range(pop_size):
        mat = []
        vel = []
        for i in range(K):
            raw = [random.random() for _ in range(M)]
            mat.append(softmax(raw))
            vel.append([random.uniform(-0.1, 0.1) for _ in range(M)])
        particles_x.append(mat)
        particles_v.append(vel)
        particles_best_x.append([list(row) for row in mat])
        particles_best_score.append(float("inf"))

    global_best_x = [[1.0/M]*M for _ in range(K)]
    global_best_score = float("inf")
    convergence = []

    for gen in range(generations):
        w = w_start - (w_start - w_end) * (gen / generations)

        for p_idx in range(pop_size):
            assign = decode(particles_x[p_idx])
            score = evaluate(assign)

            if score < particles_best_score[p_idx]:
                particles_best_score[p_idx] = score
                particles_best_x[p_idx] = [list(row) for row in particles_x[p_idx]]

            if score < global_best_score:
                global_best_score = score
                global_best_x = [list(row) for row in particles_x[p_idx]]

        convergence.append(global_best_score)

        # 更新速度与位置
        for p_idx in range(pop_size):
            # 环形邻域：左右各2个邻居 (方案2)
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

            # softmax 归一化
            for i in range(K):
                particles_x[p_idx][i] = softmax(particles_x[p_idx][i])

        # 每10代施加高斯扰动 (方案2)
        if gen % 10 == 0 and gen > 0:
            for p_idx in range(pop_size):
                if particles_best_score[p_idx] == global_best_score:
                    continue  # 不扰动全局最优
                for i in range(K):
                    for k in range(M):
                        particles_x[p_idx][i][k] += random.gauss(0, 0.05)
                    particles_x[p_idx][i] = softmax(particles_x[p_idx][i])

    best_assign = decode(global_best_x)
    final = simulate(best_assign, orders, agv_positions)
    return {
        "makespan": final["makespan"],
        "total_distance": final["total_distance"],
        "assignment": best_assign,
        "gantt": final["gantt"],
        "agv_routes": final["agv_routes"],
        "agv_final_times": final["agv_final_times"],
        "convergence": convergence,
    }


# ===================== API 端点 =====================

@router.post("/optimize")
async def run_optimization(req: ScheduleRequest):
    """
    运行多AGV调度优化，返回各算法的 makespan、甘特图数据、收敛曲线等。
    """
    orders = generate_orders(req.num_orders)
    agv_positions = DEFAULT_AGV_POSITIONS[:req.num_agvs]

    result = {
        "config": {
            "num_orders": req.num_orders,
            "num_agvs": req.num_agvs,
            "grid_width": GRID_W,
            "grid_height": GRID_H,
            "agv_speed": AGV_SPEED,
            "stations": {
                "pickup": PICKUP_STATIONS,
                "delivery": DELIVERY_STATIONS,
            },
            "agv_colors": AGV_COLORS[:req.num_agvs],
            "orders": orders,
        }
    }

    # 贪心基线
    if req.algorithm in ("greedy", "both"):
        _, greedy_result = greedy_schedule(orders, agv_positions)
        result["greedy"] = {
            "makespan": greedy_result["makespan"],
            "total_distance": greedy_result["total_distance"],
            "gantt": greedy_result["gantt"],
            "agv_routes": greedy_result["agv_routes"],
        }

    # IGA
    if req.algorithm in ("iga", "both"):
        result["iga"] = iga_optimize(orders, agv_positions,
                                     req.population_size, req.generations)

    # PSO
    if req.algorithm in ("pso", "both"):
        result["pso"] = pso_optimize(orders, agv_positions,
                                     req.population_size, req.generations)

    # 对比汇总
    if req.algorithm == "both":
        ms = {
            "greedy": result.get("greedy", {}).get("makespan", 0),
            "iga": result.get("iga", {}).get("makespan", 0),
            "pso": result.get("pso", {}).get("makespan", 0),
        }
        baseline = ms["greedy"] or ms["iga"]
        result["comparison"] = {
            "greedy_makespan": ms["greedy"],
            "iga_makespan": ms["iga"],
            "pso_makespan": ms["pso"],
            "iga_vs_greedy": round((ms["greedy"] - ms["iga"]) / ms["greedy"] * 100, 1) if ms["greedy"] else 0,
            "pso_vs_greedy": round((ms["greedy"] - ms["pso"]) / ms["greedy"] * 100, 1) if ms["greedy"] else 0,
        }

    return result


@router.get("/config")
async def get_config():
    """获取车间默认配置"""
    return {
        "grid_width": GRID_W,
        "grid_height": GRID_H,
        "agv_speed": AGV_SPEED,
        "pickup_stations": PICKUP_STATIONS,
        "delivery_stations": DELIVERY_STATIONS,
        "default_agv_positions": DEFAULT_AGV_POSITIONS,
        "agv_colors": AGV_COLORS,
    }
