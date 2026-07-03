import json
import logging
import argparse
import os
import sys
from typing import Dict, Any

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

STATE_FILE = ".sim_mem/tick_state.json"

class Workspace:
    """内部工作区：与状态机绑定序列化"""
    def __init__(self, data: Dict[str, Any] = None):
        if data is None:
            self.data = {
                "input": {}, "state": {}, "meta": {}, "signals": {},
                "spotlight": {}, "drift": {}, "ltm": {}, "evidence": {},
                "think": {}, "lateral": {}, "causal": {}, "critic": {},
                "arbitration": {}, "grounding": {}
            }
        else:
            self.data = data
            
    def get(self, namespace: str, key: str, default: Any = None) -> Any:
        return self.data.get(namespace, {}).get(key, default)
    
    def set(self, namespace: str, key: str, value: Any):
        if namespace not in self.data:
            self.data[namespace] = {}
        self.data[namespace][key] = value

class StateMachineOrchestrator:
    def __init__(self):
        self.state_doc = self._load_state()

    def _load_state(self) -> Dict[str, Any]:
        if os.path.exists(STATE_FILE):
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return {"current_phase": "IDLE", "workspace": Workspace().data}

    def _save_state(self):
        os.makedirs(os.path.dirname(STATE_FILE), exist_ok=True)
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(self.state_doc, f, ensure_ascii=False, indent=2)

    def _check_phase(self, expected_phase: str):
        current = self.state_doc["current_phase"]
        if current != expected_phase:
            print(json.dumps({"error": f"非法跳步！当前阶段为 {current}，必须先完成该阶段任务，才能提交 {expected_phase} 的结果。"}))
            sys.exit(1)

    # -----------------------------
    # Action Handlers
    # -----------------------------
    def start_tick(self, query: str):
        """
        Step 0: Initialize (状态初始化与预算落点)
        由编排器执行的机械初始化阶段，包含状态装载、缺省补齐和 tick 推进。
        """
        # 1. 确定 session_id 并加载持久化状态
        session_id = "default_session"
        state_dir = f".sim_mem/stm_memory/{session_id}"
        os.makedirs(state_dir, exist_ok=True)
        persistent_state_file = os.path.join(state_dir, "state.json")
        
        # 2. 读取或创建最小运行态
        if os.path.exists(persistent_state_file):
            try:
                with open(persistent_state_file, "r", encoding="utf-8") as f:
                    persistent_state = json.load(f)
            except Exception:
                persistent_state = {}
        else:
            persistent_state = {}
            
        # 3. 补齐缺失字段与 entropy 缺省值
        if "core_self" not in persistent_state:
            persistent_state["core_self"] = {"focus": ""}
        if "entropy" not in persistent_state:
            persistent_state["entropy"] = {
                "current_mode": "divergent",
                "collision_fsm_state": "cold",
                "convergent_streak": 0
            }
        else:
            entropy_defaults = {
                "current_mode": "divergent",
                "collision_fsm_state": "cold",
                "convergent_streak": 0
            }
            for k, v in entropy_defaults.items():
                if k not in persistent_state["entropy"]:
                    persistent_state["entropy"][k] = v
                    
        if "working_memory" not in persistent_state:
            persistent_state["working_memory"] = {
                "stm": [],
                "prev_lateral_edges": [],
                "activation_history": []
            }
        else:
            for k, v in [("stm", []), ("prev_lateral_edges", []), ("activation_history", [])]:
                if k not in persistent_state["working_memory"]:
                    persistent_state["working_memory"][k] = v
                    
        if "user_preferences" not in persistent_state:
            persistent_state["user_preferences"] = {}
        if "tick" not in persistent_state:
            persistent_state["tick"] = 0
            
        # 4. Tick 推进
        # 若上一轮是 THINK_MORE，推进 1，并记录 volatile previous_decision
        prev_decision = persistent_state.get("previous_decision", None)
        if prev_decision == "THINK_MORE":
            persistent_state["tick"] += 1
            persistent_state["previous_decision"] = None # 消费后清除
        else:
            persistent_state["tick"] += 1
            
        # 写回持久化状态
        with open(persistent_state_file, "w", encoding="utf-8") as f:
            json.dump(persistent_state, f, ensure_ascii=False, indent=2)
            
        # 5. 初始化 Workspace
        ws = Workspace()
        
        # 装载输入
        ws.set("input", "user_query", query)
        ws.set("input", "context", "") 
        ws.set("input", "code_context", "") 
        
        # 引用 state.json 各字段
        ws.set("state", "core_self", persistent_state["core_self"])
        ws.set("state", "entropy", persistent_state["entropy"])
        ws.set("state", "working_memory", persistent_state["working_memory"])
        ws.set("state", "user_preferences", persistent_state["user_preferences"])
        ws.set("state", "tick", persistent_state["tick"])
        ws.set("state", "prev_lateral_edges", persistent_state["working_memory"].get("prev_lateral_edges", []))
        ws.set("state", "activation_history", persistent_state["working_memory"].get("activation_history", []))
        
        # 信号初始化
        tick_type = "active" 
        ws.set("signals", "tick_type", tick_type)
        ws.set("signals", "inspiration_mode", False)
        ws.set("signals", "gate_discard_stats", None)
        
        # 6. 读取碎片化反馈 (Bridge 2 - 解锁 Loop 12)
        frag_report_path = ".sim_mem/ltm_memory/fragmentation_report.json"
        fragmentation_override = None
        community_assignments = None
        if os.path.exists(frag_report_path):
            try:
                with open(frag_report_path, "r", encoding="utf-8") as f:
                    frag_data = json.load(f)
                    status = frag_data.get("status")
                    if status == "severely_fragmented":
                        fragmentation_override = "divergent"
                    community_assignments = frag_data.get("community_assignments")
            except Exception:
                pass
        ws.set("signals", "fragmentation_override", fragmentation_override)
        if community_assignments is not None:
            ws.set("state", "community_assignments", community_assignments)
            
        # 7. 模拟执行 1a Attention Gate 并载入 spotlight.raw
        ws.set("spotlight", "raw", ["注意力焦点特征 1"])
        
        # 8. 转移状态
        self.state_doc["workspace"] = ws.data
        self.state_doc["current_phase"] = "WAITING_FOR_1A_BRIDGE"
        self._save_state()
        
        return {
            "status": "success",
            "next_step": "1a_bridge",
            "instruction": "请外部 Agent 执行 Step 1a-bridge 门控打分。完成后调用 submit_1a_bridge。",
            "context_for_llm": {
                "spotlight.raw": ws.get("spotlight", "raw")
            }
        }

    def submit_1a_bridge(self, data_json: str):
        """
        处理 AI 提交的 1a_bridge 语义打分，并负责底层的门控分桶计算。
        
        【由 SKILL.md 迁移而来的分桶与决策规则】
        1. Cowan 4±1 变精度门控：
           - primary=+3 → selected（入选，作为 Level 2 全文表征，容量上限为 c_max）
           - primary=+1 → peripheral（等级压缩保留，headline ≤20字 + level，作为 Level 3 激活记忆）
           - primary=-3 → discarded（噪声直接丢弃）
           - c_max 限制：divergent 模式下为 4，convergent 模式下为 3。超过 c_max 时，按 secondary 降序对 primary=+3 的条目截断，被截断溢出的条目降为 peripheral。
           - 平手判定：同级同次维度（真平手）时保持输入序。
        
        2. collision_pair 语义张力注入 (去偏规则)：
           - 门控完成后，在 selected 内部寻找结论相反对（sim >= +1 且 conclusion_conflict=true）。
           - 张力计算：tension_score = sim * 1。取最大 tension_score 的对作为 collision_pair。
           - 若 selected 内部无合适对，寻找上一 Tick 的未解决张力 (T.tick == current_tick - 1 且 unresolved_tension != null)。
           - 若依然不存在，从 LTM reasoning_chain 的 contradicts 边中寻找历史矛盾作为 fallback。
           - 选定后，格式化为 Generator 入参的 collision_anchor，强制 Generator 回应。
           
        3. DMN 反向选择 (DMN-Agent.md 调度逻辑)：
           - 触发条件：state.entropy.current_mode == "convergent"。
           - 逻辑：读取 state.stm 作为框架指纹，将 spotlight.peripheral 作为选择池，调用 DMN-agent。
           - 结果处理：返回不为 null 时，在 Step 1c 广播时作为 [框架偏移] 注入 Generator 入参。
           
        4. Intent Drift Check (意图漂移检查机制)：
           - 门控后、LTM 检索前，检测本轮 spotlight 聚焦度与意图漂移程度。
           - 计算 focus_coherence (k>=2 时，判断胜出的 k 条 spotlight 是否指向同一方向) 和 focus_drift (与上轮 core_self.focus 相比)。
           - 判定规则：coherence=-3 且 drift=+3 → 触发 ask-to-clarify (输出简报并终止当前 Tick，以 [CLARIFY] 出口退出)；coherence=-3 且 drift<=+1 → brief-back；其余 → auto-converge。
        """
        self._check_phase("WAITING_FOR_1A_BRIDGE")
        try:
            payload = json.loads(data_json)
        except json.JSONDecodeError:
            return {"error": "提交的数据必须是有效的 JSON 字符串"}
            
        ws = Workspace(self.state_doc["workspace"])
        # Mock 排序分桶
        ws.set("spotlight", "selected", payload.get("scores", []))
        
        self.state_doc["workspace"] = ws.data
        self.state_doc["current_phase"] = "WAITING_FOR_1B_RETRIEVER"
        self._save_state()
        
        return {
            "status": "success",
            "next_step": "1b_retriever",
            "instruction": "请外部 Agent 执行 Step 1b 检索提取。完成后调用 submit_1b_retriever。",
            "context_for_llm": {
                "spotlight.selected": ws.get("spotlight", "selected")
            }
        }

    def submit_1b_retriever(self, data_json: str):
        """
        处理 AI 提交的 1b_retriever 检索词汇，并与数据库 LTM 交互。
        
        【由 SKILL.md 迁移而来的 LTM 检索与多样化机制】
        1. 检索与筛选流程：
           - 构建查询上下文（拼装 focus_text 与 topic_text）。
           - FTS5 粗筛：从 SQLite 的 ltm.db 中进行 trigram 匹配，初筛出 <=20 条候选。若不足 3 条，则读取全量 graph 节点按 importance_level 降序取 top 20。
           - LLM 离散精排（离散语义打分）：对候选节点判定 focus_relevance (与当前焦点) 和 topic_relevance (与当前主题)。
           - 排序与截断：以 focus_relevance 为主，topic_relevance + time_decay 为次进行词典序排序。取 top k（k 上限为 spotlight_count 的 50%）。
        
        2. 拓扑关联提取 (Bridge 1)：
           - 语义检索获得直接相关记忆，拓扑展开获得结构相关但可能焦点无关的跨线记忆。
           - 过滤 contradicts, REM_dream, collision_dream 类型边。对端节点未在语义选中集时，以 PERIPHERAL 级注入 workspace.ltm.topological。
           
        3. 社区感知检索多样化 (Bridge 2 - Loop 12 碎片化自修复)：
           - 当 fragmentation_report 状态为 severely_fragmented，且已选中的 k 个节点全属于同一个 community 时触发。
           - 寻找 largest_other (节点数最多的其他社区)，取其中重要性最高的节点作为探针 (probe_node)，以 PERIPHERAL 级拓扑关联注入，促进碎片化整合。
        """
        self._check_phase("WAITING_FOR_1B_RETRIEVER")
        try:
            payload = json.loads(data_json)
        except json.JSONDecodeError:
            return {"error": "提交的数据必须是有效的 JSON 字符串"}
            
        ws = Workspace(self.state_doc["workspace"])
        ws.set("evidence", "retrieval_cues", payload.get("retrieval_cues", []))
        
        self.state_doc["workspace"] = ws.data
        self.state_doc["current_phase"] = "WAITING_FOR_GENERATOR"
        self._save_state()
        
        return {
            "status": "success",
            "next_step": "generator",
            "instruction": "请外部 Agent 读取 agents/generator.md，并将以下上下文传给大模型。完成后调用 submit_generator。",
            "context_for_llm": {
                "spotlight.selected": ws.get("spotlight", "selected")
            }
        }

    def submit_generator(self, data_json: str):
        self._check_phase("WAITING_FOR_GENERATOR")
        try:
            payload = json.loads(data_json)
        except json.JSONDecodeError:
            return {"error": "提交的数据必须是有效的 JSON 字符串"}
            
        ws = Workspace(self.state_doc["workspace"])
        ws.set("think", "candidates", payload.get("candidates", []))
        
        self.state_doc["workspace"] = ws.data
        self.state_doc["current_phase"] = "WAITING_FOR_CHALLENGER"
        self._save_state()
        
        return {
            "status": "success",
            "next_step": "challenger",
            "instruction": "请外部 Agent 读取 agents/challenger.md，验证 candidates。完成后调用 submit_challenger。",
            "context_for_llm": {
                "candidates": ws.get("think", "candidates")
            }
        }

    def submit_challenger(self, data_json: str):
        self._check_phase("WAITING_FOR_CHALLENGER")
        payload = json.loads(data_json)
        
        ws = Workspace(self.state_doc["workspace"])
        ws.set("think", "challenges", payload.get("challenges", []))
        
        # --- Python 底层执行 IIT 拓扑转换与因果评估 ---
        structural_edges = []
        highest_score = 0
        for chal in ws.get("think", "challenges", []):
            score = chal.get("contradiction_score", 0)
            if score >= 3:
                structural_edges.append({
                    "type": "CONTRADICTS", "from": "node_candidate", 
                    "to": "node_concept", "strength": score
                })
            highest_score = max(highest_score, score)

        ws.set("think", "structural_edges", structural_edges)
        
        # 懒评估
        from monitoring.causal_module import CausalValidator
        validator = CausalValidator(use_dowhy=True)
        causal_result = validator.validate(
            variable_names=["A", "B", "Spawn"], dag_edges=[("A", "Spawn")],
            treatments=["A"], outcomes=["B"],
            intensity_score=highest_score, intensity_threshold=3
        )
        ws.set("causal", "validation_result", causal_result)
        
        self.state_doc["workspace"] = ws.data
        self.state_doc["current_phase"] = "WAITING_FOR_CRITIC"
        self._save_state()
        
        return {
            "status": "success",
            "next_step": "critic",
            "instruction": "请外部 Agent 读取 agents/critic.md 进行最终打分。完成后调用 submit_critic。",
            "causal_system_report": causal_result["lazy_eval_status"],
            "context_for_llm": {
                "candidates": ws.get("think", "candidates"),
                "challenges": ws.get("think", "challenges")
            }
        }

    def submit_critic(self, data_json: str):
        self._check_phase("WAITING_FOR_CRITIC")
        payload = json.loads(data_json)
        
        ws = Workspace(self.state_doc["workspace"])
        ws.set("critic", "scores", payload.get("scores", []))
        
        # 模拟 Arbitrator 与 Persistence
        db_patch = {
            "add_nodes": [{"id": "spawn_x", "source_session": "debris"}],
            "add_edges": ws.get("think", "structural_edges", [])
        }
        ws.set("state", "pending_db_patch", db_patch)
        
        self.state_doc["workspace"] = ws.data
        self.state_doc["current_phase"] = "IDLE"
        self._save_state()
        
        return {
            "status": "tick_completed",
            "db_patch_generated": db_patch,
            "arbitration_result": "RESPONSE"
        }

def main():
    parser = argparse.ArgumentParser(description="Simulate Brain Gatekeeper Orchestrator")
    parser.add_argument("--action", required=True, choices=[
        "start_tick", "submit_1a_bridge", "submit_1b_retriever", 
        "submit_generator", "submit_challenger", "submit_critic"
    ])
    parser.add_argument("--query", type=str, help="用户输入 (用于 start_tick)")
    parser.add_argument("--data", type=str, help="大模型返回的 JSON 字符串")
    
    args = parser.parse_args()
    orch = StateMachineOrchestrator()
    
    if args.action == "start_tick":
        res = orch.start_tick(args.query or "")
    elif args.action == "submit_1a_bridge":
        res = orch.submit_1a_bridge(args.data or "{}")
    elif args.action == "submit_1b_retriever":
        res = orch.submit_1b_retriever(args.data or "{}")
    elif args.action == "submit_generator":
        res = orch.submit_generator(args.data or "{}")
    elif args.action == "submit_challenger":
        res = orch.submit_challenger(args.data or "{}")
    elif args.action == "submit_critic":
        res = orch.submit_critic(args.data or "{}")
        
    print(json.dumps(res, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
