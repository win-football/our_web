from fastapi import FastAPI , WebSocket, Depends, HTTPException, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer
from fastapi.responses import StreamingResponse
import uvicorn
from api import api
from agv import agv_router
from multi_agv_scheduler import router as scheduler_router
from database import engine, Base, SessionLocal
from models import User, Item, RawMaterial, ProcessingArea, StorageArea, Product, ProductMaterial, ProductProcess, Order
from auth import get_current_user, get_db
from ai_agent import chat_with_ai_stream
import asyncio
import random
import json
from dotenv import load_dotenv
from pydantic import BaseModel
from typing import List, Dict, Any

load_dotenv()

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AGV物流管理系统",
    description="AGV小车物流管理网站的后端API",
    version="1.0.0"
)

class AGVTelemetry(BaseModel):
    x: float
    y: float
    speed: float
    battery: float
    state: str
    path: List[Dict[str, float]] = []

current_agv_state = {
    "x": 150, "y": 150, "speed": 0, "battery": 100.0, "state": "待机停车",
    "path": []
}

@app.post("/api/agv/telemetry")
async def update_agv_telemetry(data: AGVTelemetry):
    global current_agv_state
    current_agv_state = data.model_dump()
    return {"message": "数据接收成功"}

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api, prefix="/api")
app.include_router(agv_router)
app.include_router(scheduler_router, prefix="/api/multi-agv")

@app.get("/api/")
async def root():
    return {"message": "AGV物流管理系统后端服务"}

# ==================== AI 助手接口 ====================

class ChatMessage(BaseModel):
    role: str
    content: str

class ChatRequest(BaseModel):
    messages: List[ChatMessage]

@app.post("/api/ai/chat")
async def ai_chat(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
    db=Depends(get_db)
):
    messages = [{"role": msg.role, "content": msg.content} for msg in request.messages]

    async def event_generator():
        try:
            async for token in chat_with_ai_stream(messages, db, current_user):
                yield f"data: {json.dumps({'token': token}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)}, ensure_ascii=False)}\n\n"
            yield f"data: {json.dumps({'done': True})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )

@app.websocket("/ws/agv_status")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await websocket.send_json(current_agv_state)
            await asyncio.sleep(0.5)
    except Exception as e:
        print("网页已关闭，连接断开")

app.mount("/", StaticFiles(directory=".", html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
