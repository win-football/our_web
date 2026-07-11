import os
from dotenv import load_dotenv

# 必须在导入 rdk_dispatch 之前加载 .env，否则 rdk_client.py 读不到 RDK_BASE_URL
load_dotenv(dotenv_path=os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

from fastapi import FastAPI , WebSocket, Depends, HTTPException, status, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.security import OAuth2PasswordBearer
from fastapi.responses import StreamingResponse, Response
import uvicorn
from api import api
from agv import agv_router
from multi_agv_scheduler import router as scheduler_router
from robot_api import router as robot_router
from rdk_dispatch import dispatch_router
from database import engine, Base, SessionLocal
from models import User, Item, RawMaterial, ProcessingArea, StorageArea, Product, ProductMaterial, ProductProcess, Order
from auth import get_current_user, get_db
from ai_agent import chat_with_ai_stream
import asyncio
import base64
import random
import json
import re
import uuid
import httpx
from pydantic import BaseModel
from typing import List, Dict, Any

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="AGV物流管理系统",
    description="AGV小车物流管理网站的后端API",
    version="1.0.0"
)

class AGVTelemetry(BaseModel):
    x: float
    y: float
    yaw: float = 0.0
    speed: float
    battery: float
    state: str
    path: List[Dict[str, float]] = []

current_agv_state = {
    "x": 912, "y": 640, "yaw": 0.0, "speed": 0, "battery": 100.0, "state": "待机停车",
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
app.include_router(robot_router)
app.include_router(dispatch_router)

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

# ==================== 豆包语音合成接口 ====================

VOLC_TTS_URL = "https://openspeech.bytedance.com/api/v3/tts/unidirectional"
VOLC_TTS_API_KEY = os.getenv("VOLC_TTS_API_KEY", "")
VOLC_TTS_RESOURCE_ID = os.getenv("VOLC_TTS_RESOURCE_ID", "seed-tts-2.0")
VOLC_TTS_SPEAKER = os.getenv("VOLC_TTS_SPEAKER", "zh_female_gaolengyujie_emo_v2_mars_bigtts")

# ==================== 小米 MiMo 语音合成配置 ====================

MIMO_TTS_API_KEY = os.getenv("MIMO_TTS_API_KEY", "")
MIMO_TTS_VOICE = os.getenv("MIMO_TTS_VOICE", "冰糖")
MIMO_TTS_STYLE = os.getenv("MIMO_TTS_STYLE", "用简洁专业的语气朗读")

# 音色复刻存储（key: user_id, value: base64音频数据含 data: 前缀）
clone_voice_store: dict[int, str] = {}

def clean_text_for_tts(text: str) -> str:
    """清洗文本，去除HTML标签、emoji和多余标点，节约TTS字符费用"""
    # 去掉HTML标签
    text = re.sub(r'<br\s*/?>', '，', text)
    text = re.sub(r'<[^>]+>', '', text)
    # 去掉emoji
    text = re.sub(r'[\U0001F600-\U0001F64F\U0001F300-\U0001F5FF\U0001F680-\U0001F6FF\U0001F1E0-\U0001F1FF\U00002702-\U000027B0]', '', text)
    # 去掉 // 开头的注释行
    text = re.sub(r'//.*', '', text)
    # 多个重复标点合并为一个
    text = re.sub(r'[！!]{2,}', '！', text)
    text = re.sub(r'[？?]{2,}', '？', text)
    text = re.sub(r'[。.]{2,}', '。', text)
    text = re.sub(r'[~～]{2,}', '～', text)
    text = re.sub(r'[，,]{2,}', '，', text)
    # 去掉多余空格和换行
    text = re.sub(r'\s+', ' ', text).strip()
    return text

@app.get("/api/ai/tts")
async def text_to_speech(
    text: str = Query(..., max_length=1024, description="要合成的文本"),
    provider: str = Query("volc", description="TTS服务提供者: volc(豆包) 或 mimo(小米)"),
    style: str = Query("", description="MiMo风格指令（仅mimo生效）"),
    voice: str = Query("", description="MiMo音色名称（仅mimo生效）"),
    current_user: User = Depends(get_current_user)
):
    """调用TTS API，将文本转为语音返回mp3音频"""
    import base64

    cleaned = clean_text_for_tts(text)
    if not cleaned:
        raise HTTPException(status_code=400, detail="文本为空或清洗后无有效内容")

    if provider == "mimo":
        return await _tts_mimo(cleaned, style, voice, current_user.id)
    else:
        return await _tts_volc(cleaned)


async def _tts_volc(cleaned: str):
    """豆包V3 TTS"""
    if not VOLC_TTS_API_KEY:
        raise HTTPException(status_code=500, detail="豆包TTS未配置，请检查.env中的VOLC_TTS_API_KEY")

    headers = {
        "X-Api-Key": VOLC_TTS_API_KEY,
        "X-Api-Resource-Id": VOLC_TTS_RESOURCE_ID,
        "X-Api-Request-Id": str(uuid.uuid4()),
        "Content-Type": "application/json"
    }

    payload = {
        "req_params": {
            "text": cleaned,
            "speaker": VOLC_TTS_SPEAKER,
            "audio_params": {
                "format": "mp3",
                "sample_rate": 24000,
                "speech_rate": 0,
                "loudness_rate": 0
            },
            "additions": json.dumps({
                "disable_markdown_filter": True,
                "disable_emoji_filter": True
            })
        }
    }

    try:
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(VOLC_TTS_URL, headers=headers, json=payload)

            if resp.status_code != 200:
                print(f"[TTS-豆包] 错误: {resp.text[:300]}")
                raise HTTPException(status_code=resp.status_code, detail=f"豆包TTS错误: {resp.text[:200]}")

            audio_chunks = b""
            for line in resp.content.decode("utf-8", errors="replace").split("\n"):
                line = line.strip()
                if not line:
                    continue
                try:
                    data = json.loads(line)
                    code = data.get("code")
                    if code == 0 and data.get("data"):
                        audio_chunks += base64.b64decode(data["data"])
                    elif code == 20000000:
                        pass
                    elif code is not None and code != 0:
                        raise HTTPException(status_code=502, detail=f"豆包TTS错误: {data.get('message', '未知')}")
                except json.JSONDecodeError:
                    continue

            if not audio_chunks:
                raise HTTPException(status_code=502, detail="豆包TTS未返回音频数据")

            print(f"[TTS-豆包] 成功, {len(audio_chunks)} bytes")
            return Response(content=audio_chunks, media_type="audio/mpeg")
    except HTTPException:
        raise
    except Exception as e:
        print(f"[TTS-豆包] 异常: {e}")
        raise HTTPException(status_code=500, detail=f"豆包TTS异常: {str(e)}")


async def _tts_mimo(cleaned: str, style: str = "", voice: str = "", user_id: int = 0):
    """小米MiMo TTS（OpenAI兼容格式）
    
    风格控制支持两种方式：
    - 自然语言指令（如"用温柔的语气朗读"）→ 放在 role: user
    - 音频标签（如"(唐三)"、"(高冷)你好"）→ 拼接到 role: assistant 的文本前
    
    自动判断：style 以 ( 或 （ 开头则视为音频标签，否则视为自然语言指令
    """
    import base64
    from openai import OpenAI

    if not MIMO_TTS_API_KEY:
        raise HTTPException(status_code=500, detail="MiMo TTS未配置，请检查.env中的MIMO_TTS_API_KEY")

    # 风格指令：优先用前端传的，否则用.env默认的
    style_instruction = style.strip() if style.strip() else MIMO_TTS_STYLE
    # 音色：优先用前端传的，否则用.env默认的
    tts_voice = voice.strip() if voice.strip() else MIMO_TTS_VOICE
    
    # 检测是否为克隆音色模式
    is_clone = (tts_voice == "__clone__")
    if is_clone:
        tts_voice = clone_voice_store.get(user_id, "")
        if not tts_voice:
            raise HTTPException(status_code=400, detail="未上传克隆音频，请先在音色设置中上传音频样本")

    try:
        client = OpenAI(
            api_key=MIMO_TTS_API_KEY,
            base_url="https://api.xiaomimimo.com/v1"
        )

        messages = []
        tts_text = cleaned

        # 判断是音频标签还是自然语言指令
        if style_instruction and (style_instruction.startswith('(') or style_instruction.startswith('（')):
            # 音频标签控制：拼接到assistant文本前面
            tts_text = style_instruction + cleaned
        elif style_instruction:
            # 自然语言控制：放在user消息中
            messages.append({"role": "user", "content": style_instruction})

        # assistant消息放要合成的文本
        messages.append({"role": "assistant", "content": tts_text})

        completion = client.chat.completions.create(
            model="mimo-v2.5-tts" if not is_clone else "mimo-v2.5-tts-voiceclone",
            messages=messages,
            audio={"format": "mp3", "voice": tts_voice}
        )

        audio_data = completion.choices[0].message.audio.data
        audio_bytes = base64.b64decode(audio_data)

        if not audio_bytes:
            raise HTTPException(status_code=502, detail="MiMo TTS未返回音频数据")

        print(f"[TTS-MiMo] 成功, {len(audio_bytes)} bytes, 音色: {'自定义复刻' if is_clone else tts_voice}, 风格: {style_instruction}")
        return Response(content=audio_bytes, media_type="audio/mpeg")
    except HTTPException:
        raise
    except Exception as e:
        print(f"[TTS-MiMo] 异常: {e}")
        raise HTTPException(status_code=500, detail=f"MiMo TTS异常: {str(e)}")


# ==================== 音色复刻接口 ====================

from fastapi import UploadFile, File

MAX_CLONE_AUDIO_SIZE = 10 * 1024 * 1024  # 10MB


@app.post("/api/ai/tts/clone-voice")
async def upload_clone_voice(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user)
):
    """上传音频样本用于音色复刻"""
    import base64

    if not file.content_type or not file.content_type.startswith("audio/"):
        raise HTTPException(status_code=400, detail="仅支持音频文件（mp3、wav等）")

    content = await file.read()
    if len(content) > MAX_CLONE_AUDIO_SIZE:
        raise HTTPException(status_code=400, detail=f"音频文件过大，最大{MAX_CLONE_AUDIO_SIZE // 1024 // 1024}MB")

    # 构建 data: URI
    mime_type = file.content_type.replace("audio/mp3", "audio/mpeg")
    b64 = base64.b64encode(content).decode("utf-8")
    clone_voice_store[current_user.id] = f"data:{mime_type};base64,{b64}"

    print(f"[Clone] 用户 {current_user.id} 上传克隆音频: {file.filename}, {len(content)} bytes")
    return {"success": True, "filename": file.filename, "size": len(content)}


@app.get("/api/ai/tts/clone-voice")
async def check_clone_voice(current_user: User = Depends(get_current_user)):
    """检查当前用户是否有已上传的克隆音频"""
    has = current_user.id in clone_voice_store
    return {"has_clone": has}


@app.delete("/api/ai/tts/clone-voice")
async def delete_clone_voice(current_user: User = Depends(get_current_user)):
    """删除已上传的克隆音频"""
    clone_voice_store.pop(current_user.id, None)
    return {"success": True}


# ==================== 语音识别接口 ====================

MIMO_ASR_API_KEY = os.getenv("MIMO_ASR_API_KEY", MIMO_TTS_API_KEY)  # 默认复用MiMo TTS的key

MAX_ASR_AUDIO_SIZE = 10 * 1024 * 1024  # 10MB


@app.post("/api/ai/asr")
async def speech_to_text(
    file: UploadFile = File(...),
    language: str = Query("zh", description="语种: zh/en/auto"),
    current_user: User = Depends(get_current_user)
):
    """语音识别：将音频转为文本（使用小米MiMo ASR模型）"""
    import base64
    from openai import OpenAI

    if not MIMO_ASR_API_KEY:
        raise HTTPException(status_code=500, detail="MiMo ASR未配置，请检查.env中的MIMO_ASR_API_KEY")

    # 校验文件类型
    if not file.content_type or not file.content_type.startswith("audio/"):
        raise HTTPException(status_code=400, detail="仅支持音频文件（wav、mp3等）")

    content = await file.read()
    if len(content) > MAX_ASR_AUDIO_SIZE:
        raise HTTPException(status_code=400, detail=f"音频文件过大，最大{MAX_ASR_AUDIO_SIZE // 1024 // 1024}MB")

    # 构建data URI
    mime_type = file.content_type.replace("audio/mp3", "audio/mpeg")
    b64 = base64.b64encode(content).decode("utf-8")
    audio_data_uri = f"data:{mime_type};base64,{b64}"

    try:
        client = OpenAI(
            api_key=MIMO_ASR_API_KEY,
            base_url="https://api.xiaomimimo.com/v1"
        )

        completion = client.chat.completions.create(
            model="mimo-v2.5-asr",
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": audio_data_uri
                            }
                        }
                    ]
                }
            ],
            extra_body={
                "asr_options": {
                    "language": language
                }
            }
        )

        text = completion.choices[0].message.content or ""

        # 清洗模型内部标签（think、chinese 等）
        text = re.sub(r'<think>.*?</think>', '', text, flags=re.DOTALL)
        text = re.sub(r'</?think>', '', text)
        text = re.sub(r'<chinese>|</chinese>|<english>|</english>', '', text)
        text = re.sub(r'<[^>]+>', '', text)  # 兜底：去除所有XML标签
        text = re.sub(r'\s+', ' ', text).strip()

        print(f"[ASR] 成功, 语言: {language}, 结果: {text[:100]}")
        return {"text": text}

    except Exception as e:
        print(f"[ASR] 异常: {e}")
        raise HTTPException(status_code=500, detail=f"语音识别异常: {str(e)}")


app.mount("/", StaticFiles(directory=os.path.dirname(os.path.abspath(__file__)), html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)
