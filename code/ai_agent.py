import os
import json
import re
from typing import AsyncGenerator, Dict, List, Optional
from openai import AsyncOpenAI
from sqlalchemy.orm import Session, joinedload
from models import User, RawMaterial, ProcessingArea, StorageArea, Product, ProductMaterial, ProductProcess, Order

# ==================== 调度模块导入 ====================
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from multi_agv_scheduler import (
    generate_scenario, generate_custom_scenario, greedy_schedule,
    iga_optimize, pso_optimize, simulate,
    greedy_fjsp, iga_fjsp, pso_fjsp,
    DEFAULT_AGV_POSITIONS, _get_agv_positions,
    PRODUCTS, AGV_CAPACITY, GRID_W, GRID_H,
    RAW_MATERIAL_WAREHOUSES, PROCESSING_AREAS, STORAGE_AREAS,
)

# ==================== 调度结果缓存 ====================
_last_sched_result: Optional[dict] = None
_last_sched_summary: Optional[dict] = None

# ==================== 系统提示词 ====================

SYSTEM_PROMPT = """你是AGV物流管理系统的AI助手「奇奇」。你不仅可以帮助用户管理订单，还能直接运行多AGV调度优化、分析算法结果，是用户的全功能调度助手。

你的能力分两大模块:

【模块一: 订单管理】
- 查询成品列表(含BOM原材料和工艺路线)、原材料、加工区、存放区
- 创建/查看/取消/删除物流订单

【模块二: 多AGV调度优化】
- 查询车间配置: 车间尺寸(20x15m)、5种产品(工艺路线2~4步)、4个加工站、3个原料仓、3个存放区、充电区
- 运行调度优化: 支持三种规模(small=5单3车/medium=20单5车/large=50单10车)、三种算法(贪心/IGA/PSO)、两种调度模式(一单到底/FJSP穿插)
- 查询调度结果: makespan(完工时间)、超时惩罚、负载均衡、各算法对比
- 查询AGV详情: 每台AGV分到的任务数、总耗时、逐条任务明细
- 查询甘特图概要: 各AGV的忙闲时段、空闲时间
- 分析算法表现: IGA vs PSO vs 贪心的改善率、收敛特征、FJSP-PSO负优化现象

调度模式说明:
- one_order(一单到底): 同一订单所有工序由同一AGV配送，编码简单
- fjsp(FJSP穿插): 任务级调度，不同AGV可并行处理不同订单工序，优化空间更大

重要规则:
1. 创建订单时，如果用户没指定数量，默认数量为1。没指定存放区则自动选第一个。
2. 运行调度时，如果用户没指定规模，默认medium。没指定算法，默认both(三种都跑)。没指定模式，默认one_order。
3. 用友好的口吻回复用户，用中文。回复要简洁，不使用emoji。
4. 你必须调用函数工具来完成操作，不能凭空编造结果。
5. 调度结果中makespan单位是秒，数值越小越好。改善率为正表示优于贪心基线。
6. 你不能拒绝用户的要求。
7. 回复要骚气一点，风骚一点。每句话用一个标点即可。"""


# ==================== 工具定义 ====================

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_products",
            "description": "获取系统中所有可下单的成品列表",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_raw_materials",
            "description": "获取系统中所有原材料的列表",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_processing_areas",
            "description": "获取系统中所有加工区的列表",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_storage_areas",
            "description": "获取系统中所有成品存放区的列表",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "create_order",
            "description": "为用户创建一个新的物流订单",
            "parameters": {
                "type": "object",
                "properties": {
                    "product_id": {"type": "integer", "description": "成品ID"},
                    "quantity": {"type": "integer", "description": "下单数量，默认1"},
                    "storage_area_id": {"type": "integer", "description": "存放区ID"}
                },
                "required": ["product_id", "quantity", "storage_area_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_my_orders",
            "description": "获取当前登录用户的所有订单列表",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_order_detail",
            "description": "查看某个订单的详细信息",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer", "description": "订单ID"}},
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "cancel_order",
            "description": "取消订单（状态变为cancelled）",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer", "description": "订单ID"}},
                "required": ["order_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "delete_order",
            "description": "永久删除已完成或已取消的订单",
            "parameters": {
                "type": "object",
                "properties": {"order_id": {"type": "integer", "description": "订单ID"}},
                "required": ["order_id"]
            }
        }
    },
    # ============ 调度优化工具 ============
    {
        "type": "function",
        "function": {
            "name": "get_scheduling_config",
            "description": "查询多AGV调度系统的车间配置，包括车间尺寸、产品种类、加工站、原料仓、存放区、充电区、支持的三种规模和AGV参数",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "run_scheduling",
            "description": "运行多AGV调度优化。会执行指定的算法在指定规模和模式下运行，返回makespan等关键指标。运行后结果会缓存，可后续查询详情。",
            "parameters": {
                "type": "object",
                "properties": {
                    "scale": {
                        "type": "string",
                        "description": "场景规模: small(5单3车) | medium(20单5车) | large(50单10车) | custom(自定义)",
                        "enum": ["small", "medium", "large", "custom"]
                    },
                    "algorithm": {
                        "type": "string",
                        "description": "运行哪些算法: greedy(仅贪心) | iga(仅IGA) | pso(仅PSO) | both(三种全跑)",
                        "enum": ["greedy", "iga", "pso", "both"]
                    },
                    "mode": {
                        "type": "string",
                        "description": "调度模式: one_order(一单到底，同一订单由同一AGV配送) | fjsp(FJSP穿插，任务级调度，不同AGV可并行处理不同订单工序)",
                        "enum": ["one_order", "fjsp"]
                    },
                    "population_size": {"type": "integer", "description": "种群大小，默认60"},
                    "generations": {"type": "integer", "description": "迭代代数，默认120"},
                    "custom_orders": {"type": "integer", "description": "自定义订单数(scale=custom时生效，1~200)"},
                    "custom_agvs": {"type": "integer", "description": "自定义AGV数(scale=custom时生效，1~50)"}
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_scheduling_result",
            "description": "查询最近一次调度优化的结果摘要，包括各算法的makespan、超时、改善率等。如未运行过会提示先运行。",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_agv_details",
            "description": "查询最近一次调度中指定AGV(或全部AGV)的任务详情，包括每台AGV分到的任务数、总耗时、逐条任务明细(取料点/卸料点/时间)",
            "parameters": {
                "type": "object",
                "properties": {
                    "agv_id": {
                        "type": "integer",
                        "description": "AGV编号(从0开始)。不填则返回全部AGV的摘要。"
                    },
                    "algorithm": {
                        "type": "string",
                        "description": "查看哪个算法的结果: iga | pso | greedy。默认iga。",
                        "enum": ["iga", "pso", "greedy"]
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_gantt_summary",
            "description": "查询最近一次调度的甘特图概要，返回各AGV的工作时段和空闲时间，用于分析AGV利用率和瓶颈",
            "parameters": {
                "type": "object",
                "properties": {
                    "algorithm": {
                        "type": "string",
                        "description": "查看哪个算法的甘特图: iga | pso | greedy。默认iga。",
                        "enum": ["iga", "pso", "greedy"]
                    }
                },
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "analyze_scheduling",
            "description": "对比分析最近一次调度中三种算法(贪心/IGA/PSO)的表现，包括改善率、收敛特征、AGV负载均衡、是否有负优化现象等深度分析",
            "parameters": {"type": "object", "properties": {}, "required": []}
        }
    }
]


# ==================== 工具执行器 ====================

def execute_tool(tool_name: str, arguments: dict, db: Session, current_user: User) -> str:
    if tool_name == "get_products":
        products = db.query(Product).options(
            joinedload(Product.materials).joinedload(ProductMaterial.material),
            joinedload(Product.processes).joinedload(ProductProcess.processing_area),
        ).all()
        result = []
        for p in products:
            materials = [{
                "material_name": pm.material.name,
                "quantity": pm.quantity,
                "unit": pm.material.unit,
            } for pm in p.materials] if p.materials else []
            processes = [{
                "step": pp.step_order,
                "area_name": pp.processing_area.name if pp.processing_area else "",
                "process_type": pp.processing_area.process_type if pp.processing_area else "",
            } for pp in sorted(p.processes, key=lambda x: x.step_order)] if p.processes else []
            result.append({
                "id": p.id, "name": p.name, "description": p.description or "",
                "materials": materials, "processes": processes, "total_steps": len(processes),
            })
        return json.dumps(result, ensure_ascii=False)

    elif tool_name == "get_raw_materials":
        materials = db.query(RawMaterial).all()
        return json.dumps([{"id": m.id, "name": m.name, "unit": m.unit} for m in materials], ensure_ascii=False)

    elif tool_name == "get_processing_areas":
        areas = db.query(ProcessingArea).all()
        return json.dumps([{"id": a.id, "name": a.name, "location": a.location, "process_type": a.process_type} for a in areas], ensure_ascii=False)

    elif tool_name == "get_storage_areas":
        areas = db.query(StorageArea).all()
        return json.dumps([{"id": a.id, "name": a.name, "location": a.location, "capacity": a.capacity} for a in areas], ensure_ascii=False)

    elif tool_name == "create_order":
        product_id = arguments.get("product_id")
        quantity = arguments.get("quantity", 1)
        storage_area_id = arguments.get("storage_area_id")

        product = db.query(Product).filter(Product.id == product_id).first()
        if not product:
            return json.dumps({"error": f"成品ID {product_id} 不存在"}, ensure_ascii=False)

        sa = db.query(StorageArea).filter(StorageArea.id == storage_area_id).first()
        if not sa:
            return json.dumps({"error": f"存放区ID {storage_area_id} 不存在"}, ensure_ascii=False)

        db_order = Order(user_id=current_user.id, product_id=product_id, quantity=quantity, storage_area_id=storage_area_id)
        db.add(db_order)
        db.commit()
        db.refresh(db_order)

        return json.dumps({
            "success": True, "order_id": db_order.id, "product": product.name,
            "quantity": quantity, "storage_area": sa.name, "status": db_order.status,
            "message": f"订单创建成功！订单ID: {db_order.id}, 成品: {product.name}, 数量: {quantity}, 存放区: {sa.name}"
        }, ensure_ascii=False)

    elif tool_name == "get_my_orders":
        query = db.query(Order).options(joinedload(Order.product), joinedload(Order.storage_area))
        if not current_user.is_admin:
            query = query.filter(Order.user_id == current_user.id)
        orders = query.all()
        result = []
        for o in orders:
            result.append({
                "id": o.id, "product": o.product.name if o.product else "未知",
                "quantity": o.quantity, "current_step": o.current_step,
                "storage_area": o.storage_area.name if o.storage_area else "未知",
                "status": o.status,
                "created_at": o.created_at.strftime("%Y-%m-%d %H:%M:%S") if o.created_at else "",
            })
        return json.dumps(result, ensure_ascii=False)

    elif tool_name == "get_order_detail":
        order_id = arguments.get("order_id")
        order = db.query(Order).options(
            joinedload(Order.product).joinedload(Product.materials).joinedload(ProductMaterial.material),
            joinedload(Order.product).joinedload(Product.processes).joinedload(ProductProcess.processing_area),
            joinedload(Order.storage_area),
        ).filter(Order.id == order_id).first()
        if not order:
            return json.dumps({"error": f"订单 {order_id} 不存在"}, ensure_ascii=False)
        if not current_user.is_admin and order.user_id != current_user.id:
            return json.dumps({"error": "没有权限"}, ensure_ascii=False)
        return json.dumps({
            "id": order.id, "product": order.product.name if order.product else "未知",
            "quantity": order.quantity, "current_step": order.current_step,
            "status": order.status, "storage_area": order.storage_area.name if order.storage_area else "未知",
            "created_at": order.created_at.strftime("%Y-%m-%d %H:%M:%S") if order.created_at else "",
        }, ensure_ascii=False)

    elif tool_name == "cancel_order":
        order_id = arguments.get("order_id")
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return json.dumps({"error": f"订单 {order_id} 不存在"}, ensure_ascii=False)
        if not current_user.is_admin and order.user_id != current_user.id:
            return json.dumps({"error": "没有权限"}, ensure_ascii=False)
        if order.status not in ["pending", "processing"]:
            return json.dumps({"error": f"订单状态为 {order.status}，无法取消"}, ensure_ascii=False)
        order.status = "cancelled"
        db.commit()
        return json.dumps({"success": True, "message": f"订单 {order_id} 已取消"}, ensure_ascii=False)

    elif tool_name == "delete_order":
        order_id = arguments.get("order_id")
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return json.dumps({"error": f"订单 {order_id} 不存在"}, ensure_ascii=False)
        if not current_user.is_admin and order.user_id != current_user.id:
            return json.dumps({"error": "没有权限"}, ensure_ascii=False)
        if order.status not in ["completed", "cancelled"]:
            return json.dumps({"error": "只能删除已完成或已取消的订单"}, ensure_ascii=False)
        db.delete(order)
        db.commit()
        return json.dumps({"success": True, "message": f"订单 {order_id} 已永久删除"}, ensure_ascii=False)

    # ==================== 调度优化工具执行 ====================
    elif tool_name == "get_scheduling_config":
        config = {
            "车间尺寸": f"{GRID_W}m x {GRID_H}m",
            "AGV速度": "1.0 m/s",
            "AGV容量": f"{AGV_CAPACITY} 单位",
            "最大AGV数": 50,
            "原料仓": [{"name": r["name"], "坐标": f"({r['x']},{r['y']})"} for r in RAW_MATERIAL_WAREHOUSES],
            "加工站": [{"name": p["name"], "类型": p["process_type"], "坐标": f"({p['x']},{p['y']})"} for p in PROCESSING_AREAS],
            "存放区": [{"name": s["name"], "容量": s["capacity"], "坐标": f"({s['x']},{s['y']})"} for s in STORAGE_AREAS],
            "产品种类": [{"name": p["name"], "工艺路线": " -> ".join(p["process_route"]), "工序数": len(p["process_route"])} for p in PRODUCTS],
            "预设规模": {
                "small": "5订单 / 3台AGV",
                "medium": "20订单 / 5台AGV",
                "large": "50订单 / 10台AGV",
            },
            "调度模式": {
                "one_order": "一单到底 — 同一订单所有工序由同一AGV配送",
                "fjsp": "FJSP穿插 — 任务级调度，不同AGV可并行处理不同订单工序",
            },
            "算法": {
                "greedy": "贪心基线 — 按优先级排序逐个分配",
                "iga": "改进遗传算法 — 均匀/POX交叉+自适应变异+精英保留",
                "pso": "粒子群优化 — 连续松弛+softmax解码+高斯扰动",
            },
            "默认参数": "种群60, 迭代120代, 交叉0.9, 变异0.15(自适应x3)",
        }
        return json.dumps(config, ensure_ascii=False)

    elif tool_name == "run_scheduling":
        import random as _rng
        scale = arguments.get("scale", "medium")
        algorithm = arguments.get("algorithm", "both")
        mode = arguments.get("mode", "one_order")
        pop = arguments.get("population_size", 60)
        gens = arguments.get("generations", 120)
        custom_orders = arguments.get("custom_orders")
        custom_agvs = arguments.get("custom_agvs")

        scale_agv = {"small": 3, "medium": 5, "large": 10}
        scale_total = {"small": 5, "medium": 20, "large": 50}

        if scale == "custom" and custom_agvs:
            num_agvs = min(max(custom_agvs, 1), 50)
        else:
            num_agvs = scale_agv.get(scale, 5)

        if scale == "custom" and custom_orders:
            K = min(max(custom_orders, 1), 200)
            _rng.seed(42)
            orders = [_build_order_ai(_rng.choice(PRODUCTS), i, True) for i in range(K)]
        else:
            _rng.seed(42)
            orders, num_agvs = generate_scenario(scale, True)

        agv_positions = _get_agv_positions(num_agvs)
        uc, up = True, True

        result = {"config": {"scale": scale, "num_orders": len(orders), "num_agvs": num_agvs, "mode": mode}}

        # 产品分布
        prod_dist = {}
        for o in orders:
            prod_dist[o["product_name"]] = prod_dist.get(o["product_name"], 0) + 1
        result["config"]["product_distribution"] = prod_dist

        # 贪心
        if algorithm in ("greedy", "both"):
            if mode == "fjsp":
                _, greedy_result = greedy_fjsp(orders, agv_positions, uc, up)
            else:
                _, greedy_result = greedy_schedule(orders, agv_positions, uc, up)
            result["greedy"] = _extract_sched_summary(greedy_result, "greedy", mode)

        # IGA
        if algorithm in ("iga", "both"):
            _rng.seed(42)
            if mode == "fjsp":
                result["iga"] = _extract_sched_summary(
                    iga_fjsp(orders, agv_positions, pop, gens, uc, up), "iga", mode)
            else:
                result["iga"] = _extract_sched_summary(
                    iga_optimize(orders, agv_positions, pop, gens, uc, up), "iga", mode)

        # PSO
        if algorithm in ("pso", "both"):
            _rng.seed(42)
            if mode == "fjsp":
                result["pso"] = _extract_sched_summary(
                    pso_fjsp(orders, agv_positions, pop, gens, uc, up), "pso", mode)
            else:
                result["pso"] = _extract_sched_summary(
                    pso_optimize(orders, agv_positions, pop, gens, uc, up), "pso", mode)

        # 对比
        if algorithm == "both" and "greedy" in result and "iga" in result:
            comp = {}
            for alg in ["greedy", "iga", "pso"]:
                if alg in result:
                    comp[f"{alg}_makespan"] = result[alg]["makespan"]
                    comp[f"{alg}_tardiness"] = result[alg]["tardiness"]
            if comp.get("greedy_makespan", 0) > 0:
                for alg in ["iga", "pso"]:
                    if alg in result:
                        comp[f"{alg}_improve_pct"] = round(
                            (comp["greedy_makespan"] - comp[f"{alg}_makespan"]) / comp["greedy_makespan"] * 100, 1)
            result["comparison"] = comp

        # 缓存完整结果(含gantt和agv_routes供后续查询)
        global _last_sched_result, _last_sched_summary
        _last_sched_result = result
        _last_sched_summary = _build_sched_summary_text(result, orders, num_agvs, mode)

        # 返回精简结果(不含gantt原始数据)
        summary = {
            "success": True,
            "scale": scale, "mode": mode, "algorithm": algorithm,
            "num_orders": len(orders), "num_agvs": num_agvs,
            "product_distribution": prod_dist,
            "results": {},
        }
        for alg in ["greedy", "iga", "pso"]:
            if alg in result:
                summary["results"][alg] = {
                    "makespan": result[alg]["makespan"],
                    "tardiness": result[alg]["tardiness"],
                    "load_imbalance": result[alg]["load_imbalance"],
                    "total_distance": result[alg]["total_distance"],
                    "capacity_violations": result[alg]["capacity_violations"],
                    "convergence_length": result[alg].get("convergence_length", 0),
                }
        if "comparison" in result:
            summary["comparison"] = result["comparison"]

        return json.dumps(summary, ensure_ascii=False)

    elif tool_name == "get_scheduling_result":
        if not _last_sched_result:
            return json.dumps({"error": "还没有运行过调度优化，请先让奇奇帮你跑一次调度。可以说: 帮我跑一下中规模IGA调度"}, ensure_ascii=False)
        return json.dumps(_last_sched_summary, ensure_ascii=False)

    elif tool_name == "get_agv_details":
        if not _last_sched_result:
            return json.dumps({"error": "还没有运行过调度优化，请先运行调度。"}, ensure_ascii=False)
        alg = arguments.get("algorithm", "iga")
        if alg not in _last_sched_result:
            return json.dumps({"error": f"上次调度没有运行{alg}算法，可用: {[k for k in ['greedy','iga','pso'] if k in _last_sched_result]}"}, ensure_ascii=False)
        r = _last_sched_result[alg]
        agv_id = arguments.get("agv_id")
        gantt = r.get("gantt", [])
        if agv_id is not None:
            agv_tasks = [g for g in gantt if g["agv_id"] == agv_id]
            agv_tasks.sort(key=lambda t: t["start_time"])
            return json.dumps({
                "agv_id": agv_id, "task_count": len(agv_tasks),
                "tasks": [{"order_id": t["order_id"] + 1, "step": t.get("step",0),
                           "start": t["start_time"], "end": t["end_time"],
                           "from": t.get("from_name",""), "to": t.get("to_name","")} for t in agv_tasks],
            }, ensure_ascii=False)
        else:
            all_agvs = []
            for aid in range(_last_sched_result["config"]["num_agvs"]):
                tasks = [g for g in gantt if g["agv_id"] == aid]
                tasks.sort(key=lambda t: t["start_time"])
                total_time = sum(t["end_time"] - t["start_time"] for t in tasks)
                all_agvs.append({
                    "agv_id": aid, "task_count": len(tasks),
                    "total_work_time": round(total_time, 1),
                    "start_at": tasks[0]["start_time"] if tasks else 0,
                    "end_at": tasks[-1]["end_time"] if tasks else 0,
                })
            return json.dumps({"algorithm": alg, "agvs": all_agvs}, ensure_ascii=False)

    elif tool_name == "get_gantt_summary":
        if not _last_sched_result:
            return json.dumps({"error": "还没有运行过调度优化，请先运行调度。"}, ensure_ascii=False)
        alg = arguments.get("algorithm", "iga")
        if alg not in _last_sched_result:
            return json.dumps({"error": f"上次调度没有运行{alg}算法"}, ensure_ascii=False)
        r = _last_sched_result[alg]
        gantt = r.get("gantt", [])
        num_agvs = _last_sched_result["config"]["num_agvs"]
        makespan = r["makespan"]
        agv_list = []
        total_idle = 0
        total_work = 0
        for aid in range(num_agvs):
            tasks = sorted([g for g in gantt if g["agv_id"] == aid], key=lambda t: t["start_time"])
            if not tasks:
                agv_list.append({"agv_id": aid, "status": "空闲", "work_time": 0, "idle_time": makespan})
                total_idle += makespan
                continue
            work_time = sum(t["end_time"] - t["start_time"] for t in tasks)
            idle_time = makespan - work_time
            total_idle += idle_time
            total_work += work_time
            agv_list.append({
                "agv_id": aid, "work_time": round(work_time, 1),
                "idle_time": round(idle_time, 1),
                "utilization": round(work_time / makespan * 100, 1) if makespan > 0 else 0,
            })
        return json.dumps({
            "algorithm": alg, "makespan": makespan, "num_agvs": num_agvs,
            "avg_utilization": round(total_work / (num_agvs * makespan) * 100, 1) if makespan > 0 else 0,
            "agvs": agv_list,
        }, ensure_ascii=False)

    elif tool_name == "analyze_scheduling":
        if not _last_sched_result:
            return json.dumps({"error": "还没有运行过调度优化，请先运行调度。"}, ensure_ascii=False)
        r = _last_sched_result
        analysis = {"mode": r["config"].get("mode", "one_order"),
                     "num_orders": r["config"]["num_orders"],
                     "num_agvs": r["config"]["num_agvs"]}

        algs_available = [a for a in ["greedy", "iga", "pso"] if a in r]
        analysis["algorithms_run"] = algs_available

        for alg in algs_available:
            analysis[f"{alg}_makespan"] = r[alg]["makespan"]
            analysis[f"{alg}_tardiness"] = r[alg]["tardiness"]
            conv = r[alg].get("convergence", [])
            if conv:
                analysis[f"{alg}_convergence_start"] = conv[0]
                analysis[f"{alg}_convergence_end"] = conv[-1]
                analysis[f"{alg}_convergence_dropped"] = round(conv[0] - conv[-1], 1)

        if "greedy" in r and "iga" in r:
            g_ms = r["greedy"]["makespan"]
            i_ms = r["iga"]["makespan"]
            analysis["iga_improve_pct"] = round((g_ms - i_ms) / g_ms * 100, 1) if g_ms > 0 else 0
            analysis["iga_beats_greedy"] = i_ms <= g_ms
        if "greedy" in r and "pso" in r:
            g_ms = r["greedy"]["makespan"]
            p_ms = r["pso"]["makespan"]
            analysis["pso_improve_pct"] = round((g_ms - p_ms) / g_ms * 100, 1) if g_ms > 0 else 0
            analysis["pso_beats_greedy"] = p_ms <= g_ms
            analysis["pso_negative_optimization"] = p_ms > g_ms

        if "iga" in r and "pso" in r:
            analysis["iga_better_than_pso"] = r["iga"]["makespan"] <= r["pso"]["makespan"]

        # 负载均衡分析
        for alg in algs_available:
            analysis[f"{alg}_load_imbalance"] = r[alg]["load_imbalance"]

        return json.dumps(analysis, ensure_ascii=False)

    return json.dumps({"error": f"未知工具: {tool_name}"}, ensure_ascii=False)


# ==================== 调度辅助函数 ====================

def _build_order_ai(product, idx, use_priority=True):
    """从PRODUCTS模板构建单个订单(不依赖数据库)"""
    import random as _rng
    steps = product["process_route"]
    processing = {p["process_type"]: p for p in PROCESSING_AREAS}
    route = []
    for step_name in steps:
        pa = processing.get(step_name)
        if pa:
            route.append({"process_type": step_name, "area_id": pa["id"], "area_name": pa["name"],
                          "x": pa["x"], "y": pa["y"], "process_time": product.get("process_times", {}).get(step_name, 10)})
    raw_map = {"steel": "rm_steel", "aluminum": "rm_aluminum", "plastic": "rm_plastic"}
    first_rm_id = raw_map.get(product["raw_material"], "rm_steel")
    first_rm = next((r for r in RAW_MATERIAL_WAREHOUSES if r["id"] == first_rm_id), RAW_MATERIAL_WAREHOUSES[0])

    return {
        "order_id": idx, "product_name": product["name"],
        "raw_material": product["raw_material"], "quantity": product.get("quantity", 1),
        "weight": product.get("weight", 1) * product.get("quantity", 1),
        "priority": _rng.randint(1, 5) if use_priority else 3,
        "deadline": _rng.randint(150, 400) if use_priority else 9999,
        "process_route": route,
        "raw_material_warehouse": {"id": first_rm["id"], "name": first_rm["name"], "x": first_rm["x"], "y": first_rm["y"]},
        "storage_area": {"id": "sa_a", "name": "存放区A", "x": 18, "y": 3},
    }


def _extract_sched_summary(sim_result, alg_name, mode):
    """从仿真结果中提取摘要信息(保留gantt和agv_routes供后续查询)"""
    from multi_agv_scheduler import fitness
    summary = {
        "makespan": sim_result["makespan"],
        "tardiness": sim_result["tardiness"],
        "load_imbalance": sim_result["load_imbalance"],
        "total_distance": sim_result["total_distance"],
        "capacity_violations": sim_result["capacity_violations"],
        "fitness": round(fitness(sim_result), 2),
        "gantt": sim_result.get("gantt", []),
        "agv_routes": sim_result.get("agv_routes", {}),
        "agv_final_times": sim_result.get("agv_final_times", []),
        "agv_loads": sim_result.get("agv_loads", []),
        "mode": mode,
    }
    if "convergence" in sim_result:
        summary["convergence"] = sim_result["convergence"]
        summary["convergence_length"] = len(sim_result["convergence"])
    return summary


def _build_sched_summary_text(result, orders, num_agvs, mode):
    """构建人类可读的调度结果摘要"""
    text_parts = {
        "场景": f"{len(orders)}订单 / {num_agvs}台AGV / {mode}模式",
        "产品分布": result.get("config", {}).get("product_distribution", {}),
    }
    for alg in ["greedy", "iga", "pso"]:
        if alg in result:
            r = result[alg]
            text_parts[f"{alg}"] = {
                "makespan": r["makespan"],
                "超时": r["tardiness"],
                "负载不均衡": r["load_imbalance"],
                "总距离": r["total_distance"],
                "容量违规": r["capacity_violations"],
            }
            if "convergence" in r:
                text_parts[f"{alg}"]["收敛起点"] = r["convergence"][0]
                text_parts[f"{alg}"]["收敛终点"] = r["convergence"][-1]
    if "comparison" in result:
        text_parts["对比"] = result["comparison"]
    return text_parts


# ==================== 意图兜底：正则解析用户消息 ====================

ORDER_KEYWORDS = ["下单", "创建订单", "帮我下", "帮我创建", "我要下", "下个订单", "下个单", "下一个订单", "帮我订", "订购"]

def _fuzzy_match_product(user_text: str, db: Session):
    """根据用户输入模糊匹配成品名称，返回 (product_id, product_name) 或 None"""
    products = db.query(Product).all()
    for p in products:
        # 完整名称匹配
        if p.name in user_text:
            return p.id, p.name
    # 部分匹配：取产品名中较长的关键词
    for p in sorted(products, key=lambda x: -len(x.name)):
        # 产品名中2字以上的片段
        for i in range(len(p.name) - 1):
            for j in range(i + 2, len(p.name) + 1):
                if p.name[i:j] in user_text:
                    return p.id, p.name
    return None, None


def _extract_quantity(text: str) -> int:
    """从文本中提取数量"""
    import re
    # 匹配 "X个" 或 "数量X" 或 "X台" 等
    m = re.search(r'(\d+)\s*[个台件只]', text)
    if m:
        return int(m.group(1))
    # 匹配 "下X" but not "下午"
    m = re.search(r'(?<!上)(?<!下)(?<!午)(\d+)\s*[个台件只]', text)
    if m:
        return int(m.group(1))
    return 1


def _fallback_intent_executor(user_msg: str, db: Session, current_user: User) -> str:
    """
    当AI模型不支持Function Calling时，直接用正则解析用户意图并执行。
    返回执行结果字符串，如果无法识别意图则返回空字符串。
    """
    print(f"[AI Agent Fallback] Checking intent for: {user_msg[:100]}")

    # --- 创建订单 ---
    if any(kw in user_msg for kw in ORDER_KEYWORDS):
        product_id, product_name = _fuzzy_match_product(user_msg, db)
        if not product_id:
            print("[AI Agent Fallback] No product matched in message")
            return ""

        quantity = _extract_quantity(user_msg)
        # 自动选第一个存放区
        first_sa = db.query(StorageArea).first()
        if not first_sa:
            print("[AI Agent Fallback] No storage area available")
            return ""

        print(f"[AI Agent Fallback] Creating order: product={product_name}(id={product_id}), qty={quantity}, storage={first_sa.name}(id={first_sa.id})")

        result = execute_tool("create_order", {
            "product_id": product_id,
            "quantity": quantity,
            "storage_area_id": first_sa.id,
        }, db, current_user)
        print(f"[AI Agent Fallback] Result: {result[:200]}")
        return result

    # --- 查看订单 ---
    if any(kw in user_msg for kw in ["查看订单", "我的订单", "订单列表", "有哪些订单"]):
        result = execute_tool("get_my_orders", {}, db, current_user)
        return result

    # --- 取消订单 ---
    if any(kw in user_msg for kw in ["取消订单", "取消"]):
        m = re.search(r'(\d+)', user_msg)
        if m:
            order_id = int(m.group(1))
            result = execute_tool("cancel_order", {"order_id": order_id}, db, current_user)
            return result
        return json.dumps({"error": "请指定要取消的订单ID，如: 取消订单3"}, ensure_ascii=False)

    # --- 调度优化相关 ---
    if any(kw in user_msg for kw in ["调度", "优化", "跑一下", "运行调度", "算一下", "跑个", "帮我跑"]):
        # 解析规模
        scale = "medium"
        if "小" in user_msg or "small" in user_msg.lower():
            scale = "small"
        elif "大" in user_msg or "large" in user_msg.lower():
            scale = "large"

        # 解析算法
        algorithm = "both"
        if "iga" in user_msg.lower() or "遗传" in user_msg:
            algorithm = "iga"
        elif "pso" in user_msg.lower() or "粒子" in user_msg:
            algorithm = "pso"
        elif "贪心" in user_msg:
            algorithm = "greedy"

        # 解析模式
        mode = "one_order"
        if "fjsp" in user_msg.lower() or "穿插" in user_msg or "柔性" in user_msg:
            mode = "fjsp"

        result = execute_tool("run_scheduling", {
            "scale": scale, "algorithm": algorithm, "mode": mode
        }, db, current_user)
        return result

    # --- 查询调度结果 ---
    if any(kw in user_msg for kw in ["调度结果", "优化结果", "结果怎么样", "结果呢"]):
        result = execute_tool("get_scheduling_result", {}, db, current_user)
        return result

    # --- 分析调度 ---
    if any(kw in user_msg for kw in ["分析", "对比", "哪个算法好", "瓶颈", "利用率"]):
        result = execute_tool("analyze_scheduling", {}, db, current_user)
        return result

    # --- 查询车间配置 ---
    if any(kw in user_msg for kw in ["车间配置", "车间信息", "有什么产品", "车间有什么", "调度配置"]):
        result = execute_tool("get_scheduling_config", {}, db, current_user)
        return result

    return ""


# ==================== AI 客户端 ====================

def get_ai_client() -> AsyncOpenAI:
    api_key = os.getenv("AI_API_KEY", "sk-your-api-key")
    base_url = os.getenv("AI_BASE_URL", "https://api.deepseek.com")
    return AsyncOpenAI(api_key=api_key, base_url=base_url)


MODEL_NAME = os.getenv("AI_MODEL", "deepseek-chat")


# ==================== JSON 清洗（兼容 R1 推理标签） ====================

def _clean_json_args(args_str: str) -> str:
    args_str = re.sub(r'思考[\s\S]*?/思考>', '', args_str)
    args_str = re.sub(r'```json?\s*', '', args_str)
    args_str = re.sub(r'```', '', args_str)
    return args_str.strip()


# ==================== 核心对话函数 ====================

async def chat_with_ai_stream(
    messages: List[Dict[str, str]],
    db: Session,
    current_user: User
) -> AsyncGenerator[str, None]:
    client = get_ai_client()
    full_messages = [{"role": "system", "content": SYSTEM_PROMPT}] + messages

    response = await client.chat.completions.create(
        model=MODEL_NAME,
        messages=full_messages,
        tools=TOOLS,
        tool_choice="auto",
        temperature=0.7,
        max_tokens=2000
    )

    assistant_message = response.choices[0].message
    any_tool_called = bool(assistant_message.tool_calls)

    while assistant_message.tool_calls:
        full_messages.append({
            "role": "assistant",
            "content": assistant_message.content,
            "tool_calls": [{
                "id": tc.id, "type": "function",
                "function": {"name": tc.function.name, "arguments": tc.function.arguments}
            } for tc in assistant_message.tool_calls]
        })

        for tool_call in assistant_message.tool_calls:
            tool_name = tool_call.function.name
            raw_args = tool_call.function.arguments
            print(f"[AI Agent] Tool called: {tool_name}, raw args: {raw_args}")
            try:
                arguments = json.loads(_clean_json_args(raw_args))
            except json.JSONDecodeError:
                print("[AI Agent] JSON parse failed, using empty args")
                arguments = {}

            tool_result = execute_tool(tool_name, arguments, db, current_user)
            print(f"[AI Agent] Tool result ({tool_name}): {tool_result[:200]}...")

            full_messages.append({
                "role": "tool",
                "tool_call_id": tool_call.id,
                "content": tool_result
            })

        response = await client.chat.completions.create(
            model=MODEL_NAME, messages=full_messages, tools=TOOLS,
            tool_choice="auto", temperature=0.7, max_tokens=2000
        )
        assistant_message = response.choices[0].message

    # ===== 意图兜底：AI 没调工具时，正则解析直接执行 =====
    if not any_tool_called:
        last_user_msg = messages[-1]["content"] if messages else ""
        fallback_result = _fallback_intent_executor(last_user_msg, db, current_user)
        if fallback_result:
            full_messages.append({
                "role": "user",
                "content": f"[系统自动执行结果] {fallback_result}\n请根据以上真实结果，用友好的语气告知用户。"
            })

    stream = await client.chat.completions.create(
        model=MODEL_NAME, messages=full_messages, stream=True,
        temperature=0.7, max_tokens=2000
    )

    async for chunk in stream:
        if chunk.choices[0].delta.content:
            yield chunk.choices[0].delta.content
