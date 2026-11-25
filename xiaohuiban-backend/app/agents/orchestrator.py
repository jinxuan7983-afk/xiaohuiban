"""多智能体编排器 — 协调各 Agent 工作"""
import asyncio
import json
import uuid
from datetime import datetime
from typing import AsyncGenerator
from sqlalchemy.orm import Session

from app.models.profile import StudentProfile
from app.models.resource import Resource, ResourceType, ResourceStatus
from app.models.learning_path import LearningPath
from app.models.learning_record import LearningRecord
from app.models.chat_history import ChatHistory
from app.models.review import ReviewSchedule
from app.models.user import User
from app.agents.profile_agent import ProfileAgent
from app.agents.resource_agents import RESOURCE_AGENTS
from app.agents.path_agent import PathAgent
from app.agents.tutor_agent import TutorAgent
from app.agents.evaluation_agent import EvaluationAgent
from app.services.llm import deepseek_llm
from app.services.course_knowledge import COURSE_NAME
from app.services import memory_service, review_service
from app.utils.sse import sse_event, parse_sse_event
from app.utils.content_safety import filter_text, moderate


class Orchestrator:
    """多智能体编排器"""

    def __init__(self):
        self.profile_agent = ProfileAgent()
        self.path_agent = PathAgent()
        self.tutor_agent = TutorAgent()
        self.evaluation_agent = EvaluationAgent()
        self.resource_agents = RESOURCE_AGENTS

    def _safe_output(self, text):
        """同步版：对 LLM 输出做本地敏感词过滤。"""
        filtered, hits = filter_text(text)
        if hits:
            print(f"[ContentSafety] 本地敏感词已过滤: {hits}")
        return filtered

    async def _safe_output_async(self, text: str) -> str:
        """异步版：本地敏感词内容过滤（防违规信息）。"""
        if not isinstance(text, str) or not text:
            return text
        try:
            result = await moderate(text)
            return result["text"]
        except Exception as e:
            print(f"[ContentSafety] 审核异常，降级本地过滤: {e}")
            return self._safe_output(text)

    # 画像"随学随新"关键词触发器（赛题：画像随学随新，≥6维度，对话中持续构建）
    _PROFILE_TRIGGER_KEYWORDS = [
        "我学", "我会", "我懂", "我不懂", "我不会", "我觉得难", "我弱",
        "我喜欢", "我偏好", "我想", "我的目标", "我希望", "我打算",
        "我之前", "我熟悉", "我擅长", "我讨厌", "我不喜欢",
    ]

    def _has_profile_signal(self, message: str) -> bool:
        """检测用户消息是否包含画像线索（第一人称 + 学习状态描述）"""
        if not message or len(message) < 4:
            return False
        return any(kw in message for kw in self._PROFILE_TRIGGER_KEYWORDS)

    # ── 遗忘曲线提醒频控：同一用户每天最多提醒一次（内存标记，重启重置可接受） ──
    _review_reminder_seen: dict = {}

    def _should_remind_review(self, user_id: int, session_id: str) -> bool:
        today = datetime.utcnow().strftime("%Y-%m-%d")
        # 清理过期标记，防长期运行内存增长
        for (uid, d) in list(self._review_reminder_seen.keys()):
            if d != today:
                del self._review_reminder_seen[(uid, d)]
        key = (user_id, today)
        if key in self._review_reminder_seen:
            return False
        self._review_reminder_seen[key] = session_id
        return True

    def _build_review_reminder_text(self, due_items, reminder_limit: int | None = None) -> str:
        """生成遗忘曲线提醒文案（含距上次学习天数与当前保持率）

        reminder_limit：免费版截断展示条数（超出部分提示开通会员查看）。
        """
        now = datetime.utcnow()
        shown = due_items if reminder_limit is None else due_items[:reminder_limit]
        hidden = len(due_items) - len(shown)

        lines = [f"⏰ **遗忘曲线复习提醒**：你有 {len(due_items)} 个知识点到了最佳复习节点——"]
        for s in shown:
            base = s.last_reviewed_at or s.created_at or now
            days = max(1, int((now - base).total_seconds() // 86400))
            r = review_service.retention(s)
            lines.append(f"- **{s.knowledge_point}**：距上次学习 {days} 天，记忆保持率约 {int(r * 100)}%，现在复习事半功倍")
        if hidden > 0:
            lines.append(f"- 还有 {hidden} 个知识点待复习，开通会员可查看完整复习提醒")
        lines.append("回复「开始复习」或前往「复习中心」逐层回顾 📖")
        # 提醒是一次性推送（仅 SSE，不入对话库），避免刷新后重复出现
        return "\n".join(lines) + "\n\n---\n\n"

    async def _maybe_update_profile_silently(
        self, message: str, history: list, current_profile: dict,
        user_id: int, session_id: str, db: Session,
    ):
        """静默画像更新（赛题：随学随新）— 在非 profile 分支中按需触发

        - 仅当消息含画像线索时触发，避免无谓 LLM 调用
        - 复用 ProfileAgent.run，但只取 profile_update，丢弃 reply
        - 失败不影响主流程，仅记录日志
        - 返回更新后的 profile_update（若有），供调用方推送 profile_updated 事件
        """
        if not self._has_profile_signal(message):
            return None
        try:
            result = await self.profile_agent.run({
                "message": message,
                "history": history,
                "current_profile": current_profile,
            })
            update = result.get("profile_update")
            if not update:
                return None

            # 持久化到数据库
            profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
            if not profile:
                profile = StudentProfile(user_id=user_id)
                db.add(profile)

            for key in ["knowledge_base", "cognitive_style", "learning_ability",
                        "error_patterns", "learning_goals", "learning_preferences"]:
                if key in update and update[key]:
                    setattr(profile, key, update[key])

            profile.conversation_turns = (profile.conversation_turns or 0) + 1
            db.commit()
            print(f"[Orchestrator] 随学随新：画像已静默更新 (session={session_id})")
            return update
        except Exception as e:
            print(f"[Orchestrator] 静默画像更新失败（不影响主流程）: {e}")
            return None

    async def handle_chat(
        self,
        message: str,
        session_id: str,
        user_id: int,
        db: Session,
    ) -> AsyncGenerator[str, None]:
        """处理用户对话：记忆按需提取 → 复习提醒 → 画像提取 → 资源生成 → 路径规划"""

        # 1. 获取历史对话和当前画像
        history = (
            db.query(ChatHistory)
            .filter(ChatHistory.user_id == user_id, ChatHistory.session_id == session_id)
            .order_by(ChatHistory.id.desc())
            .limit(20)
            .all()
        )
        history.reverse()
        history_messages = [{"role": h.role, "content": h.content} for h in history]

        profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
        current_profile = {}
        if profile:
            current_profile = {
                "knowledge_base": profile.knowledge_base,
                "cognitive_style": profile.cognitive_style,
                "learning_ability": profile.learning_ability,
                "error_patterns": profile.error_patterns,
                "learning_goals": profile.learning_goals,
                "learning_preferences": profile.learning_preferences,
            }

        # 2. 记忆按需提取：用当前问题检索长期记忆（渐进式披露：默认摘要，强相关展开全文）
        memory_context = ""
        try:
            scored_memories = memory_service.retrieve_memories(db, user_id, message)
            memory_context = memory_service.build_memory_context(scored_memories)
            if scored_memories:
                yield sse_event({
                    "type": "memory_used",
                    "count": len(scored_memories),
                    "items": [
                        {"key": m.key, "summary": m.summary, "relevance": s}
                        for m, s in scored_memories
                    ],
                })
        except Exception as e:
            print(f"[Orchestrator] 记忆检索失败（不影响主流程）: {e}")

        # 3. 遗忘曲线到期检查：有到期项且当日未提醒过 → 推送复习提醒（一次性）
        # 免费版只展示前 N 条（review_reminder_limit），超出引导开通会员
        try:
            due_reviews = review_service.get_due_reviews(db, user_id)
            if due_reviews and self._should_remind_review(user_id, session_id):
                from app.services.membership import limits_of
                _user = db.query(User).filter(User.id == user_id).first()
                _r_limit = limits_of(_user)["review_reminder_limit"]
                _shown = due_reviews if _r_limit >= 999 else due_reviews[:_r_limit]
                yield sse_event({
                    "type": "review_reminder",
                    "due_count": len(due_reviews),
                    "locked": _r_limit < 999,
                    "items": [review_service.serialize_schedule(s) for s in _shown[:5]],
                })
                yield sse_event({"type": "chunk", "content": self._build_review_reminder_text(due_reviews, reminder_limit=_r_limit)})
        except Exception as e:
            print(f"[Orchestrator] 复习提醒检查失败（不影响主流程）: {e}")

        # 4. 判断用户意图
        intent = await self._classify_intent(message)

        # 5. 根据意图调度不同 Agent
        if intent == "review":
            async for event in self._handle_review(message, user_id, session_id, db):
                yield event
        elif intent == "profile":
            async for event in self._handle_profile(message, history_messages, current_profile, user_id, session_id, db):
                yield event
        elif intent == "resource":
            async for event in self._handle_resource(message, current_profile, user_id, session_id, db, memory_context=memory_context):
                yield event
        elif intent == "path":
            async for event in self._handle_path(message, current_profile, user_id, session_id, db, memory_context=memory_context):
                yield event
        elif intent == "tutor":
            async for event in self._handle_tutor(message, history_messages, current_profile, user_id, session_id, db, memory_context=memory_context):
                yield event
        elif intent == "evaluation":
            async for event in self._handle_evaluation(message, current_profile, user_id, session_id, db):
                yield event
        else:
            # 通用对话 → 画像提取
            async for event in self._handle_profile(message, history_messages, current_profile, user_id, session_id, db):
                yield event

    async def _classify_intent(self, message: str) -> str:
        """用 LLM 判断用户意图（含关键词预筛选兜底）"""
        # 复习类关键词 → 直接走 review（无 LLM 依赖，对话内即可查看复习清单）
        review_keywords = ["开始复习", "我要复习", "该复习什么", "复习提醒", "今天复习什么", "复习计划"]
        if any(kw in message for kw in review_keywords):
            return "review"
        # 关键词预筛选，避免 LLM 误分类
        # 路径规划类关键词 → 直接走 path
        path_keywords = ["规划学习路线", "学习路线", "学习路径", "学习顺序", "规划路线", "帮我规划", "路线规划"]
        if any(kw in message for kw in path_keywords):
            return "path"
        # 资源生成类关键词 → 直接走 resource
        # 仅当"生成动词 + 资源名词"同时出现才短路，避免"这个图是怎么生成的"等知识问答误判
        _resource_nouns = ["文档", "题目", "练习题", "思维导图", "视频脚本", "代码案例", "代码", "讲义", "教案"]
        _gen_verbs = ["生成", "写", "制作", "创建", "出题", "帮我写", "给我"]
        if any(n in message for n in _resource_nouns) and any(v in message for v in _gen_verbs):
            return "resource"
        # 思维导图/视频脚本 这类词几乎只出现在生成请求中，单独命中也走 resource
        if "思维导图" in message or "视频脚本" in message:
            return "resource"

        messages = [
            {"role": "system", "content": f"""你是一个意图分类器。判断用户消息的意图，只返回一个单词。课程背景：《{COURSE_NAME}》。

分类规则（优先级从高到低）：
- review: 要求复习/回顾已学内容/查看复习计划
- resource: 明确要求生成/创建/制作学习资源。关键词：生成、文档、题目、练习、思维导图、代码、视频脚本、帮我写、制作、出题
- path: 要求规划学习路线/学习计划/学习顺序
- evaluation: 要求评估/查看学习进度/学习报告/学习总结
- tutor: 问具体学科知识/概念/协议原理/代码实现/怎么做/为什么/怎么理解。这是最常见的类型
- profile: 自我介绍/打招呼/闲聊/设置偏好/其他不明确的消息

关键区分示例：
"什么是三次握手" → tutor
"帮我写一份 TCP 拥塞控制的讲解文档" → resource
"帮我规划学习路线" → path
"我的学习情况怎么样" → evaluation
"开始复习" → review
"你好" → profile

只返回一个单词，不要解释。""",
            },
            {"role": "user", "content": message},
        ]
        try:
            intent = await deepseek_llm.chat(messages, temperature=0.1, max_tokens=20)
            intent = intent.strip().lower()
        except Exception:
            # LLM 不可用时降级到通用对话（下游 handler 亦有异常边界，会推送 error 事件）
            return "profile"
        if intent not in ("profile", "resource", "path", "tutor", "evaluation", "review"):
            return "profile"
        return intent

    async def _handle_profile(
        self, message, history, current_profile, user_id, session_id, db
    ) -> AsyncGenerator[str, None]:
        """画像处理流程"""
        yield sse_event({"type": "agent_status", "agent": "profile", "status": "running"})
        try:
            result = await self.profile_agent.run({
                "message": message,
                "history": history,
                "current_profile": current_profile,
            })
            # 内容安全过滤（本地敏感词过滤）
            result["reply"] = await self._safe_output_async(result["reply"])

            # 更新画像
            if result["profile_update"]:
                profile = db.query(StudentProfile).filter(StudentProfile.user_id == user_id).first()
                if not profile:
                    profile = StudentProfile(user_id=user_id)
                    db.add(profile)

                update = result["profile_update"]
                for key in ["knowledge_base", "cognitive_style", "learning_ability",
                            "error_patterns", "learning_goals", "learning_preferences"]:
                    if key in update and update[key]:
                        setattr(profile, key, update[key])

                profile.conversation_turns = (profile.conversation_turns or 0) + 1
                db.commit()

                yield sse_event({"type": "profile_updated", "data": result["profile_update"]})

            # 返回对话内容
            yield sse_event({"type": "chunk", "content": result["reply"]})

            # 保存对话
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="assistant", content=result["reply"], agent_type="profile"))
            db.commit()

            yield sse_event({"type": "agent_status", "agent": "profile", "status": "done"})
        except Exception as e:
            print(f"[Orchestrator] Profile error: {e}")
            yield sse_event({"type": "error", "agent": "profile", "message": "画像处理失败，请稍后重试"})
            yield sse_event({"type": "agent_status", "agent": "profile", "status": "failed", "error": str(e)})
        yield sse_event({"type": "done", "session_id": session_id})

    async def _handle_review(
        self, message, user_id, session_id, db
    ) -> AsyncGenerator[str, None]:
        """对话内复习：列出遗忘曲线到期清单与近期安排（无 LLM 依赖，即时响应）"""
        try:
            due = review_service.get_due_reviews(db, user_id)
            upcoming = (
                db.query(ReviewSchedule)
                .filter(
                    ReviewSchedule.user_id == user_id,
                    ReviewSchedule.status != "mastered",
                )
                .order_by(ReviewSchedule.next_review_at.asc())
                .limit(10)
                .all()
            )

            yield sse_event({"type": "agent_status", "agent": "review", "status": "running"})

            if due:
                text = self._build_review_reminder_text(due)
            elif upcoming:
                next_one = upcoming[0]
                text = (
                    f"🎉 当前没有到期的复习任务，保持得不错！\n\n"
                    f"下一个复习节点：**{next_one.knowledge_point}**（"
                    f"{next_one.next_review_at.strftime('%m-%d %H:%M')}），"
                    f"共 {len(upcoming)} 个知识点在复习计划中。\n\n"
                    f"可前往「复习中心」查看遗忘曲线和记忆保持率 📖"
                )
            else:
                text = (
                    "你还没有复习计划——问我一个《计算机网络》知识点（比如\"什么是三次握手\"），"
                    "学完之后我会自动按艾宾浩斯遗忘曲线为你安排复习节奏 📖"
                )

            yield sse_event({"type": "review_reminder", "due_count": len(due),
                             "items": [review_service.serialize_schedule(s) for s in due[:5]]})
            for i in range(0, len(text), 40):
                yield sse_event({"type": "chunk", "content": text[i:i + 40]})

            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="assistant", content=text, agent_type="review"))
            db.commit()
            yield sse_event({"type": "agent_status", "agent": "review", "status": "done"})
        except Exception as e:
            print(f"[Orchestrator] Review error: {e}")
            yield sse_event({"type": "error", "agent": "review", "message": "复习信息获取失败，请稍后重试"})
        yield sse_event({"type": "done", "session_id": session_id})

    async def _handle_resource(
        self, message, current_profile, user_id, session_id, db, memory_context: str = "",
    ) -> AsyncGenerator[str, None]:
        """资源生成流程"""
        try:
            # 走查补全：免费版每日资源生成配额（README 声明 5 次/天，此前未生效）
            from app.services.membership import check_resource_quota
            from app.models.user import User
            _user = db.query(User).filter(User.id == user_id).first()
            _quota = check_resource_quota(db, _user)
            if not _quota["allowed"]:
                _msg = (
                    f"免费版每日 {_quota['limit']} 次资源生成已用完，"
                    "开通会员可无限生成学习资源并解锁学习足迹分析"
                )
                yield sse_event({"type": "error", "agent": "orchestrator", "message": _msg})
                yield sse_event({"type": "chunk", "content": f"\n\n{_msg}。"})
                yield sse_event({"type": "agent_status", "agent": "orchestrator", "status": "failed"})
                yield sse_event({"type": "done", "session_id": session_id})
                return

            # 从消息中提取知识点
            topic = await self._extract_topic(message)

            yield sse_event({"type": "agent_status", "agent": "orchestrator", "status": "running", "message": f"正在为「{topic}」生成学习资源..."})

            # 确定要生成的资源类型
            resource_types = self._determine_resource_types(message)
            total = len(resource_types)

            # 并发生成资源（长期记忆作为个性化上下文一并注入）
            context = f"{message}\n{memory_context}" if memory_context else message
            tasks = {}
            for i, rtype in enumerate(resource_types):
                agent = self.resource_agents.get(rtype)
                if agent:
                    yield sse_event({
                        "type": "agent_status",
                        "agent": rtype,
                        "status": "running",
                        "progress": 0,
                        "order": i + 1,
                        "total": total,
                    })
                    tasks[rtype] = asyncio.create_task(agent.run({
                        "topic": topic,
                        "profile": current_profile,
                        "context": context,
                    }))

            # 收集结果
            generated_count = 0
            for rtype, task in tasks.items():
                try:
                    result = await task
                    # 内容安全过滤（本地敏感词过滤）
                    result["content"] = await self._safe_output_async(result.get("content", ""))
                    # 存入数据库
                    resource = Resource(
                        user_id=user_id,
                        type=ResourceType(rtype),
                        status=ResourceStatus.COMPLETED,
                        title=result.get("title", f"{topic}"),
                        content=json.dumps(result, ensure_ascii=False) if not isinstance(result.get("content"), str) else result.get("content", ""),
                        knowledge_points=[topic],
                    )
                    db.add(resource)
                    db.commit()

                    # 做题也是学习事件：生成练习题后把该知识点纳入遗忘曲线复习计划
                    if rtype == "quiz":
                        try:
                            review_service.schedule_for_knowledge(db, user_id, topic, source="quiz")
                        except Exception as rev_err:
                            print(f"[Orchestrator] quiz→复习计划失败（不影响主流程）: {rev_err}")

                    generated_count += 1
                    yield sse_event({
                        "type": "resource_generated",
                        "resource_type": rtype,
                        "resource_id": resource.id,
                        "data": result,
                    })
                    yield sse_event({
                        "type": "agent_status",
                        "agent": rtype,
                        "status": "done",
                        "progress": 100,
                    })
                except Exception as e:
                    print(f"[Orchestrator] Resource {rtype} error: {e}")
                    yield sse_event({
                        "type": "agent_status",
                        "agent": rtype,
                        "status": "failed",
                        "error": str(e),
                    })

            # 保存对话记录
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(
                user_id=user_id, session_id=session_id, role="assistant",
                content=f"已为「{topic}」生成 {generated_count}/{total} 种学习资源。",
                agent_type="resource",
            ))
            db.commit()

            # 随学随新：从用户消息中静默提取画像更新
            profile_update = await self._maybe_update_profile_silently(
                message, [], current_profile, user_id, session_id, db
            )
            if profile_update:
                yield sse_event({"type": "profile_updated", "data": profile_update})

            yield sse_event({"type": "agent_status", "agent": "orchestrator", "status": "done"})

        except Exception as e:
            error_msg = f"资源生成失败：{str(e)}"
            print(f"[Orchestrator] Resource error: {e}")
            yield sse_event({"type": "error", "agent": "orchestrator", "message": error_msg})
            yield sse_event({"type": "chunk", "content": f"\n\n{error_msg}，请稍后重试。"})
            yield sse_event({"type": "agent_status", "agent": "orchestrator", "status": "failed", "error": str(e)})
            # 即使失败也保存对话记录
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(
                user_id=user_id, session_id=session_id, role="assistant",
                content=error_msg, agent_type="resource",
            ))
            db.commit()

        yield sse_event({"type": "done", "session_id": session_id})

    async def _handle_path(
        self, message, current_profile, user_id, session_id, db, memory_context: str = "",
    ) -> AsyncGenerator[str, None]:
        """路径规划流程"""
        yield sse_event({"type": "agent_status", "agent": "path", "status": "running"})

        try:
            # 获取已有资源
            resources = db.query(Resource).filter(Resource.user_id == user_id).limit(20).all()
            resource_list = [
                {"id": r.id, "type": r.type.value, "title": r.title}
                for r in resources
            ]

            # 长期记忆随规划请求一并注入（薄弱点/偏好可作为规划依据）
            request_text = f"{message}\n{memory_context}" if memory_context else message
            result = await self.path_agent.run({
                "course": COURSE_NAME,
                "profile": current_profile,
                "resources": resource_list,
                "request": request_text,
            })

            # 存入数据库
            path_data = result["path"]
            # 内容安全过滤：对路径名/描述/步骤说明统一过审
            if isinstance(path_data, dict):
                if "description" in path_data:
                    path_data["description"] = await self._safe_output_async(path_data["description"])
                for step in path_data.get("steps", []) or []:
                    if isinstance(step, dict):
                        if "description" in step:
                            step["description"] = await self._safe_output_async(step["description"])
                        if "completion_criteria" in step:
                            step["completion_criteria"] = await self._safe_output_async(step["completion_criteria"])
                for m in path_data.get("milestones", []) or []:
                    if isinstance(m, dict) and "description" in m:
                        m["description"] = await self._safe_output_async(m["description"])

            learning_path = LearningPath(
                user_id=user_id,
                name=path_data.get("name", "学习路径"),
                course=path_data.get("course", COURSE_NAME),
                steps=path_data.get("steps", []),
            )
            db.add(learning_path)
            db.commit()

            # 保存对话
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(
                user_id=user_id, session_id=session_id, role="assistant",
                content=f"已生成学习路径「{path_data.get('name', '')}」，共 {len(path_data.get('steps', []))} 个步骤。",
                agent_type="path",
            ))
            db.commit()

            # 随学随新：从用户消息中静默提取画像更新
            profile_update = await self._maybe_update_profile_silently(
                message, [], current_profile, user_id, session_id, db
            )
            if profile_update:
                yield sse_event({"type": "profile_updated", "data": profile_update})

            yield sse_event({"type": "path_generated", "data": path_data})
            yield sse_event({"type": "agent_status", "agent": "path", "status": "done"})

        except Exception as e:
            error_msg = f"路径规划失败：{str(e)}"
            print(f"[Orchestrator] Path error: {e}")
            yield sse_event({"type": "error", "agent": "path", "message": error_msg})
            yield sse_event({"type": "chunk", "content": f"\n\n{error_msg}，请稍后重试。"})
            yield sse_event({"type": "agent_status", "agent": "path", "status": "failed", "error": str(e)})
            # 即使失败也保存对话记录
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(
                user_id=user_id, session_id=session_id, role="assistant",
                content=error_msg, agent_type="path",
            ))
            db.commit()

        yield sse_event({"type": "done", "session_id": session_id})

    async def _handle_tutor(
        self, message, history, current_profile, user_id, session_id, db, memory_context: str = "",
    ) -> AsyncGenerator[str, None]:
        """辅导答疑流程（真流式：LLM 首 token 起即向客户端推送）"""
        yield sse_event({"type": "agent_status", "agent": "tutor", "status": "running"})
        try:
            # 多模态语音（讯飞 TTS）已移除，固定纯文本输出
            output_modes = ["text"]

            # 真流式：转发 TutorAgent 的事件流，同时解析出分类结果与全文供尾部副作用使用
            full_answer = ""
            analysis: dict = {}
            rag: dict = {}
            async for raw in self.tutor_agent.run_stream({
                "question": message,
                "profile": current_profile,
                "history": history,
                "output_modes": output_modes,
                "memory_context": memory_context,
            }):
                ev = parse_sse_event(raw)
                etype = ev.get("type")
                if etype == "chunk":
                    # 流式下内容安全：本地敏感词逐段过滤（跨段命中风险极低，
                    # 不做全文异步审核以免缓冲整段破坏流式语义）
                    filtered, hits = filter_text(ev.get("content", ""))
                    if hits:
                        print(f"[ContentSafety] 流式敏感词已过滤: {hits}")
                    full_answer += filtered
                    yield sse_event({"type": "chunk", "content": filtered})
                elif etype == "agent_status":
                    yield raw  # classifying / generating_text 状态透传
                elif etype == "tutor_analysis":
                    analysis = ev  # 缓冲，流结束后按现有 UX（答案之后）重发
                elif etype == "rag_validation":
                    rag = ev  # run_stream 为平铺字段，统一转嵌套格式重发
                # text_done/image_*/done 忽略（全文以累计过滤 chunk 为准）

            answer = full_answer
            knowledge_points = analysis.get("knowledge_points", [])
            question_type = analysis.get("question_type", "concept")
            difficulty = analysis.get("difficulty", "中等")

            # 分类与 RAG 校验结果：按前端既有契约（答案之后推送、嵌套 data）重发
            yield sse_event({
                "type": "tutor_analysis",
                "question_type": question_type,
                "knowledge_points": knowledge_points,
                "difficulty": difficulty,
            })
            if rag:
                yield sse_event({
                    "type": "rag_validation",
                    "confidence": rag.get("confidence"),
                    "data": {
                        "total_claims": rag.get("total_claims"),
                        "supported_claims": rag.get("supported_claims"),
                        "unsupported_claims": rag.get("unsupported_claims"),
                    },
                })

            # 保存对话
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(
                user_id=user_id, session_id=session_id, role="assistant",
                content=answer, agent_type="tutor",
            ))
            db.add(LearningRecord(
                user_id=user_id,
                action="chat",
                knowledge_point=knowledge_points[0] if knowledge_points else "",
                detail={"question_type": question_type, "difficulty": difficulty},
            ))
            db.commit()

            # 长期记忆：从本轮问答中提取值得记住的条目（LLM 提取，失败降级直存）
            try:
                saved_memories = await memory_service.extract_and_save(
                    db, user_id, session_id, message, answer,
                    knowledge_points=knowledge_points,
                )
                if saved_memories:
                    yield sse_event({
                        "type": "memory_saved",
                        "count": len(saved_memories),
                        "items": [memory_service.serialize_memory(m) for m in saved_memories],
                    })
                    # 记忆与复习计划关联：首条记忆绑定到知识点复习计划
                    first_kp = knowledge_points[0] if knowledge_points else None
                    if first_kp:
                        review_service.schedule_for_knowledge(
                            db, user_id, first_kp, source="chat",
                            memory_item_id=saved_memories[0].id,
                        )
            except Exception as mem_err:
                print(f"[Orchestrator] 记忆提取/复习计划失败（不影响主流程）: {mem_err}")

            # 遗忘曲线：本轮学到的知识点全部纳入复习计划（已有计划的只刷新到期时间）
            try:
                for kp in knowledge_points[:3]:
                    review_service.schedule_for_knowledge(db, user_id, kp, source="chat")
                if knowledge_points:
                    yield sse_event({
                        "type": "review_scheduled",
                        "knowledge_points": knowledge_points[:3],
                        "next_review_at": (datetime.utcnow().isoformat()),
                    })
            except Exception as rev_err:
                print(f"[Orchestrator] 复习计划创建失败（不影响主流程）: {rev_err}")

            # 随学随新：从用户问题中静默提取画像更新（如"我线性代数弱"等线索）
            profile_update = await self._maybe_update_profile_silently(
                message, history, current_profile, user_id, session_id, db
            )
            if profile_update:
                yield sse_event({"type": "profile_updated", "data": profile_update})

            yield sse_event({"type": "agent_status", "agent": "tutor", "status": "done"})
        except Exception as e:
            print(f"[Orchestrator] Tutor error: {e}")
            yield sse_event({"type": "error", "agent": "tutor", "message": "辅导答疑失败，请稍后重试"})
            yield sse_event({"type": "agent_status", "agent": "tutor", "status": "failed", "error": str(e)})
        yield sse_event({"type": "done", "session_id": session_id})

    async def _handle_evaluation(
        self, message, current_profile, user_id, session_id, db
    ) -> AsyncGenerator[str, None]:
        """学习评估流程"""
        yield sse_event({"type": "agent_status", "agent": "evaluation", "status": "running", "message": "正在分析学习数据..."})
        try:
            result = await self.evaluation_agent.run({
                "user_id": user_id,
                "period": "30d",
                "db": db,
                "profile": current_profile,
            })

            report = result["report"]

            # 推送评估报告
            yield sse_event({
                "type": "evaluation_report",
                "data": report,
            })

            # 生成一段总结文字
            strengths_lines = []
            for s in report.get('strengths', [])[:3]:
                area = s.get('area', '')
                desc = s.get('description', '')
                strengths_lines.append(f'- {area}: {desc}')
            weaknesses_lines = []
            for w in report.get('weaknesses', [])[:3]:
                area = w.get('area', '')
                desc = w.get('description', '')
                weaknesses_lines.append(f'- {area}: {desc}')
            rec_lines = []
            for r in report.get('recommendations', [])[:3]:
                rec_lines.append(f'- {r.get("content", "")}')

            summary = report.get('summary', {})
            summary_text = f"""## 学习评估报告

**综合评分**：{summary.get('overall_score', 'N/A')} 分
**成长趋势**：{summary.get('growth_trend', 'N/A')}

### 优势方面
{chr(10).join(strengths_lines) if strengths_lines else '- 暂无数据'}

### 需要加强
{chr(10).join(weaknesses_lines) if weaknesses_lines else '- 暂无数据'}

### 学习建议
{chr(10).join(rec_lines) if rec_lines else '- 暂无数据'}
"""
            # 内容安全过滤（本地敏感词过滤）
            summary_text = await self._safe_output_async(summary_text)

            for i in range(0, len(summary_text), 40):
                yield sse_event({"type": "chunk", "content": summary_text[i:i + 40]})

            # 保存对话
            db.add(ChatHistory(user_id=user_id, session_id=session_id, role="user", content=message))
            db.add(ChatHistory(
                user_id=user_id, session_id=session_id, role="assistant",
                content=summary_text, agent_type="evaluation",
            ))
            db.commit()

            # 随学随新：从用户请求中静默提取画像更新
            profile_update = await self._maybe_update_profile_silently(
                message, [], current_profile, user_id, session_id, db
            )
            if profile_update:
                yield sse_event({"type": "profile_updated", "data": profile_update})

            # 评估→路径自动闭环：基于评估结果自动优化学习路径
            try:
                yield sse_event({"type": "agent_status", "agent": "path", "status": "running", "message": "基于评估结果优化学习路径..."})

                resources = db.query(Resource).filter(Resource.user_id == user_id).limit(20).all()
                resource_list = [
                    {"id": r.id, "type": r.type.value, "title": r.title}
                    for r in resources
                ]

                path_result = await self.path_agent.run({
                    "course": COURSE_NAME,
                    "profile": current_profile,
                    "resources": resource_list,
                    "request": f"根据学习评估结果重新规划学习路径。评估发现薄弱点: {weaknesses_lines or '无'}，建议: {rec_lines or '无'}",
                })

                path_data = path_result["path"]
                # 内容安全过滤
                if isinstance(path_data, dict):
                    if "description" in path_data:
                        path_data["description"] = await self._safe_output_async(path_data["description"])
                    for step in path_data.get("steps", []) or []:
                        if isinstance(step, dict):
                            if "description" in step:
                                step["description"] = await self._safe_output_async(step["description"])
                            if "completion_criteria" in step:
                                step["completion_criteria"] = await self._safe_output_async(step["completion_criteria"])
                    for m in path_data.get("milestones", []) or []:
                        if isinstance(m, dict) and "description" in m:
                            m["description"] = await self._safe_output_async(m["description"])

                new_path = LearningPath(
                    user_id=user_id,
                    name=path_data.get("name", "评估优化路径"),
                    course=path_data.get("course", COURSE_NAME),
                    steps=path_data.get("steps", []),
                )
                db.add(new_path)
                db.commit()

                yield sse_event({"type": "path_generated", "data": path_data})
                yield sse_event({"type": "agent_status", "agent": "path", "status": "done"})

                auto_msg = f"\n\n---\n📋 基于评估结果，已自动优化学习路径「{path_data.get('name', '')}」（{len(path_data.get('steps', []))} 个步骤），可在「学习路径」页面查看。"
                yield sse_event({"type": "chunk", "content": auto_msg})
            except Exception as path_err:
                print(f"[Orchestrator] Auto-path after evaluation failed: {path_err}")
                yield sse_event({"type": "agent_status", "agent": "path", "status": "failed", "error": str(path_err)})

            yield sse_event({"type": "agent_status", "agent": "evaluation", "status": "done"})
        except Exception as e:
            print(f"[Orchestrator] Evaluation error: {e}")
            yield sse_event({"type": "error", "agent": "evaluation", "message": "评估生成失败，请稍后重试"})
            yield sse_event({"type": "agent_status", "agent": "evaluation", "status": "failed", "error": str(e)})
        yield sse_event({"type": "done", "session_id": session_id})

    async def _extract_topic(self, message: str) -> str:
        """从消息中提取知识点"""
        messages = [
            {"role": "system", "content": "从用户消息中提取核心知识点或主题，只返回知识点名称，不超过10个字。"},
            {"role": "user", "content": message},
        ]
        topic = await deepseek_llm.chat(messages)
        return topic.strip()[:20]

    def _determine_resource_types(self, message: str) -> list[str]:
        """根据消息确定要生成的资源类型（v3.3 起不再提供视频脚本类资源）"""
        type_keywords = {
            "document": ["文档", "讲解", "说明", "教程"],
            "quiz": ["题目", "练习", "测试", "考"],
            "mindmap": ["思维导图", "结构", "框架", "脉络"],
            "code": ["代码", "案例", "编程", "实现", "实操"],
            "reading": ["阅读", "材料", "论文", "综述", "拓展", "文献"],
        }

        matched = []
        for rtype, keywords in type_keywords.items():
            if any(kw in message for kw in keywords):
                matched.append(rtype)

        # 默认生成全部 5 种
        if not matched:
            matched = ["document", "quiz", "mindmap", "code", "reading"]

        return matched


# 全局编排器实例
orchestrator = Orchestrator()
