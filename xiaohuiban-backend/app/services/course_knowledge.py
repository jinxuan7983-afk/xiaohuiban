"""《计算机网络》课程知识图谱 — 单一数据源（赛题：多智能体协同需基于统一知识图谱）

本模块为 PathAgent（路径规划）和 KnowledgeSeeder（RAG 知识库向量化）的**唯一数据源**。
知识点体系参照谢希仁《计算机网络》（第8版）章节结构编排。

每个知识点字段：
- name: 知识点名称（与数据库 knowledge_graph.name 对齐）
- chapter: 章节（1-8）
- difficulty: 难度（1-5）
- category: 分类标签（用于路径规划分组）
- prerequisites: 前置依赖（知识点名称列表）
- related: 相关知识点（名称列表，用于 RAG 检索扩展）
- description: 详细描述（用于 PathAgent prompt + seeder 写入数据库）
"""

COURSE_NAME = "计算机网络"

NETWORK_KNOWLEDGE_POINTS: list[dict] = [
    # ── 第 1 章 概述 ──
    {
        "name": "计算机网络概述",
        "chapter": 1,
        "difficulty": 1,
        "category": "基础",
        "prerequisites": [],
        "related": ["网络性能指标", "分层体系结构"],
        "description": "计算机网络定义与功能、互联网的组成（边缘部分/核心部分）、电路交换/报文交换/分组交换、网络分类（LAN/MAN/WAN）",
    },
    {
        "name": "网络性能指标",
        "chapter": 1,
        "difficulty": 2,
        "category": "基础",
        "prerequisites": ["计算机网络概述"],
        "related": ["分层体系结构", "IP 协议与数据报"],
        "description": "速率与带宽、四种时延（发送/传播/处理/排队）、时延带宽积、往返时间 RTT、利用率、静默时间计算题套路",
    },
    {
        "name": "分层体系结构",
        "chapter": 1,
        "difficulty": 2,
        "category": "基础",
        "prerequisites": ["计算机网络概述"],
        "related": ["计算机网络概述", "数据链路层功能与差错检测"],
        "description": "协议/接口/服务的概念、OSI 七层模型、TCP/IP 四层模型、数据封装与解封装过程、各层传输单元（PDU）",
    },
    # ── 第 2 章 物理层 ──
    {
        "name": "物理层基础",
        "chapter": 2,
        "difficulty": 2,
        "category": "物理层",
        "prerequisites": ["分层体系结构"],
        "related": ["信道复用技术"],
        "description": "通信系统模型、码元与波特率、奈奎斯特无失真采样定理、香农信道容量公式、常用编码方式（不归零/曼彻斯特/差分曼彻斯特）",
    },
    {
        "name": "信道复用技术",
        "chapter": 2,
        "difficulty": 2,
        "category": "物理层",
        "prerequisites": ["物理层基础"],
        "related": ["物理层基础", "介质访问控制"],
        "description": "频分复用 FDM、时分复用 TDM 与统计时分复用 STDM、波分复用 WDM、码分复用 CDM/CDMA 正交编码原理",
    },
    # ── 第 3 章 数据链路层 ──
    {
        "name": "数据链路层功能与差错检测",
        "chapter": 3,
        "difficulty": 2,
        "category": "数据链路层",
        "prerequisites": ["分层体系结构"],
        "related": ["可靠传输与滑动窗口", "局域网与交换机"],
        "description": "封装成帧（字符计数/字节填充/比特填充）、透明传输、差错检测：奇偶校验、CRC 循环冗余校验（多项式除法计算）",
    },
    {
        "name": "可靠传输与滑动窗口",
        "chapter": 3,
        "difficulty": 3,
        "category": "数据链路层",
        "prerequisites": ["数据链路层功能与差错检测"],
        "related": ["TCP 可靠传输", "TCP 流量控制"],
        "description": "停止-等待协议、回退 N 帧 GBN、选择重传 SR、累计确认、滑动窗口机制、信道利用率计算",
    },
    {
        "name": "介质访问控制",
        "chapter": 3,
        "difficulty": 3,
        "category": "数据链路层",
        "prerequisites": ["数据链路层功能与差错检测", "信道复用技术"],
        "related": ["局域网与交换机"],
        "description": "信道划分介质访问控制、随机访问：ALOHA/CSMA/CSMA-CD、争用期与最小帧长、二进制指数退避算法、帧检验",
    },
    {
        "name": "局域网与交换机",
        "chapter": 3,
        "difficulty": 2,
        "category": "数据链路层",
        "prerequisites": ["介质访问控制"],
        "related": ["介质访问控制", "ARP 与 ICMP"],
        "description": "以太网帧格式（MAC 帧结构）、MAC 地址、适配器作用、交换机自学习与转发表、冲突域与广播域、VLAN 划分",
    },
    # ── 第 4 章 网络层 ──
    {
        "name": "IPv4 编址与子网划分",
        "chapter": 4,
        "difficulty": 3,
        "category": "网络层",
        "prerequisites": ["分层体系结构"],
        "related": ["IP 协议与数据报", "路由算法与路由协议"],
        "description": "IP 地址分类（A/B/C/D/E）、子网掩码与子网划分、CIDR 无分类编址、路由聚合/构成超网、IP 地址块计算题型",
    },
    {
        "name": "IP 协议与数据报",
        "chapter": 4,
        "difficulty": 3,
        "category": "网络层",
        "prerequisites": ["IPv4 编址与子网划分"],
        "related": ["IPv6 基础", "ARP 与 ICMP"],
        "description": "IPv4 数据报首部格式、TTL 生存时间、分片与重组（MF/DF 标志与片偏移）、NAT 网络地址转换原理",
    },
    {
        "name": "ARP 与 ICMP",
        "chapter": 4,
        "difficulty": 2,
        "category": "网络层",
        "prerequisites": ["IP 协议与数据报", "局域网与交换机"],
        "related": ["IP 协议与数据报", "路由算法与路由协议"],
        "description": "ARP 地址解析流程（同一网段/跨网段）、ARP 缓存与欺骗、ICMP 报文类型、ping 与 traceroute 工作原理",
    },
    {
        "name": "路由算法与路由协议",
        "chapter": 4,
        "difficulty": 4,
        "category": "网络层",
        "prerequisites": ["IPv4 编址与子网划分"],
        "related": ["IPv4 编址与子网划分", "IP 协议与数据报"],
        "description": "静态/动态路由、距离向量算法与 RIP（跳数上限16/慢收敛）、链路状态算法与 OSPF（Dijkstra/区域划分）、BGP 自治系统间路由、路由表 longest prefix match",
    },
    {
        "name": "IPv6 基础",
        "chapter": 4,
        "difficulty": 3,
        "category": "网络层",
        "prerequisites": ["IP 协议与数据报"],
        "related": ["IP 协议与数据报"],
        "description": "IPv6 报文格式与扩展首部、地址表示（冒号十六进制/零压缩）、无状态自动配置、双栈/隧道过渡技术",
    },
    # ── 第 5 章 传输层 ──
    {
        "name": "传输层与 UDP",
        "chapter": 5,
        "difficulty": 2,
        "category": "传输层",
        "prerequisites": ["分层体系结构"],
        "related": ["TCP 连接管理"],
        "description": "传输层功能与端到端通信、端口号分配（熟知端口）、复用与分用、UDP 报文格式与特点、UDP 校验和计算",
    },
    {
        "name": "TCP 连接管理",
        "chapter": 5,
        "difficulty": 3,
        "category": "传输层",
        "prerequisites": ["传输层与 UDP"],
        "related": ["TCP 可靠传输", "TCP 流量控制"],
        "description": "TCP 报文段格式、三次握手全过程及每步作用（为什么不是两次）、四次挥手、TIME_WAIT 与 2MSL、SYN 洪泛攻击",
    },
    {
        "name": "TCP 可靠传输",
        "chapter": 5,
        "difficulty": 3,
        "category": "传输层",
        "prerequisites": ["TCP 连接管理", "可靠传输与滑动窗口"],
        "related": ["TCP 流量控制", "TCP 拥塞控制"],
        "description": "序号与确认号、超时重传与 RTO 自适应算法、冗余确认与快重传、SACK 选择确认、字节流语义",
    },
    {
        "name": "TCP 流量控制",
        "chapter": 5,
        "difficulty": 2,
        "category": "传输层",
        "prerequisites": ["TCP 可靠传输"],
        "related": ["TCP 可靠传输", "TCP 拥塞控制"],
        "description": "滑动窗口与接收窗口 rwnd、零窗口与坚持计时器（零窗口探测）、Nagle 算法与糊涂窗口综合征、流量控制与拥塞控制区别",
    },
    {
        "name": "TCP 拥塞控制",
        "chapter": 5,
        "difficulty": 4,
        "category": "传输层",
        "prerequisites": ["TCP 流量控制"],
        "related": ["TCP 流量控制", "TCP 可靠传输"],
        "description": "拥塞窗口 cwnd 与慢启动门限 ssthresh、慢启动/拥塞避免/快重传/快恢复四算法流转、AIMD 加性增乘性减、典型计算题",
    },
    # ── 第 6 章 应用层 ──
    {
        "name": "域名系统 DNS",
        "chapter": 6,
        "difficulty": 2,
        "category": "应用层",
        "prerequisites": ["传输层与 UDP"],
        "related": ["HTTP 与 HTTPS"],
        "description": "DNS 层次结构（根/顶级/权威服务器）、递归查询与迭代查询、DNS 缓存、资源记录类型、DNS 劫持问题",
    },
    {
        "name": "HTTP 与 HTTPS",
        "chapter": 6,
        "difficulty": 3,
        "category": "应用层",
        "prerequisites": ["传输层与 UDP", "TCP 连接管理"],
        "related": ["DNS", "网络安全基础"],
        "description": "HTTP 报文结构、常用方法（GET/POST/PUT/DELETE）与状态码、Cookie 与 Session、非持久/持久连接、HTTP/1.1 与 HTTP/2 多路复用、TLS 握手流程",
    },
    {
        "name": "电子邮件与 DHCP",
        "chapter": 6,
        "difficulty": 2,
        "category": "应用层",
        "prerequisites": ["传输层与 UDP"],
        "related": ["HTTP 与 HTTPS", "DNS"],
        "description": "电子邮件系统组成、SMTP 发送与 POP3/IMAP 读取、MIME 扩展、DHCP DORA 四步流程与租约、动态分配 IP 原理",
    },
    # ── 第 7-8 章 网络安全 ──
    {
        "name": "网络安全基础",
        "chapter": 7,
        "difficulty": 3,
        "category": "网络安全",
        "prerequisites": ["HTTP 与 HTTPS"],
        "related": ["HTTP 与 HTTPS", "IP 协议与数据报"],
        "description": "对称加密与非对称加密（RSA）、数字签名与消息摘要（MD5/SHA）、数字证书与 CA、防火墙类型、IPSec 与 VPN 基本原理",
    },
]


# 索引：name → 知识点
KP_BY_NAME: dict[str, dict] = {kp["name"]: kp for kp in NETWORK_KNOWLEDGE_POINTS}


def get_knowledge_point_names() -> list[str]:
    """返回所有知识点名称（按章节排序）"""
    return [kp["name"] for kp in sorted(NETWORK_KNOWLEDGE_POINTS, key=lambda x: (x["chapter"], x["difficulty"]))]


def get_path_planning_graph() -> dict[str, dict]:
    """返回 PathAgent 用的知识图谱字典：{name: {prerequisites, difficulty, category, description}}"""
    return {
        kp["name"]: {
            "prerequisites": kp["prerequisites"],
            "difficulty": kp["difficulty"],
            "category": kp["category"],
            "description": kp["description"],
        }
        for kp in NETWORK_KNOWLEDGE_POINTS
    }


def get_seeder_records() -> list[dict]:
    """返回 KnowledgeSeeder 写入数据库用的记录列表

    每条包含 name/chapter/difficulty/prerequisites/related/description
    prerequisites 用名称列表（数据库存原始 list）
    """
    return [
        {
            "name": kp["name"],
            "chapter": kp["chapter"],
            "difficulty": kp["difficulty"],
            "prerequisites": kp["prerequisites"],
            "related": kp["related"],
            "description": kp["description"],
        }
        for kp in NETWORK_KNOWLEDGE_POINTS
    ]


def total_count() -> int:
    return len(NETWORK_KNOWLEDGE_POINTS)
