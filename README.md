# 校慧伴 — 基于多智能体的个性化高等教育学习平台

多智能体协作的自适应学习系统（课程主题：**《计算机网络》**），包含对话式学习画像、智能辅导、资源生成、路径规划和效果评估五大 Agent。

## v3.3：图文课程讲义库（文字+图片为主）

- **23 篇内置图文讲义**（侧边栏"课程讲义"）：每个知识点一篇结构化讲义——本节定位 → 核心概念表 → 原理详解 → SVG 图解 → 典型例题（贴合期末/考研计算题带解析）→ 易错点与考点 → 关联知识点跳转，共约 3 万字 + **18 张手绘 SVG 示意图**（三次握手/四次挥手时序、拥塞窗口演化曲线、CRC 长除法、子网划分、滑动窗口对比、DNS 递归迭代解析等）。离线可用、不依赖 API，git 可版本化。
- **学习闭环联动**：讲义页左侧目录按章节分组并叠加掌握状态点（复用知识图谱状态聚合）；阅读自动写入学习足迹（喂画像/评估）；支持"去问 AI"（预填问题）、"纳入复习计划"（幂等创建 SM-2 计划）、"标记已学"；知识图谱节点侧栏新增"查看讲义"入口。
- **讲义成为 RAG 权威语料**：ChromaDB 知识库改为直接灌入讲义分块（`course_lecture`，不再逐条调 LLM 生成——启动秒级完成、离线可跑），带内容版本号自动检测更新重灌；答疑事实校验的检索范围切换为讲义语料。
- **资源体系聚焦图文**：移除"视频脚本"资源类型（AI 生成与展示全线收窄为文档/题目/思维导图/代码/拓展阅读 5 类），清理历史测试残留数据。

## v3.2：核心学习闭环打通

- **真流式答疑**：辅导回答改为 LLM token 级真流式输出（首字延迟从"整段生成完"降到首 token），分类/RAG 校验在答案后按原格式推送，记忆提取与复习计划等尾部副作用不变。
- **知识图谱可视化**（侧边栏"知识图谱"）：23 个知识点按章节分层布局、前置依赖箭头连线，节点颜色叠加学习状态（已掌握/学习中+保持率/薄弱/未学，聚合复习计划、易错记忆与画像数据）；点击节点可"去问 AI"（自动预填问题）或"生成学习资源"。
- **学习路径可交互**：路径详情中每步可"设为当前 / 标记完成"，完成后该步知识点**自动纳入遗忘曲线复习计划**并写入学习足迹，进度自动重算。
- **复习 AI 快速自测**：复习弹窗新增"出道题考考我"——AI 生成该知识点自测题（缓存量用），用户回忆后揭晓参考答案、自评答对/答错，结果直接反馈 SM-2 调整复习节奏。
- **长期记忆管理**：学习画像页新增记忆库卡片（类型标签/摘要/回忆次数），支持展开全文（会员权益）与归档。
- **评估增强**：修复报告正文存储 bug；新增"下一步行动"（P1/P2 优先级清单）渲染；评估输入纳入遗忘曲线数据（到期数/已掌握数/平均保持率），报告升级为"行为 + 记忆保持率"综合分析。

## 核心亮点：长期记忆 + 遗忘曲线复习

- **长期记忆（储存 → 按需提取 → 渐进式披露）**：辅导对话结束后，AI 自动从问答中提取值得记住的内容
  （知识点 / 易错点 / 个人情况 / 偏好）存入长期记忆库；每轮新对话开始时按当前问题做混合检索
  （ChromaDB 语义相似 + 关键词命中 + 重要度/时间加权），只把最相关的记忆注入上下文。
  注入采用**渐进式披露**：默认只给 L1 一句话摘要，与问题强相关的记忆才展开 L3 完整内容，兼顾个性化与上下文长度。
  对话中可见 `💭 已回忆起 N 条相关记忆` / `🧠 已存入长期记忆` 标记。
- **遗忘曲线复习（艾宾浩斯 + SM-2 间隔重复算法）**：每次学到新知识点（对话答疑 / 生成练习题）自动建立复习计划，
  首次复习在 1 天后，之后按 SM-2 递增（1 → 3 → 6 → 间隔×难度系数）；复习自评"想不起来"则间隔重置、
  连续通过且间隔 ≥30 天判定掌握。**对话内定时提醒**：知识点到期后，下次对话开头自动推送复习提醒
  （含距上次学习天数与当前记忆保持率，同一用户每天至多提醒一次）。
- **复习中心页面**：统计卡（今日待复习 / 平均记忆保持率 / 学习中 / 已掌握）、
  ECharts 遗忘曲线（R = e^(-t/S)，对比"当前衰减 vs 复习后预期"）、未来 7 天到期分布、
  待复习清单（保持率进度条 + 逾期标记），复习弹窗按 **提示一（关键词）→ 提示二（结构要点）→ 完整答案** 三层逐级披露，
  最后自评（完全记得 / 有点模糊 / 想不起来）反馈给 SM-2 调整下次复习时间。

## 商业模式：免费增值 + 会员订阅

**核心付费点：学习足迹分析 + 长期记忆容量。** 平台持续记录学生的每一次学习行为（对话、查看资源、测验、生成资源、登录打卡），
沉淀为个人学习轨迹；**会员解锁全时段足迹分析与不限量长期记忆**，让"看不见的努力"变成可量化、可回看的数据资产。

### 权益矩阵

| 能力 | 免费版 | 会员版 |
|---|---|---|
| 每日 AI 对话 | 20 次 | 不限次 |
| 每日资源生成 | 5 次 | 不限次 |
| 学习足迹回溯 | 最近 7 天 | 最近 365 天 |
| 学习热力图 | 近 7 天卡片 | GitHub 风格全年网格 + 强度分级 |
| 学习时段分布 | 不开放 | 24 小时活跃分布 |
| 活跃时间线 | 最近 5 条 | 最近 200 条 |
| 月度活跃趋势 | 不开放 | 近 12 个月 |
| **长期记忆容量** | 20 条（超出 LRU 归档） | 不限 |
| **对话内复习提醒** | 每次最多 3 条 | 完整到期清单 |
| **遗忘曲线对比分析** | 仅当前衰减曲线 | 复习前后对比 |
| **记忆库全文导出** | 不开放 | 支持 |

**套餐**：月度 ¥19 / 季度 ¥49 / 年度 ¥159；
**学生认证价**（校园邮箱 `.edu` / `.edu.cn` 认证后自动生效）：月度 ¥12 / 季度 ¥33 / 年度 ¥99。

### 增长玩法：打卡赚会员 + 邀请返利

- **连续打卡奖励**：登录即打卡，连续 3 天 → +1 天会员、7 天 → +3 天、15 天 → +7 天、30 天 → +15 天（每档幂等发放一次，`membership_rewards` 唯一约束防重）。
- **邀请返利**：每位用户有专属 8 位邀请码，好友注册时填写，双方各得 3 天会员；Member 页一键复制邀请码、查看已邀请人数与奖励流水。

### 订单与支付

- **支付**：演示环境为**模拟支付**（下单 → 确认支付 → 立即开通），未接入真实网关；
  生产替换点在 `app/services/membership.py::pay_order()`（需补验签 + 幂等 + 异步回调）。
  待支付订单 **15 分钟惰性超时**自动取消（查询/下单/支付时顺手清理，无需定时任务）。
- **激活码**：原子占用防并发双花（`UPDATE ... WHERE used_by IS NULL`）。
  演示激活码：`XHB-DEMO-MONTH`、`XHB-DEMO-YEAR`、`XHB2026`。

**数据模型**：`member_plans`（套餐，含 `student_price_cents` 学生价）、`member_orders`（订单）、`redeem_codes`（激活码）、
`membership_rewards`（打卡/邀请奖励流水）、`users` 表扩展 `member_level` / `member_expire_at` / `member_updated_at` /
`email` + `student_verified_at`（学生认证）/ `invite_code` + `referred_by`（邀请链路）
（老库启动时 `upgrade_schema` 自动 ALTER 补列）。

**配额可视化**：`GET /api/membership/usage` 返回今日对话/资源生成/记忆容量用量；
免费用户在页头（对话剩余角标）与对话页（额度进度条）常驻可见，用尽自动引导升级。

## 技术栈

| 层 | 技术 |
|---|---|
| 前端 | Vue 3 + Vite + Element Plus + ECharts + Pinia |
| 后端 | FastAPI + SQLAlchemy + ChromaDB |
| 数据库 | SQLite（开发默认）/ MySQL 8.0+（生产可选） |
| 向量库 | ChromaDB（本地持久化） |
| 主 LLM | DeepSeek API（兼容 OpenAI 格式，文本生成） |

## 第三方组件及开源协议

本项目使用以下开源组件（标注来源及协议）：

| 组件 | 用途 | 协议 | 来源 |
|---|---|---|---|
| Vue 3 | 前端框架 | MIT | https://vuejs.org |
| Vite | 构建工具 | MIT | https://vitejs.dev |
| Element Plus | UI 组件库 | MIT | https://element-plus.org |
| ECharts | 图表库 | Apache-2.0 | https://echarts.apache.org |
| Pinia | 状态管理 | MIT | https://pinia.vuejs.org |
| markdown-it | Markdown 渲染 | MIT | https://github.com/markdown-it/markdown-it |
| highlight.js | 代码高亮 | BSD-3-Clause | https://highlightjs.org |
| FastAPI | 后端框架 | MIT | https://fastapi.tiangolo.com |
| SQLAlchemy | ORM | MIT | https://www.sqlalchemy.org |
| PyMySQL | MySQL 驱动 | MIT | https://github.com/PyMySQL/PyMySQL |
| ChromaDB | 向量数据库 | Apache-2.0 | https://www.trychroma.com |
| httpx | HTTP 客户端 | BSD-3-Clause | https://www.python-httpx.org |
| PyJWT | JWT | MIT | https://github.com/jpadilla/pyjwt |
| python-docx | Word 解析/导出 | MIT | https://python-docx.readthedocs.io |
| python-pptx | PPT 解析 | MIT | https://python-pptx.readthedocs.io |
| PyMuPDF | PDF 解析 | AGPL-3.0 | https://pymupdf.readthedocs.io |
| pdfplumber | PDF 解析（备选） | MIT | https://github.com/jsvine/pdfplumber |

> 注：PyMuPDF 采用 AGPL-3.0 协议，若用于闭源商业产品需购买商业授权或替换为其他 PDF 解析库；本项目为演示用途，遵守其协议要求。

## 前置条件

- Python 3.10+
- Node.js 18+
- MySQL 8.0+

## 快速启动

### 1. 克隆仓库

```bash
git clone https://github.com/jinxuan7983-afk/xiaohuiban.git
cd xiaohuiban
```

### 2. 后端

```bash
cd xiaohuiban-backend

# 创建虚拟环境
python -m venv venv
# Windows
venv\Scripts\activate
# Linux/macOS
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 配置环境变量（见下方 .env 示例）
cp .env.example .env  # 或手动创建

# 启动
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 3. 前端

```bash
cd xiaohuiban-web

npm install

npm run dev
```

前端默认运行在 `http://localhost:5173`，后端 API 文档在 `http://localhost:8000/docs`。

## 环境变量

在 `xiaohuiban-backend/` 下创建 `.env` 文件：

```env
# 数据库（开发用 SQLite，生产可切 MySQL）
DATABASE_URL=sqlite:///./xiaohuiban.db
# DATABASE_URL=mysql+pymysql://root:your_password@localhost:3306/xiaohuiban?charset=utf8mb4

# DeepSeek API
DEEPSEEK_API_KEY=sk-xxxxxxxxxxxxxxxx
DEEPSEEK_MODEL=deepseek-v4-flash

# JWT（生产环境务必更换）
JWT_SECRET=your-random-secret-key

# 存储（默认本地，可选 OSS）
STORAGE_TYPE=local
LOCAL_STORAGE_PATH=./storage/files
```

## 数据库初始化

```bash
cd xiaohuiban-backend

# 进入 Python shell
python
```

```python
from app.core.database import engine, Base
from app.models import user, profile, chat_history, learning_path, learning_record, resource

Base.metadata.create_all(bind=engine)
exit()
```

或直接启动服务，表会自动创建（开发模式下 `DEBUG=True`）。

## 项目结构

```
xiaohuiban/
├── xiaohuiban-backend/
│   ├── app/
│   │   ├── agents/          # 多智能体核心
│   │   │   ├── orchestrator.py    # 编排器
│   │   │   ├── profile_agent.py   # 画像 Agent
│   │   │   ├── tutor_agent.py     # 辅导 Agent
│   │   │   ├── resource_agents.py # 资源生成 Agent
│   │   │   ├── path_agent.py      # 路径规划 Agent
│   │   │   └── evaluation_agent.py# 效果评估 Agent
│   │   ├── api/             # REST API 路由
│   │   ├── core/            # 配置 & 数据库连接
│   │   ├── models/          # SQLAlchemy 数据模型
│   │   ├── services/        # 业务逻辑层（membership 会员 / footprint 足迹 / export 导出 /
│   │   │                    #   memory_service 长期记忆 / review_service 遗忘曲线SM-2 /
│   │   │                    #   course_knowledge 计算机网络知识图谱 …）
│   │   └── utils/           # 工具函数
│   ├── storage/             # 本地文件 & ChromaDB 持久化
│   └── requirements.txt
├── xiaohuiban-web/
│   ├── src/
│   │   ├── api/             # Axios 请求封装
│   │   ├── components/      # 通用组件
│   │   ├── views/           # 页面视图
│   │   ├── router/          # 路由配置
│   │   └── stores/          # Pinia 状态管理
│   └── package.json
└── docs/                    # 项目文档 & 任务拆解
```

## 代码走查与修复记录

详见 [`docs/代码走查报告.md`](docs/代码走查报告.md)（Standards + Spec 双轴）。本次提交前已完成的关键修复：

- **认证安全**：JWT 密钥不再硬编码于源码（未配置时进程级随机生成并告警）；`get_current_user` 校验令牌 `type==access`，refresh token 不可越权访问受保护接口；`sub` 解析缺失/非法返回 401 而非 500。
- **配额真正生效**：免费版「每日对话 20 次」「每日资源生成 5 次」此前仅在常量定义、未 enforcement，现已分别在 `/api/chat`、`/api/tutor/*` 与资源生成编排器接入；`/api/tutor` 不再绕过对话配额。
- **RAG 防污染**：辅导 Agent 的知识库校验仅检索权威种子内容（`source=llm_generated`），排除用户上传内容对置信度的跨用户污染。
- **数据正确性**：`/api/tutor/ask/sync` 此前保存助手回复恒为空（字段名 `text_answer` 应为 `answer`），已修正；`/api/footprint/track` 校验 action 白名单防伪造；上传解析移除无法解析的 `.doc`。
- **工程清理**：删除 `evaluation` 死变量、`export` 死代码、前端 `console.log` 调试残留；500 错误不再向客户端泄露内部异常文本。

新增回归测试 `tests/test_memory_review.py`（17 项：SM-2 算法流转、记忆去重合并、渐进式披露、复习 API 隔离性等），
与 `tests/test_fixes.py`（6 项）、`tests/test_unit.py`（9 项）共同构成离线可跑的测试套件；
`tests/test_agents.py`（需真实 API Key）与 `tests/test_e2e.py`（需本地后端在线）在环境不满足时自动跳过。

## API 概览

| 模块 | 路径前缀 | 说明 |
|---|---|---|
| 认证 | `/api/auth` | 登录 / 注册 / Token 刷新 |
| 画像 | `/api/profile` | 学习者画像构建与查询 |
| 对话 | `/api/chat` | 与 Agent 对话交互 |
| 资源 | `/api/resources` | 学习资源检索与生成 |
| 路径 | `/api/path` | 个性化学习路径规划 |
| 评估 | `/api/evaluation` | 学习效果评估 |
| 会员 | `/api/membership` | 套餐、下单、模拟支付、激活码、权益查询 |
| 足迹 | `/api/footprint` | 学习热力图 / 时段分布 / 时间线 / 趋势（会员权益） |
| 复习 | `/api/review` | 遗忘曲线复习：到期清单 / 计划时间线 / 统计 / 三层提示（渐进式披露）/ 自评结果（SM-2）/ 长期记忆库 |

完整文档访问 `http://localhost:8000/docs`（Swagger UI）。
