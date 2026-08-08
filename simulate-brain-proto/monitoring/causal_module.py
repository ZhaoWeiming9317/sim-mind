# Causal Validation 模块 - 基于 DoWhy 的形式化因果验证
#
# 封装 Pearl 的 do-calculus、back-door/front-door 准则和 collider 偏差检测，
# 用于 simulate-brain 的 Step 1c.5 因果形式化验证层。
#
# 核心能力：
# 1. Collider 检测：识别多图汇聚节点，判断条件化后是否打开非因果路径
# 2. Back-door 准则：基于图论识别需要控制的混淆因子
# 3. Front-door 准则：当中介变量可观测时，提供备选识别策略
# 4. DAG 结构验证：验证因果图拓扑合法性（无环、节点引用正确）
#
# v2 变更：去掉 DoWhy 效应估计（回归值在 simulate-brain 认知语义空间无对照物），
# DoWhy 仅用于建模结构验证 + back-door/front-door 识别，不执行效应估计。
#
# 已知约束：
# - DoWhy 依赖 DAG 的准确性 (Garbage In -> Garbage Out)
# - 本模块不执行因果发现 (discovery)，因果图由 Causal Validator LLM 语义层提供
# - simulate-brain 的因果依赖是认知流依赖（高散、非线性、语义依赖），统计回归估计无效
#
# 用法：
# from monitoring.causal_module import CausalValidator
#
# validator = CausalValidator()
# result = validator.validate(
#     variable_names=["LLM语义能力", "形式化数学工具", "因果推理准确性"],
#     dag_edges=[("LLM语义能力", "因果推理准确性"), ("形式化数学工具", "因果推理准确性")],
#     treatments=["LLM语义能力"],
#     outcomes=["因果推理准确性"]
# )
#

import json
from typing import Dict, Tuple, List, Optional, Any
from collections import defaultdict

import numpy as np

# pandas 仅在 DoWhy 路径需要，纯图论 fallback 不依赖
_PANDAS_AVAILABLE = False
try:
    import pandas as pd # noqa: F401
    _PANDAS_AVAILABLE = True
except ImportError:
    pass

_DOWHY_AVAILABLE = False
try:
    import dowhy
    from dowhy import CausalModel
    _DOWHY_AVAILABLE = True
except ImportError:
    pass

class CausalValidator:
    """
    因果形式化验证路 - 封装 DoWhy 进行 collider 检测、back-door/front-door 准则和 do-calculus。

    设计原则：
    - DoWhy 是可选的依赖 (fallback 纯图论分析)
    - 因果图中 LLM 仅作推荐，本模块只做前向科学验证
    """
    def __init__(self, use_dowhy: bool = True, random_seed: int = 42):
        self.use_dowhy = use_dowhy
        self.random_seed = random_seed

    def _check_dowhy(self) -> bool:
        return _DOWHY_AVAILABLE

    # --- PUBLIC API ---

    def validate(
        self,
        variable_names: List[str],
        dag_edges: List[Tuple[str, str]],
        treatments: List[str],
        outcomes: List[str],
        intensity_score: int = 5,
        intensity_threshold: int = 3
    ) -> Dict[str, Any]:
        """
        执行形式化因果图验证，输入LLM提取的图结构与执行参数，检测是否有Collider、后门路径等。

        Args:
            variable_names: 因果图中的所有变量名
            dag_edges: 有向图的边, 如 [(from, to), ...]
            treatments: treatment 变量 (干预因果源)
            outcomes: outcome 变量 (结果因果源)
            intensity_score: 碰撞强度分数 (默认 5 保证触发)
            intensity_threshold: 触发 DoWhy 的最小分数阈值 (默认 3)
        """
        results: Dict[str, Any] = {
            "dag_validation": self._validate_dag(variable_names, dag_edges),
            "collider_detection": self._detect_colliders_graph(dag_edges),
            "backdoor_identification": {},
            "frontdoor_identification": {},
            "do_calculus_estimand": {},
            "confounder_warnings": [],
            "summary": "",
            "lazy_eval_status": "untriggered"
        }

        if not results["dag_validation"]["is_valid_dag"]:
            results.update({
                "status": "invalid_dag",
                "error": results["dag_validation"].get("error", "DAG 拓扑验证失败"),
            })
            return results

        # Collider bias 检查
        colliders = results["collider_detection"]
        results["confounder_warnings"] = self._generate_collider_warnings(colliders, treatments, outcomes)

        # DoWhy 验证 (如果可用) - 懒评估触发机制
        if self._check_dowhy() and intensity_score >= intensity_threshold:
            dowhy_results = self._run_dowhy(
                variable_names, dag_edges, treatments, outcomes
            )
            results.update(dowhy_results)
            results["lazy_eval_status"] = "dowhy_triggered"
        else:
            # 纯图论 fallback (DoWhy 不可用，或者强度太低未触发)
            results["backdoor_identification"] = self._identify_backdoor_graph(
                dag_edges, treatments, outcomes, variable_names
            )
            if self._check_dowhy():
                results["lazy_eval_status"] = "dowhy_skipped_low_intensity"
                note_text = f"碰撞强度 ({intensity_score}) 小于阈值 ({intensity_threshold})，懒加载机制跳过了 DoWhy 验证"
            else:
                results["lazy_eval_status"] = "dowhy_unavailable"
                note_text = "DoWhy 不可用，仅做纯 back-door 识别，v2 不做效应估计"
                
            results["do_calculus_estimand"] = {
                "method": "graph_only",
                "note": note_text,
            }

        # 汇总
        results["summary"] = self._build_summary(results)
        return results

    # --- DAG Validation -----------------
    def _validate_dag(
        self, variable_names: List[str], dag_edges: List[Tuple[str, str]]
    ) -> Dict[str, Any]:
        """验证 DAG 结构有效性"""
        result: Dict[str, Any] = {
            "is_valid_dag": True,
            "nodes": len(variable_names),
            "edges": len(dag_edges),
        }

        if len(variable_names) == 0:
            result["is_valid_dag"] = False
            result["error"] = "变量列表为空"
            return result

        if len(dag_edges) == 0:
            result["is_valid_dag"] = False
            result["error"] = "无边，无法构成因果图"
            return result

        # 检查所有引用的节点都在 variable_names 中
        all_nodes = set(variable_names)
        for src, dst in dag_edges:
            if src not in all_nodes:
                result["is_valid_dag"] = False
                result["error"] = f"边引用未知节点: {src}"
                return result
            if dst not in all_nodes:
                result["is_valid_dag"] = False
                result["error"] = f"边引用未知节点: {dst}"
                return result

        # 检查是否有环 (DFS)
        if self._has_cycle(variable_names, dag_edges):
            result["is_valid_dag"] = False
            result["error"] = "DAG 中存在环"
            return result

        return result

    def _has_cycle(self, nodes: List[str], edges: List[Tuple[str, str]]) -> bool:
        """DFS 检测有向环"""
        adjacency: Dict[str, List[str]] = {n: [] for n in nodes}
        for src, dst in edges:
            adjacency[src].append(dst)

        WHITE, GRAY, BLACK = 0, 1, 2
        colors: Dict[str, int] = {n: WHITE for n in nodes}

        def dfs(node: str) -> bool:
            colors[node] = GRAY
            for neighbor in adjacency[node]:
                if colors[neighbor] == GRAY:
                    return True
                if colors[neighbor] == WHITE and dfs(neighbor):
                    return True
            colors[node] = BLACK
            return False

        for node in nodes:
            if colors[node] == WHITE:
                if dfs(node):
                    return True
        return False

    # === Collider Detection (图论, 不依赖 DoWhy) ==============================

    def _detect_colliders_graph(
        self, dag_edges: List[Tuple[str, str]]
    ) -> List[Dict[str, Any]]:
        """检测 collider 节点 (因果网中 in_degree >= 2)"""
        # Collider 的风险是当条件化 (condition on) collider 节点时，
        # 会打开其实独立的两个源头节点间的非因果假性关联 (collider bias)。
        # 在 simulate-brain 中，collider 节点映射到：
        # - Step 1a-bridge: 竞争门控 (condition on spotlight -> 单图出)
        # - Step 1d Critic: 多因子评分 (将 Generator/Challenger/证据 -> 单一评分)
        # - Step 2 Arbitrator: 最终因果裁决

        in_degree: Dict[str, int] = defaultdict(int)
        parents_map: Dict[str, List[str]] = defaultdict(list)

        for src, dst in dag_edges:
            in_degree[dst] += 1
            parents_map[dst].append(src)

        colliders = []
        for node, degree in in_degree.items():
            if degree >= 2:
                parents = parents_map[node]
                # 检查是否有至少两条来自不同父节点
                unique_parents = list(set(parents))
                if len(unique_parents) >= 2:
                    colliders.append({
                        "collider_node": node,
                        "parents": unique_parents,
                        "in_degree": degree,
                        "risk": (
                            "条件化节点 '{}' 会打开 '{}' <--> '{}' 的非因果路径 (collider bias)。"
                        ).format(node, unique_parents[0], unique_parents[1]),
                        "suggested_action": (
                            "在认知流中不对 '{}' 条件化，或使用 do-calculus 的 back-door 准则"
                            "选择不经过此节点的备选路径"
                        ).format(node),
                        "simulate_brain_mapping": self._map_collider_to_step(node),
                    })

        return colliders

    def _map_collider_to_step(self, node_name: str) -> str:
        """将 collider 节点映射到 simulate-brain 的认知步骤"""
        mapping = {
            "bridge": "Step 1a-bridge (Cowan 4±1 竞争门控)",
            "critic": "Step 1d (Critic 多因子评分集合)",
            "arbitrator": "Step 2 (Arbitrator 因果最终裁决)",
            "spotlight": "Step 1a (Attention Gate 聚焦)",
            "entropy": "Step 2 阶段 1 (Entropy Monitor 状态机)",
        }
        node_lower = node_name.lower()
        for key, step_name in mapping.items():
            if key in node_lower:
                return step_name
        return "未知映射已默认认知步骤 ({})".format(node_name)

    # === Back-door / Front-door Identification (图论, 不依赖 DoWhy) ============

    def _identify_backdoor_graph(
        self,
        dag_edges: List[Tuple[str, str]],
        treatments: List[str],
        outcomes: List[str],
        variable_names: List[str]
    ) -> Dict[str, Any]:
        """图论 back-door 准则识别。"""
        # Back-door 准则：一组变量 Z 满足 back-door 准则当且仅当：
        # 1. Z 中没有任何节点是 treatment 的后代
        # 2. Z 阻断了 treatment 和 outcome 之间所有包含指向 treatment 的边的路径
        #
        # 简化实现：找出同时指向 treatment 和 outcome 的共同祖先 (confounder)

        # 构建反向邻接表 (找祖先)
        reverse_adj: Dict[str, List[str]] = {n: [] for n in variable_names}
        for src, dst in dag_edges:
            reverse_adj[dst].append(src)

        def get_ancestors(node: str) -> set:
            """获取节点的所有祖先"""
            ancestors = set()
            stack = [node]
            visited = set()
            while stack:
                current = stack.pop()
                if current in visited:
                    continue
                visited.add(current)
                for parent in reverse_adj.get(current, []):
                    if parent != current:
                        ancestors.add(parent)
                        stack.append(parent)
            return ancestors

        # 找同时是 treatment 和 outcome 祖先的节点
        confounders = []
        all_treatment_ancestors = set()
        for t in treatments:
            all_treatment_ancestors |= get_ancestors(t)

        all_outcome_ancestors = set()
        for o in outcomes:
            all_outcome_ancestors |= get_ancestors(o)

        common_ancestors = all_treatment_ancestors & all_outcome_ancestors
        # 排除 treatment 和 outcome 自身
        common_ancestors = common_ancestors - set(treatments) - set(outcomes)

        # 检查 common_ancestors 中那些不在 treatment 的后代集合中
        treatment_descendants = set()
        forward_adj: Dict[str, List[str]] = {n: [] for n in variable_names}
        for src, dst in dag_edges:
            forward_adj[src].append(dst)
        for t in treatments:
            stack = [t]
            while stack:
                current = stack.pop()
                if current in treatment_descendants:
                    continue
                treatment_descendants.add(current)
                for child in forward_adj.get(current, []):
                    stack.append(child)

        for ancestor in sorted(common_ancestors):
            if ancestor not in treatment_descendants:
                confounders.append(ancestor)

        return {
            "method": "graph_based_backdoor",
            "backdoor_set": confounders,
            "confounder_count": len(confounders),
            "interpretation": (
                "识别到 {} 个混淆因子需控制: {} —— "
                "在估计因果效应时必须条件化这些变量以阻断 back-door 路径"
            ).format(len(confounders), confounders) if confounders else "未检测到需要控制的混淆因子",
        }

    # ==========================================================================
    # DoWhy 集成 (条件性，仅当 dowhy 可用)
    # ==========================================================================

    def _run_dowhy(
        self,
        variable_names: List[str],
        dag_edges: List[Tuple[str, str]],
        treatments: List[str],
        outcomes: List[str]
    ) -> Dict[str, Any]:
        """使用 DoWhy 执行因果结构验证 (仅建模图 + backdoor/front-door 识别，不做效应估计)"""
        try:
            import dowhy
            from dowhy import CausalModel
            import pandas as pd

            # 生成最小模拟数据 (仅用于 DoWhy 建图，不做效应估计)
            np.random.seed(self.random_seed)
            data_dict = {v: np.random.randn(10) for v in variable_names}
            data = pd.DataFrame(data_dict)

            # 构建因果模型
            model = CausalModel(
                data=data,
                treatment=treatments,
                outcome=outcomes,
                graph=self._edges_to_dot(dag_edges),
            )

            results: Dict[str, Any] = {}
            results["dag_visualized"] = True

            # Back-door / Front-door identification
            try:
                identified_estimand = model.identify_effect(
                    proceed_when_unidentifiable=True
                )
                results["backdoor_identification"] = self._parse_estimand(identified_estimand)
                results["frontdoor_identification"] = self._parse_frontdoor(identified_estimand)
            except Exception as e:
                results["backdoor_identification"] = {
                    "method": "dowhy_identify",
                    "error": str(e),
                }

            # v2: 不做 do-calculus 效应估计
            # simulate-brain 的因果依赖是认知流依赖 (高散、非线性、语境依赖)，
            # 线性回归估计值在认知语义空间无对照物，仅做 DAG 结构验证
            results["do_calculus_estimate"] = {
                "method": "dowhy_structure_only",
                "note": (
                    "v2 仅做 DAG 结构验证 + back-door/front-door 识别。"
                    "认知中的因果效应是离散、非线性、语境依赖的决策过程，"
                    "不做 do-calculus 效应估计"
                ),
            }

            return results

        except ImportError:
            return {
                "backdoor_identification": {"method": "dowhy_unavailable", "error": "DoWhy 未安装"},
                "do_calculus_estimate": {"method": "dowhy_unavailable", "note": "回退到图论分析"},
            }
        except Exception as e:
            return {
                "backdoor_identification": {"method": "dowhy_error", "error": str(e)},
                "do_calculus_estimate": {"method": "dowhy_error", "error": str(e)},
            }

    def _generate_synthetic_data(
        self,
        variable_names: List[str],
        dag_edges: List[Tuple[str, str]],
        n_samples: int,
        effect_strength: float,
    ) -> "pd.DataFrame":
        """生成模拟数据 (仅用于 DoWhy 建图的结构验证)"""
        import pandas as pd

        np.random.seed(self.random_seed)
        data_dict = {v: np.random.randn(n_samples) for v in variable_names}

        # 按拓扑序注入因果效应
        for src, dst in dag_edges:
            if src in data_dict and dst in data_dict:
                data_dict[dst] += effect_strength * data_dict[src]

        return pd.DataFrame(data_dict)

    def _edges_to_dot(self, dag_edges: List[Tuple[str, str]]) -> str:
        """将边列表转为 DOT 格式字符串 (DoWhy graph 参数格式)"""
        lines = ["digraph {"]
        for src, dst in dag_edges:
            # DOT 节点名不能有空格或特殊字符，需要加引号
            safe_src = '"{}"'.format(src)
            safe_dst = '"{}"'.format(dst)
            lines.append("  {} -> {};".format(safe_src, safe_dst))
        lines.append("}")
        return "\n".join(lines)

    def _parse_estimand(self, identified_estimand) -> Dict[str, Any]:
        """从 DoWhy identified_estimand 中提取 back-door 变量"""
        result: Dict[str, Any] = {
            "method": "dowhy_identify",
            "backdoor_set": [],
            "interpretation": "",
        }
        try:
            if hasattr(identified_estimand, 'get_backdoor_variables'):
                backdoor_vars = list(identified_estimand.get_backdoor_variables())
                result["backdoor_set"] = backdoor_vars
                if backdoor_vars:
                    result["interpretation"] = (
                        "Dowhy back-door 准则控制混淆因子: {} —— "
                        "条件化这些变量以阻断 treatment->outcome 的 back-door 路径"
                    ).format(backdoor_vars)
                else:
                    result["interpretation"] = "未检测到需控制的 back-door 混淆因子 (DAG 可能满足无混淆假设)"
        except Exception as e:
            result["error"] = str(e)
        return result

    def _parse_frontdoor(self, identified_estimand) -> Dict[str, Any]:
        """从 DoWhy identified_estimand 中提取 front-door 变量"""
        result: Dict[str, Any] = {
            "method": "dowhy_frontdoor",
            "frontdoor_set": [],
            "available": False,
        }
        try:
            if hasattr(identified_estimand, 'get_frontdoor_variables'):
                frontdoor_vars = list(identified_estimand.get_frontdoor_variables())
                if frontdoor_vars:
                    result["frontdoor_set"] = frontdoor_vars
                    result["available"] = True
                    result["interpretation"] = (
                        "Dowhy front-door 准则可用 (中介变量 {} 可观测)，"
                        "提供备选因果识别路径"
                    ).format(frontdoor_vars)
        except Exception:
            pass
        return result

    # ==========================================================================
    # Warnings & Summary
    # ==========================================================================

    def _generate_collider_warnings(
        self,
        colliders: List[Dict[str, Any]],
        treatments: List[str],
        outcomes: List[str],
    ) -> List[Dict[str, Any]]:
        """生成 collider bias 的结构化预警"""
        warnings = []
        for c in colliders:
            # 检查 collider 是否在 treatment-outcome 路径上
            parents = set(c["parents"])
            if parents & set(treatments):
                warnings.append({
                    "type": "collider_on_treatment_path",
                    "collider_node": c["collider_node"],
                    "severity": "high",
                    "message": (
                        "Collider 节点 '{}' 位于 treatment 路径上，"
                        "条件化此节点将打开 collider bias。"
                        "建议：在 Critic 评分中对此节点的条目施加 -0.1 偏差折扣"
                    ).format(c["collider_node"]),
                })
        return warnings

    def _build_summary(self, results: Dict[str, Any]) -> Dict[str, Any]:
        """构建验证汇总"""
        colliders = results.get("collider_detection", [])
        confounders = results.get("backdoor_identification", {}).get("backdoor_set", [])
        do_estimate = results.get("do_calculus_estimate", {})

        return {
            "total_nodes": results.get("dag_validation", {}).get("nodes", 0),
            "total_edges": results.get("dag_validation", {}).get("edges", 0),
            "collider_count": len(colliders),
            "confounder_count": len(confounders),
            "has_do_calculus_support": "causal_estimate" in do_estimate,
            "dowhy_available": self._check_dowhy(),
        }

    # =====================================================================
    # 便捷方法: 输出 JSON
    # =====================================================================

    def validate_to_json(
        self,
        variable_names: List[str],
        dag_edges: List[Tuple[str, str]],
        treatments: List[str],
        outcomes: List[str],
        **kwargs,
    ) -> str:
        """
        执行验证并返回格式化的 JSON 字符串.

        编排器通过 shell 调用此方法获取结果:
            python3 -c "
            from monitoring.causal_module import CausalValidator
            import sys, json
            v = CausalValidator()
            print(v.validate_to_json(...))
            "
        """
        result = self.validate(
            variable_names, dag_edges, treatments, outcomes, **kwargs
        )
        return json.dumps(result, ensure_ascii=False, indent=2)

# =====================================================================
# 便捷工厂函数 (对标 louvain_module.create_ltm_detector)
# =====================================================================

def create_causal_validator(
    use_dowhy: bool = True,
    random_seed: int = 42,
) -> CausalValidator:
    """
    创建用于 simulate-brain Step 1c.5 的因果验证器.

    Args:
        use_dowhy: 是否尝试使用 DoWhy (回退到图论，不影响核心功能)
        random_seed: 模拟数据随机种子

    Returns:
        配置好的 CausalValidator 实例
    """
    return CausalValidator(use_dowhy=use_dowhy, random_seed=random_seed)

# =====================================================================
# 编排器执行脚本模板 (供 shell 调用)
# =====================================================================

ORCHESTRATOR_SCRIPT_TEMPLATE = '''
import json, sys
sys.path.insert(0, "{skill_dir}")
from monitoring.causal_module import CausalValidator

# === 输入：LLM 提取的因果图 ===
variable_names = {variable_names}
dag_edges = {dag_edges}
treatments = {treatments}
outcomes = {outcomes}

validator = CausalValidator(use_dowhy=True)
result = validator.validate(
    variable_names=variable_names,
    dag_edges=dag_edges,
    treatments=treatments,
    outcomes=outcomes
)
print(json.dumps(result, ensure_ascii=False, indent=2))
'''

"""
编排器使用模板:
    1. 从 Causal Validator Phase 1 输出中提取 variable_names, dag_edges, treatments, outcomes
    2. 填充到 ORCHESTRATOR_SCRIPT_TEMPLATE 中
    3. shell 执行 python3 /tmp/causal_validate_{session_id}_{tick}.py
    4. 解析 JSON 输出
"""
