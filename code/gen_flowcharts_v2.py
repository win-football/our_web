"""
IGA + PSO 算法流程图 v2 — 修复穿插重叠问题
"""
import subprocess, os

# ==================== IGA 流程图 v2 ====================
# 布局: 主流程居中x=470, 右侧面板x=810, 左侧回路x=100-200
IGA_SVG = r'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1080 1500" font-family="'Microsoft YaHei','SimHei','Arial',sans-serif">
  <defs>
    <marker id="a" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#4A5568"/></marker>
    <marker id="ag" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#38A169"/></marker>
    <marker id="ab" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#3182CE"/></marker>
    <linearGradient id="gs" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#EBF8FF"/><stop offset="100%" style="stop-color:#BEE3F8"/></linearGradient>
    <linearGradient id="gi" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#F0FFF4"/><stop offset="100%" style="stop-color:#C6F6D5"/></linearGradient>
    <linearGradient id="ge" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFF5F0"/><stop offset="100%" style="stop-color:#FEEBC8"/></linearGradient>
    <linearGradient id="go" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFF8F8"/><stop offset="100%" style="stop-color:#FED7D7"/></linearGradient>
    <linearGradient id="gd" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFFFF0"/><stop offset="100%" style="stop-color:#FEFCE8"/></linearGradient>
    <linearGradient id="gout" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#EBF8FF"/><stop offset="100%" style="stop-color:#BEE3F8"/></linearGradient>
    <linearGradient id="gside" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FAF5FF"/><stop offset="100%" style="stop-color:#E9D8FD"/></linearGradient>
    <filter id="sh"><feGaussianBlur in="SourceAlpha" stdDeviation="2"/><feOffset dx="1" dy="2"/><feComponentTransfer><feFuncA type="linear" slope="0.12"/></feComponentTransfer><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <rect width="1080" height="1500" fill="#F7FAFC"/>

  <text x="470" y="38" text-anchor="middle" font-size="22" font-weight="bold" fill="#1A202C">改进遗传算法 (IGA) 流程图</text>
  <text x="470" y="60" text-anchor="middle" font-size="13" fill="#718096">Improved Genetic Algorithm for Multi-AGV Scheduling</text>

  <!-- 1. 输入 -->
  <rect x="310" y="85" width="320" height="46" rx="23" fill="url(#gs)" stroke="#3182CE" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="113" text-anchor="middle" font-size="15" font-weight="bold" fill="#2C5282">输入: 订单集 K, AGV位姿 M, 参数</text>
  <line x1="470" y1="131" x2="470" y2="162" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 2. 贪心基线 -->
  <rect x="280" y="162" width="380" height="58" rx="6" fill="url(#gi)" stroke="#38A169" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="184" text-anchor="middle" font-size="14" font-weight="bold" fill="#22543D">贪心基线求解 (Greedy Baseline)</text>
  <text x="470" y="202" text-anchor="middle" font-size="11" fill="#276749">按优先级排序 → 逐个分配给完成最早的AGV</text>
  <text x="470" y="214" text-anchor="middle" font-size="10" fill="#276749">输出: makespan_greedy, assignment_greedy</text>
  <line x1="470" y1="220" x2="470" y2="248" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 3. 种群初始化 -->
  <rect x="250" y="248" width="440" height="95" rx="6" fill="url(#gi)" stroke="#38A169" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="270" text-anchor="middle" font-size="14" font-weight="bold" fill="#22543D">种群初始化 (Pop = 60)</text>
  <line x1="280" y1="277" x2="660" y2="277" stroke="#38A169" stroke-width="0.5" opacity="0.4"/>
  <text x="470" y="294" text-anchor="middle" font-size="11" fill="#276749">种子 0: 贪心解 assignment_greedy (优先级排序)</text>
  <text x="470" y="310" text-anchor="middle" font-size="11" fill="#276749">种子 1~3: 交货期/权重/随机排序的贪心解</text>
  <text x="470" y="326" text-anchor="middle" font-size="11" fill="#276749">种子 4~12: 贪心解的 15% 概率随机扰动变体</text>
  <text x="470" y="340" text-anchor="middle" font-size="10" fill="#276749">剩余: 均匀随机初始化 [0, M) 整数编码</text>
  <line x1="470" y1="343" x2="470" y2="371" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 4. 适应度评估 -->
  <rect x="240" y="371" width="460" height="82" rx="6" fill="url(#ge)" stroke="#DD6B20" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="393" text-anchor="middle" font-size="14" font-weight="bold" fill="#7B341E">适应度评估: simulate() → fitness()</text>
  <line x1="280" y1="400" x2="660" y2="400" stroke="#DD6B20" stroke-width="0.5" opacity="0.4"/>
  <text x="470" y="417" text-anchor="middle" font-size="11" fill="#9C4221">字典序元组: (makespan, tardiness, imbalance, distance, violations)</text>
  <text x="470" y="432" text-anchor="middle" font-size="11" fill="#9C4221">Python 元组比较: 先比 makespan, 相同再比 tardiness, ...</text>
  <text x="470" y="447" text-anchor="middle" font-size="10" fill="#9C4221">→ 严格保证 makespan 为第一优先级, 无需权重标定</text>
  <line x1="470" y1="453" x2="470" y2="481" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 5. 记录收敛 -->
  <rect x="310" y="481" width="320" height="46" rx="6" fill="#E6FFFA" stroke="#319795" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="501" text-anchor="middle" font-size="13" font-weight="bold" fill="#234E52">记录收敛曲线: convergence[gen]</text>
  <text x="470" y="518" text-anchor="middle" font-size="11" fill="#285E61">第0代 = greedy_makespan (种子注入)</text>
  <line x1="470" y1="527" x2="470" y2="557" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 6. 判断菱形 -->
  <polygon points="470,557 610,607 470,657 330,607" fill="url(#gd)" stroke="#D69E2E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="597" text-anchor="middle" font-size="13" font-weight="bold" fill="#744210">连续10代无改善?</text>
  <text x="470" y="613" text-anchor="middle" font-size="10" fill="#975A16">convergence[-1] ≥ convergence[-10]</text>
  <text x="470" y="628" text-anchor="middle" font-size="10" fill="#975A16">(自适应变异触发条件)</text>

  <!-- 否 → 正常变异率 (左侧, 向下合并) -->
  <line x1="330" y1="607" x2="180" y2="607" stroke="#38A169" stroke-width="1.5" marker-end="url(#ag)"/>
  <text x="255" y="600" text-anchor="middle" font-size="12" font-weight="bold" fill="#276749">否</text>
  <rect x="80" y="585" width="100" height="44" rx="4" fill="#F0FFF4" stroke="#68D391" stroke-width="1"/>
  <text x="130" y="604" text-anchor="middle" font-size="11" font-weight="bold" fill="#276749">正常变异率</text>
  <text x="130" y="620" text-anchor="middle" font-size="10" fill="#276749">P_mut = 0.15</text>

  <!-- 是 → 自适应变异率放大 (右侧) -->
  <line x1="610" y1="607" x2="660" y2="607" stroke="#E53E3E" stroke-width="1.5"/>
  <text x="635" y="600" text-anchor="middle" font-size="12" font-weight="bold" fill="#C53030">是</text>
  <rect x="660" y="585" width="110" height="44" rx="4" fill="#FFF5F5" stroke="#FC8181" stroke-width="1"/>
  <text x="715" y="604" text-anchor="middle" font-size="11" font-weight="bold" fill="#C53030">变异率 ×3</text>
  <text x="715" y="620" text-anchor="middle" font-size="10" fill="#C53030">0.15 → 0.45</text>

  <!-- 两路汇合 -->
  <line x1="130" y1="629" x2="130" y2="680" stroke="#4A5568" stroke-width="1.5"/>
  <line x1="715" y1="629" x2="715" y2="680" stroke="#4A5568" stroke-width="1.5"/>
  <line x1="130" y1="680" x2="470" y2="680" stroke="#4A5568" stroke-width="1.5"/>
  <line x1="715" y1="680" x2="470" y2="680" stroke="#4A5568" stroke-width="1.5"/>
  <line x1="470" y1="680" x2="470" y2="708" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 7. 精英保留 -->
  <rect x="280" y="708" width="380" height="50" rx="6" fill="url(#go)" stroke="#E53E3E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="730" text-anchor="middle" font-size="14" font-weight="bold" fill="#9B2C2C">精英保留 (Elite Preservation)</text>
  <text x="470" y="748" text-anchor="middle" font-size="11" fill="#C53030">保留适应度最优的 top 10% (elite_size = max(2, Pop//10))</text>
  <line x1="470" y1="758" x2="470" y2="786" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 8. 锦标赛选择 -->
  <rect x="280" y="786" width="380" height="50" rx="6" fill="url(#go)" stroke="#E53E3E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="808" text-anchor="middle" font-size="14" font-weight="bold" fill="#9B2C2C">锦标赛选择 (Tournament, k=3)</text>
  <text x="470" y="826" text-anchor="middle" font-size="11" fill="#C53030">随机抽取3个个体，选适应度最优者作为父代</text>
  <line x1="470" y1="836" x2="470" y2="864" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 9. 均匀交叉 -->
  <rect x="260" y="864" width="420" height="68" rx="6" fill="url(#go)" stroke="#E53E3E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="886" text-anchor="middle" font-size="14" font-weight="bold" fill="#9B2C2C">均匀交叉 (Uniform Crossover, P_c = 0.9)</text>
  <line x1="300" y1="893" x2="640" y2="893" stroke="#E53E3E" stroke-width="0.5" opacity="0.3"/>
  <text x="470" y="910" text-anchor="middle" font-size="11" fill="#C53030">one_order: 每个基因 50% 概率从 parent1 或 parent2 继承</text>
  <text x="470" y="924" text-anchor="middle" font-size="10" fill="#C53030">FJSP: OS→POX交叉 (保工序优先关系), MS→均匀交叉</text>
  <line x1="470" y1="932" x2="470" y2="960" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 10. 变异 -->
  <rect x="280" y="960" width="380" height="50" rx="6" fill="url(#go)" stroke="#E53E3E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="982" text-anchor="middle" font-size="14" font-weight="bold" fill="#9B2C2C">随机重分配变异 (Mutation)</text>
  <text x="470" y="1000" text-anchor="middle" font-size="11" fill="#C53030">每个基因以 P_mut 概率随机分配到 [0, M) 的任意 AGV</text>
  <line x1="470" y1="1010" x2="470" y2="1038" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 11. 种群替换 -->
  <rect x="310" y="1038" width="320" height="46" rx="6" fill="#EBF8FF" stroke="#3182CE" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="1066" text-anchor="middle" font-size="13" font-weight="bold" fill="#2C5282">种群替换: new_pop = elites + offspring</text>
  <line x1="470" y1="1084" x2="470" y2="1112" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 12. 判断: gen ≥ 120 -->
  <polygon points="470,1112 600,1152 470,1192 340,1152" fill="url(#gd)" stroke="#D69E2E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="1147" text-anchor="middle" font-size="13" font-weight="bold" fill="#744210">gen ≥ 120?</text>
  <text x="470" y="1163" text-anchor="middle" font-size="10" fill="#975A16">(达到最大迭代代数)</text>

  <!-- 否 → 回到评估 (左侧虚线回路, 统一虚线风格) -->
  <line x1="340" y1="1152" x2="40" y2="1152" stroke="#3182CE" stroke-width="1.5" stroke-dasharray="6,3"/>
  <line x1="40" y1="1152" x2="40" y2="412" stroke="#3182CE" stroke-width="1.5" stroke-dasharray="6,3"/>
  <line x1="40" y1="412" x2="240" y2="412" stroke="#3182CE" stroke-width="1.5" marker-end="url(#ab)" stroke-dasharray="6,3"/>
  <text x="190" y="1145" text-anchor="middle" font-size="12" font-weight="bold" fill="#3182CE">否 — 下一代迭代 (gen++)</text>

  <!-- 是 → 输出 -->
  <line x1="470" y1="1192" x2="470" y2="1220" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>
  <text x="485" y="1210" font-size="12" font-weight="bold" fill="#38A169">是</text>

  <!-- 13. 输出 -->
  <rect x="280" y="1220" width="380" height="68" rx="6" fill="url(#gout)" stroke="#3182CE" stroke-width="1.5" filter="url(#sh)"/>
  <text x="470" y="1243" text-anchor="middle" font-size="14" font-weight="bold" fill="#2C5282">输出最优调度方案</text>
  <text x="470" y="1261" text-anchor="middle" font-size="11" fill="#2C5282">makespan, tardiness, load_imbalance, gantt, agv_routes</text>
  <text x="470" y="1278" text-anchor="middle" font-size="10" fill="#2C5282">convergence[] (121个点: 第0代=贪心基线)</text>

  <!-- ===== 右侧面板 ===== -->
  <rect x="810" y="85" width="220" height="195" rx="8" fill="url(#gside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="920" y="108" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">算法参数</text>
  <line x1="830" y1="115" x2="1010" y2="115" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="830" y="133" font-size="11" fill="#553C9A">种群大小: 60</text>
  <text x="830" y="150" font-size="11" fill="#553C9A">迭代代数: 120</text>
  <text x="830" y="167" font-size="11" fill="#553C9A">精英保留: 6 (Pop×10%)</text>
  <text x="830" y="184" font-size="11" fill="#553C9A">锦标赛 k: 3</text>
  <text x="830" y="201" font-size="11" fill="#553C9A">交叉率 P_c: 0.9</text>
  <text x="830" y="218" font-size="11" fill="#553C9A">基础变异率: 0.15</text>
  <text x="830" y="235" font-size="11" fill="#553C9A">自适应放大: ×3 (10代无改善)</text>
  <text x="830" y="252" font-size="11" fill="#553C9A">贪心种子: 4 + 扰动8</text>
  <text x="830" y="269" font-size="11" fill="#553C9A">收敛点数: 121</text>

  <rect x="810" y="295" width="220" height="165" rx="8" fill="url(#gside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="920" y="318" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">编码方式</text>
  <line x1="830" y1="325" x2="1010" y2="325" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="830" y="344" font-size="11" fill="#553C9A" font-weight="bold">一单到底 (one_order):</text>
  <text x="830" y="359" font-size="10" fill="#6B46C1">整数编码 [3, 0, 2, 1, ...]</text>
  <text x="830" y="373" font-size="10" fill="#6B46C1">订单 i → AGV assignment[i]</text>
  <text x="830" y="387" font-size="10" fill="#6B46C1">编码长度 = K (订单数)</text>
  <text x="830" y="405" font-size="11" fill="#553C9A" font-weight="bold">FJSP穿插 (fjsp):</text>
  <text x="830" y="420" font-size="10" fill="#6B46C1">双层编码 MS + OS</text>
  <text x="830" y="434" font-size="10" fill="#6B46C1">MS: 任务→AGV分配</text>
  <text x="830" y="448" font-size="10" fill="#6B46C1">OS: 任务执行优先级</text>

  <rect x="810" y="475" width="220" height="125" rx="8" fill="url(#gside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="920" y="498" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">适应度函数 (字典序元组)</text>
  <line x1="830" y1="505" x2="1010" y2="505" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="830" y="523" font-size="10" fill="#6B46C1">① makespan (第一优先级)</text>
  <text x="830" y="538" font-size="10" fill="#6B46C1">② tardiness (超时惩罚)</text>
  <text x="830" y="553" font-size="10" fill="#6B46C1">③ imbalance (负载均衡)</text>
  <text x="830" y="568" font-size="10" fill="#6B46C1">④ distance (行驶距离)</text>
  <text x="830" y="583" font-size="10" fill="#6B46C1">⑤ violations (硬约束)</text>

  <rect x="810" y="615" width="220" height="125" rx="8" fill="url(#gside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="920" y="638" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">仿真引擎 simulate()</text>
  <line x1="830" y1="645" x2="1010" y2="645" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="830" y="663" font-size="10" fill="#6B46C1">订单展开为任务链</text>
  <text x="830" y="678" font-size="10" fill="#6B46C1">空载: |当前位置-取料点|</text>
  <text x="830" y="693" font-size="10" fill="#6B46C1">负载: |取料点-卸料点|</text>
  <text x="830" y="708" font-size="10" fill="#6B46C1">曼哈顿距离 / AGV速度</text>
  <text x="830" y="723" font-size="10" fill="#6B46C1">输出5项指标</text>

  <!-- 图例 -->
  <rect x="810" y="755" width="220" height="150" rx="8" fill="#FFFFFF" stroke="#CBD5E0" stroke-width="1" filter="url(#sh)"/>
  <text x="920" y="778" text-anchor="middle" font-size="13" font-weight="bold" fill="#4A5568">图例</text>
  <line x1="830" y1="785" x2="1010" y2="785" stroke="#CBD5E0" stroke-width="0.5"/>
  <rect x="830" y="795" width="22" height="12" rx="3" fill="url(#gs)" stroke="#3182CE" stroke-width="1"/>
  <text x="860" y="805" font-size="10" fill="#4A5568">输入/输出</text>
  <rect x="830" y="812" width="22" height="12" rx="3" fill="url(#gi)" stroke="#38A169" stroke-width="1"/>
  <text x="860" y="822" font-size="10" fill="#4A5568">初始化操作</text>
  <rect x="830" y="829" width="22" height="12" rx="3" fill="url(#ge)" stroke="#DD6B20" stroke-width="1"/>
  <text x="860" y="839" font-size="10" fill="#4A5568">评估操作</text>
  <rect x="830" y="846" width="22" height="12" rx="3" fill="url(#go)" stroke="#E53E3E" stroke-width="1"/>
  <text x="860" y="856" font-size="10" fill="#4A5568">遗传操作</text>
  <rect x="830" y="863" width="22" height="12" rx="3" fill="url(#gd)" stroke="#D69E2E" stroke-width="1"/>
  <text x="860" y="873" font-size="10" fill="#4A5568">判断分支</text>
  <line x1="830" y1="890" x2="852" y2="890" stroke="#3182CE" stroke-width="1.5" stroke-dasharray="5,3"/>
  <text x="860" y="894" font-size="10" fill="#4A5568">迭代回路</text>

  <text x="470" y="1310" text-anchor="middle" font-size="10" fill="#A0AEC0" font-style="italic">图 3  改进遗传算法 (IGA) 流程图 — 贪心种子注入 + 均匀交叉 + 自适应变异 + 精英保留</text>
</svg>'''


# ==================== PSO 流程图 v2 ====================
PSO_SVG = r'''<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1100 1500" font-family="'Microsoft YaHei','SimHei','Arial',sans-serif">
  <defs>
    <marker id="a" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#4A5568"/></marker>
    <marker id="ag" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#38A169"/></marker>
    <marker id="ab" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#3182CE"/></marker>
    <marker id="ap" viewBox="0 0 12 12" refX="10" refY="6" markerWidth="8" markerHeight="8" orient="auto"><path d="M0,0 L12,6 L0,12 z" fill="#805AD5"/></marker>
    <linearGradient id="ps" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#EBF8FF"/><stop offset="100%" style="stop-color:#BEE3F8"/></linearGradient>
    <linearGradient id="pi" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#F0FFF4"/><stop offset="100%" style="stop-color:#C6F6D5"/></linearGradient>
    <linearGradient id="pe" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFF5F0"/><stop offset="100%" style="stop-color:#FEEBC8"/></linearGradient>
    <linearGradient id="po" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFF8F8"/><stop offset="100%" style="stop-color:#FED7D7"/></linearGradient>
    <linearGradient id="pu" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFFAF0"/><stop offset="100%" style="stop-color:#FEEBC8"/></linearGradient>
    <linearGradient id="pd" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FFFFF0"/><stop offset="100%" style="stop-color:#FEFCE8"/></linearGradient>
    <linearGradient id="pout" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#EBF8FF"/><stop offset="100%" style="stop-color:#BEE3F8"/></linearGradient>
    <linearGradient id="pside" x1="0%" y1="0%" x2="0%" y2="100%"><stop offset="0%" style="stop-color:#FAF5FF"/><stop offset="100%" style="stop-color:#E9D8FD"/></linearGradient>
    <filter id="sh"><feGaussianBlur in="SourceAlpha" stdDeviation="2"/><feOffset dx="1" dy="2"/><feComponentTransfer><feFuncA type="linear" slope="0.12"/></feComponentTransfer><feMerge><feMergeNode/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <rect width="1100" height="1500" fill="#F7FAFC"/>

  <text x="480" y="38" text-anchor="middle" font-size="22" font-weight="bold" fill="#1A202C">粒子群优化算法 (PSO) 流程图</text>
  <text x="480" y="60" text-anchor="middle" font-size="13" fill="#718096">Particle Swarm Optimization for Multi-AGV Scheduling</text>

  <!-- 布局说明: 主流程x=480, 左侧迭代回路x=100-220, 右侧面板x=830+ -->

  <!-- 1. 输入 -->
  <rect x="320" y="85" width="320" height="46" rx="23" fill="url(#ps)" stroke="#3182CE" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="113" text-anchor="middle" font-size="15" font-weight="bold" fill="#2C5282">输入: 订单集 K, AGV位姿 M, 参数</text>
  <line x1="480" y1="131" x2="480" y2="162" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 2. 贪心基线 -->
  <rect x="290" y="162" width="380" height="58" rx="6" fill="url(#pi)" stroke="#38A169" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="184" text-anchor="middle" font-size="14" font-weight="bold" fill="#22543D">贪心基线求解 (Greedy Baseline)</text>
  <text x="480" y="202" text-anchor="middle" font-size="11" fill="#276749">按优先级排序 → 逐个分配给完成最早的AGV</text>
  <text x="480" y="214" text-anchor="middle" font-size="10" fill="#276749">输出: greedy_assignment, greedy_makespan</text>
  <line x1="480" y1="220" x2="480" y2="248" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 3. 粒子群初始化 -->
  <rect x="240" y="248" width="480" height="105" rx="6" fill="url(#pi)" stroke="#38A169" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="270" text-anchor="middle" font-size="14" font-weight="bold" fill="#22543D">粒子群初始化 (Pop = 60, K x M 实数矩阵)</text>
  <line x1="280" y1="278" x2="680" y2="278" stroke="#38A169" stroke-width="0.5" opacity="0.4"/>
  <text x="480" y="296" text-anchor="middle" font-size="11" fill="#276749">粒子 0: 默认贪心解 (one-hot softmax 向量)</text>
  <text x="480" y="312" text-anchor="middle" font-size="11" fill="#276749">粒子 1~3: 交货期/权重/随机排序的贪心解</text>
  <text x="480" y="328" text-anchor="middle" font-size="11" fill="#276749">粒子 4~15: 贪心解的 15% 概率扰动变体</text>
  <text x="480" y="342" text-anchor="middle" font-size="10" fill="#276749">剩余: 均匀随机 + softmax 归一化</text>
  <line x1="480" y1="353" x2="480" y2="381" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 4. 解码与评估 -->
  <rect x="240" y="381" width="480" height="82" rx="6" fill="url(#pe)" stroke="#DD6B20" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="403" text-anchor="middle" font-size="14" font-weight="bold" fill="#7B341E">解码 &amp; 适应度评估</text>
  <line x1="280" y1="410" x2="680" y2="410" stroke="#DD6B20" stroke-width="0.5" opacity="0.4"/>
  <text x="480" y="428" text-anchor="middle" font-size="11" fill="#9C4221">解码: argmax(particle[i]) → assignment[i] (每行取最大概率对应AGV)</text>
  <text x="480" y="443" text-anchor="middle" font-size="11" fill="#9C4221">评估: simulate(assignment) → fitness(sim_result)</text>
  <text x="480" y="458" text-anchor="middle" font-size="10" fill="#9C4221">字典序元组比较 (同IGA): (makespan, tardiness, ...)</text>
  <line x1="480" y1="463" x2="480" y2="491" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 5. 更新pbest/gbest + 记录收敛 -->
  <rect x="260" y="491" width="440" height="95" rx="6" fill="url(#pu)" stroke="#D69E2E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="514" text-anchor="middle" font-size="14" font-weight="bold" fill="#744210">更新个体最优 pbest &amp; 全局最优 gbest</text>
  <line x1="300" y1="521" x2="660" y2="521" stroke="#D69E2E" stroke-width="0.5" opacity="0.4"/>
  <text x="480" y="539" text-anchor="middle" font-size="11" fill="#975A16">pbest[i]: 若当前适应度 &lt; pbest_score[i], 更新个体历史最优</text>
  <text x="480" y="555" text-anchor="middle" font-size="11" fill="#975A16">gbest: 若当前适应度 &lt; global_best_score, 更新全局最优</text>
  <text x="480" y="571" text-anchor="middle" font-size="11" fill="#975A16">记录 convergence[gen] = gbest 对应的 makespan</text>
  <text x="480" y="583" text-anchor="middle" font-size="10" fill="#975A16">第0代 = greedy_makespan</text>
  <line x1="480" y1="586" x2="480" y2="616" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>

  <!-- 6. 判断: gen ≥ 120 -->
  <polygon points="480,616 620,661 480,706 340,661" fill="url(#pd)" stroke="#D69E2E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="655" text-anchor="middle" font-size="13" font-weight="bold" fill="#744210">gen ≥ 120?</text>
  <text x="480" y="671" text-anchor="middle" font-size="10" fill="#975A16">(达到最大迭代代数)</text>

  <!-- 是 → 输出 -->
  <line x1="480" y1="706" x2="480" y2="736" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>
  <text x="497" y="725" font-size="12" font-weight="bold" fill="#38A169">是</text>

  <!-- 输出 -->
  <rect x="290" y="736" width="380" height="68" rx="6" fill="url(#pout)" stroke="#3182CE" stroke-width="1.5" filter="url(#sh)"/>
  <text x="480" y="759" text-anchor="middle" font-size="14" font-weight="bold" fill="#2C5282">输出最优调度方案</text>
  <text x="480" y="777" text-anchor="middle" font-size="11" fill="#2C5282">makespan, tardiness, load_imbalance, gantt, agv_routes</text>
  <text x="480" y="793" text-anchor="middle" font-size="10" fill="#2C5282">convergence[] (121个点: 第0代=贪心基线)</text>

  <!-- 否 → 左侧迭代回路 -->
  <line x1="340" y1="661" x2="200" y2="661" stroke="#3182CE" stroke-width="1.5"/>
  <text x="270" y="654" text-anchor="middle" font-size="12" font-weight="bold" fill="#3182CE">否</text>

  <!-- 左侧: 速度更新 (下移45px, 与输出模块拉开间距) -->
  <rect x="50" y="850" width="420" height="70" rx="6" fill="url(#po)" stroke="#E53E3E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="260" y="871" text-anchor="middle" font-size="14" font-weight="bold" fill="#9B2C2C">速度更新 (Velocity Update)</text>
  <line x1="80" y1="878" x2="440" y2="878" stroke="#E53E3E" stroke-width="0.5" opacity="0.3"/>
  <text x="260" y="896" text-anchor="middle" font-size="11" fill="#C53030" font-family="'Consolas','Courier New',monospace">v = w*v + c1*r1*(pbest-x) + c2*r2*(lbest-x)</text>
  <text x="260" y="912" text-anchor="middle" font-size="10" fill="#C53030">w: 0.9→0.3 | c1=c2=1.8 | r1,r2 ~ U(0,1)</text>

  <!-- 向下箭头 -->
  <line x1="200" y1="661" x2="200" y2="850" stroke="#3182CE" stroke-width="1.5" marker-end="url(#ab)"/>

  <!-- 左侧: 位置更新 -->
  <line x1="260" y1="920" x2="260" y2="950" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>
  <rect x="60" y="950" width="400" height="65" rx="6" fill="url(#po)" stroke="#E53E3E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="260" y="971" text-anchor="middle" font-size="14" font-weight="bold" fill="#9B2C2C">位置更新 + softmax 归一化</text>
  <line x1="90" y1="978" x2="430" y2="978" stroke="#E53E3E" stroke-width="0.5" opacity="0.3"/>
  <text x="260" y="996" text-anchor="middle" font-size="11" fill="#C53030" font-family="'Consolas','Courier New',monospace">x[i][k] += v[i][k]  →  x[i] = softmax(x[i])</text>
  <text x="260" y="1009" text-anchor="middle" font-size="10" fill="#C53030">每行 softmax 归一化, 维持概率语义</text>

  <!-- 左侧: 环形邻域 -->
  <line x1="260" y1="1015" x2="260" y2="1050" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>
  <rect x="70" y="1050" width="380" height="65" rx="6" fill="url(#pu)" stroke="#D69E2E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="260" y="1071" text-anchor="middle" font-size="14" font-weight="bold" fill="#744210">环形邻域拓扑 (Ring, r=2)</text>
  <line x1="100" y1="1078" x2="420" y2="1078" stroke="#D69E2E" stroke-width="0.5" opacity="0.4"/>
  <text x="260" y="1096" text-anchor="middle" font-size="11" fill="#975A16">邻居 = {(i-2)%P, (i-1)%P, (i+1)%P, (i+2)%P}</text>
  <text x="260" y="1109" text-anchor="middle" font-size="10" fill="#975A16">local_best = 邻居中 pbest 最优的粒子</text>

  <!-- 左侧: 高斯扰动 -->
  <line x1="260" y1="1115" x2="260" y2="1145" stroke="#4A5568" stroke-width="1.5" marker-end="url(#a)"/>
  <rect x="50" y="1145" width="420" height="65" rx="6" fill="url(#pu)" stroke="#D69E2E" stroke-width="1.5" filter="url(#sh)"/>
  <text x="260" y="1166" text-anchor="middle" font-size="14" font-weight="bold" fill="#744210">高斯扰动 (每5代, σ=0.1)</text>
  <line x1="80" y1="1173" x2="440" y2="1173" stroke="#D69E2E" stroke-width="0.5" opacity="0.4"/>
  <text x="260" y="1191" text-anchor="middle" font-size="11" fill="#975A16">if gen%5==0: 对非 gbest 粒子施加 N(0, 0.1) 扰动</text>
  <text x="260" y="1204" text-anchor="middle" font-size="10" fill="#975A16">扰动后重新 softmax 归一化, 避免早熟收敛</text>

  <!-- 从高斯扰动回到解码评估 (紫色虚线, 统一虚线风格) -->
  <line x1="260" y1="1210" x2="260" y2="1235" stroke="#805AD5" stroke-width="1.5" stroke-dasharray="6,3"/>
  <line x1="260" y1="1235" x2="730" y2="1235" stroke="#805AD5" stroke-width="1.5" stroke-dasharray="6,3"/>
  <line x1="730" y1="1235" x2="730" y2="422" stroke="#805AD5" stroke-width="1.5" stroke-dasharray="6,3"/>
  <line x1="730" y1="422" x2="720" y2="422" stroke="#805AD5" stroke-width="1.5" marker-end="url(#ap)" stroke-dasharray="6,3"/>
  <text x="560" y="1228" text-anchor="middle" font-size="12" font-weight="bold" fill="#805AD5">下一代迭代 (gen++)</text>

  <!-- ===== 右侧面板 ===== -->
  <rect x="830" y="85" width="220" height="195" rx="8" fill="url(#pside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="940" y="108" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">算法参数</text>
  <line x1="850" y1="115" x2="1030" y2="115" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="850" y="133" font-size="11" fill="#553C9A">种群大小: 60</text>
  <text x="850" y="150" font-size="11" fill="#553C9A">迭代代数: 120</text>
  <text x="850" y="167" font-size="11" fill="#553C9A">惯性权重 w: 0.9 → 0.3</text>
  <text x="850" y="184" font-size="11" fill="#553C9A">学习因子 c1=c2: 1.8</text>
  <text x="850" y="201" font-size="11" fill="#553C9A">环形邻域半径 r: 2</text>
  <text x="850" y="218" font-size="11" fill="#553C9A">高斯扰动 σ: 0.1 (每5代)</text>
  <text x="850" y="235" font-size="11" fill="#553C9A">贪心种子: 4 + 扰动12</text>
  <text x="850" y="252" font-size="11" fill="#553C9A">收敛点数: 121</text>
  <text x="850" y="269" font-size="11" fill="#553C9A">非gbest粒子才扰动</text>

  <rect x="830" y="295" width="220" height="170" rx="8" fill="url(#pside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="940" y="318" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">连续松弛编码</text>
  <line x1="850" y1="325" x2="1030" y2="325" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="850" y="344" font-size="11" fill="#553C9A" font-weight="bold">one_order 模式:</text>
  <text x="850" y="359" font-size="10" fill="#6B46C1">K×M 实数矩阵</text>
  <text x="850" y="373" font-size="10" fill="#6B46C1">x[i] = softmax([p0..pM-1])</text>
  <text x="850" y="387" font-size="10" fill="#6B46C1">解码: argmax(x[i]) → AGV</text>
  <text x="850" y="405" font-size="11" fill="#553C9A" font-weight="bold">FJSP 模式:</text>
  <text x="850" y="420" font-size="10" fill="#6B46C1">MS: N维 → argmax → AGV分配</text>
  <text x="850" y="434" font-size="10" fill="#6B46C1">OS: N维 → 排序 → 优先级</text>
  <text x="850" y="448" font-size="10" fill="#6B46C1">拓扑排序解码 (保工序约束)</text>
  <text x="850" y="462" font-size="10" fill="#6B46C1">编码长度 = N (总任务数 ≈ 3~4K)</text>

  <rect x="830" y="480" width="220" height="145" rx="8" fill="url(#pside)" stroke="#805AD5" stroke-width="1" filter="url(#sh)"/>
  <text x="940" y="503" text-anchor="middle" font-size="13" font-weight="bold" fill="#44337A">速度更新公式</text>
  <line x1="850" y1="510" x2="1030" y2="510" stroke="#805AD5" stroke-width="0.5" opacity="0.4"/>
  <text x="850" y="528" font-size="10" fill="#6B46C1" font-family="'Consolas','Courier New',monospace">v = w·v</text>
  <text x="850" y="543" font-size="10" fill="#6B46C1" font-family="'Consolas','Courier New',monospace">  + c1·r1·(pbest - x)</text>
  <text x="850" y="558" font-size="10" fill="#6B46C1" font-family="'Consolas','Courier New',monospace">  + c2·r2·(lbest - x)</text>
  <line x1="850" y1="568" x2="1030" y2="568" stroke="#805AD5" stroke-width="0.5" opacity="0.3"/>
  <text x="850" y="585" font-size="10" fill="#6B46C1">w: 惯性 (探索→开发)</text>
  <text x="850" y="600" font-size="10" fill="#6B46C1">c1: 认知 (自身经验)</text>
  <text x="850" y="615" font-size="10" fill="#6B46C1">c2: 社会 (邻域经验)</text>

  <rect x="830" y="640" width="220" height="120" rx="8" fill="#FFF5F5" stroke="#FC8181" stroke-width="1" filter="url(#sh)"/>
  <text x="940" y="663" text-anchor="middle" font-size="13" font-weight="bold" fill="#C53030">FJSP 负优化现象</text>
  <line x1="850" y1="670" x2="1030" y2="670" stroke="#FC8181" stroke-width="0.5" opacity="0.4"/>
  <text x="850" y="688" font-size="10" fill="#C53030">FJSP 模式下约50%测试</text>
  <text x="850" y="703" font-size="10" fill="#C53030">PSO 结果劣于贪心基线</text>
  <text x="850" y="721" font-size="10" fill="#C53030">原因: 连续空间微小移动</text>
  <text x="850" y="736" font-size="10" fill="#C53030">→ 离散解剧烈跳变</text>
  <text x="850" y="751" font-size="10" fill="#C53030">→ 破坏优质解结构</text>

  <rect x="830" y="775" width="220" height="145" rx="8" fill="#FFFFFF" stroke="#CBD5E0" stroke-width="1" filter="url(#sh)"/>
  <text x="940" y="798" text-anchor="middle" font-size="13" font-weight="bold" fill="#4A5568">图例</text>
  <line x1="850" y1="805" x2="1030" y2="805" stroke="#CBD5E0" stroke-width="0.5"/>
  <rect x="850" y="815" width="22" height="12" rx="3" fill="url(#ps)" stroke="#3182CE" stroke-width="1"/>
  <text x="880" y="825" font-size="10" fill="#4A5568">输入/输出</text>
  <rect x="850" y="832" width="22" height="12" rx="3" fill="url(#pi)" stroke="#38A169" stroke-width="1"/>
  <text x="880" y="842" font-size="10" fill="#4A5568">初始化操作</text>
  <rect x="850" y="849" width="22" height="12" rx="3" fill="url(#pe)" stroke="#DD6B20" stroke-width="1"/>
  <text x="880" y="859" font-size="10" fill="#4A5568">评估操作</text>
  <rect x="850" y="866" width="22" height="12" rx="3" fill="url(#po)" stroke="#E53E3E" stroke-width="1"/>
  <text x="880" y="876" font-size="10" fill="#4A5568">PSO核心操作</text>
  <rect x="850" y="883" width="22" height="12" rx="3" fill="url(#pu)" stroke="#D69E2E" stroke-width="1"/>
  <text x="880" y="893" font-size="10" fill="#4A5568">更新/邻域操作</text>
  <line x1="850" y1="912" x2="872" y2="912" stroke="#805AD5" stroke-width="1.5" stroke-dasharray="5,3"/>
  <text x="880" y="916" font-size="10" fill="#4A5568">迭代回路</text>

  <text x="480" y="1310" text-anchor="middle" font-size="10" fill="#A0AEC0" font-style="italic">图 4  粒子群优化算法 (PSO) 流程图 — 连续松弛编码 + softmax解码 + 环形邻域 + 高斯扰动</text>
</svg>'''


def svg_to_png(svg_path, png_path):
    js_code = f'''const sharp = require('d:\\\\our_web\\\\node_modules\\\\sharp');
const fs = require('fs');
const svg = fs.readFileSync('{svg_path.replace(chr(92), chr(92)*2)}');
sharp(svg, {{density: 300}}).png().toFile('{png_path.replace(chr(92), chr(92)*2)}')
  .then(i=>console.log('OK:',JSON.stringify(i)))
  .catch(e=>console.error('ERR:',e.message));'''
    js_path = os.path.join(os.path.dirname(__file__), '_tmp_svg2png.js')
    with open(js_path, 'w', encoding='utf-8') as f:
        f.write(js_code)
    result = subprocess.run(['node', js_path], capture_output=True, text=True)
    print(result.stdout.strip())
    if result.stderr:
        print("ERR:", result.stderr.strip())


if __name__ == '__main__':
    work = r'd:\our_web\code'

    iga_svg = os.path.join(work, 'iga_v2.svg')
    with open(iga_svg, 'w', encoding='utf-8') as f:
        f.write(IGA_SVG)
    svg_to_png(iga_svg, r'd:\our_web\docs\建模理论与仿真技术\iga_flowchart.png')

    pso_svg = os.path.join(work, 'pso_v2.svg')
    with open(pso_svg, 'w', encoding='utf-8') as f:
        f.write(PSO_SVG)
    svg_to_png(pso_svg, r'd:\our_web\docs\建模理论与仿真技术\pso_flowchart.png')

    import shutil
    shutil.copy2(r'd:\our_web\docs\建模理论与仿真技术\iga_flowchart.png', r'd:\our_web\docs\优化技术\iga_flowchart.png')
    shutil.copy2(r'd:\our_web\docs\建模理论与仿真技术\pso_flowchart.png', r'd:\our_web\docs\优化技术\pso_flowchart.png')
    print("Done!")
