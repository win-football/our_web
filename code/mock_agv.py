import requests
import time
import math

# 后端接收数据的接口地址
URL = "http://127.0.0.1:8000/api/agv/telemetry"
print("模拟AGV已启动，开始向服务器发送真实坐标...")

# ==========================================
# 1. 定义一条【全局固定】的规划路径
# 比如：从左上角出发，走一个矩形路线
# ==========================================
fixed_path = [
    {"x": 100, "y": 100},
    {"x": 400, "y": 100},
    {"x": 400, "y": 300},
    {"x": 100, "y": 300},
    {"x": 100, "y": 100}  # 绕一圈回到起点
]

# 初始化小车状态
current_x = fixed_path[0]["x"]
current_y = fixed_path[0]["y"]
target_index = 1       # 小车下一个要前往的“路点”序号
step_size = 5.0        # 小车每帧移动的步长（像素）

while True:
    # 获取当前要前往的目标点
    target_x = fixed_path[target_index]["x"]
    target_y = fixed_path[target_index]["y"]

    # 计算小车当前位置到目标点的向量和距离
    dx = target_x - current_x
    dy = target_y - current_y
    distance = math.hypot(dx, dy)

    # 寻路逻辑：如果距离目标点很近了，就视为到达，并切换到下一个目标点
    if distance < step_size:
        current_x = target_x
        current_y = target_y
        target_index += 1
        # 如果走到了路径最后，就从头开始循环跑
        if target_index >= len(fixed_path):
            target_index = 0
            # 也可以在这里加个暂停，模拟停站
            time.sleep(1)
    else:
        # 如果还没到，就朝着目标点的方向，往前迈一步
        current_x += (dx / distance) * step_size
        current_y += (dy / distance) * step_size
        
    # 构造小车要发送的数据
    telemetry_data = {
        "x": current_x,
        "y": current_y,
        "speed": 2.5,
        "battery": 88.5,
        "state": "正在沿路径导航",
        "path": fixed_path  # 🌟 关键：把这条固定不变的路径发给网页画出来
    }
    
    try:
        response = requests.post(URL, json=telemetry_data)
        # print(f"小车位置: ({current_x:.1f}, {current_y:.1f}) -> 目标: {target_index}")
    except Exception as e:
        print("发送失败，服务器可能没开")
        
    # 刷新频率设为 0.1 秒，让网页上看起来更丝滑
    time.sleep(0.1)
    