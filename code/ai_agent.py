import os
import json
import re
from typing import AsyncGenerator, Dict, List
from openai import AsyncOpenAI
from sqlalchemy.orm import Session, joinedload
from models import User, RawMaterial, ProcessingArea, StorageArea, Product, ProductMaterial, ProductProcess, Order

# ==================== 系统提示词 ====================

SYSTEM_PROMPT = """你是AGV物流管理系统的AI助手。你可以帮助用户管理订单、查询成品、原材料、加工区和存放区等信息。

你的能力：
- 查询所有成品列表（含BOM原材料和工艺路线）
- 查询所有原材料列表
- 查询所有加工区列表
- 查询所有成品存放区列表
- 帮用户创建新的物流订单（选择成品+数量+存放区）
- 查看用户自己的订单列表
- 查看单个订单的详细信息
- 取消某个订单（需要是待处理或处理中状态）
- 删除某个已完成或已取消的订单（永久删除）

重要规则：
1. 创建订单时，如果用户没指定数量，默认数量为1。
2. 如果用户没指定存放区，自动选择第一个可用的存放区。
3. 用友好的口吻回复用户，用中文。
4. 你必须调用函数工具来完成操作，不能凭空编造结果！"""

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

    return json.dumps({"error": f"未知工具: {tool_name}"}, ensure_ascii=False)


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
