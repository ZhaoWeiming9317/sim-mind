"""
Louvain 社区检测模块 - 基于 Blondel et al. (2008) JSTAT P10008

原始论文：Fast unfolding of communities in large networks
核心算法：两步迭代直到模块度收敛
    Phase 1 (局部移动): 对每个节点 i，计算将其移入邻居社区 C 的模块度增益 ΔQ
      选择增益最大的社区执行移动。重复直到无节点可移动。
    Phase 2 (社区聚合): 将同一社区的节点合并为一个超级节点，社区间的边权重
      合并为超级边权重，社区内部的边权重变为超级节点的自环权重。
    在新的超级节点图上重复 Phase 1 + Phase 2 直到模块度不再提升。

模块度增益公式 (Blondel 2008 Eq.1 变体):
    ΔQ = [Σ_in + 2k_{i,in}] / (2m) - [(Σ_tot + k_i) / (2m)]^2
       - [Σ_in / (2m) - (Σ_tot / (2m))^2 - (k_i / (2m))^2]

其中:
    - Σ_in: 目标社区 C 内部边权重之和
    - Σ_tot: 目标社区 C 所有节点的度之和
    - k_i: 节点 i 的度 (所有边权重之和)
    - k_{i,in}: 节点 i 到社区 C 内部节点的边权重之和
    - m: 图的总边权重之和

⚠️ 已知约束: Louvain 算法仅反映拓扑结构，不包含语义信息。
分割分数高不一定意味着"认知异常"——可能只是正常的功能模块化。
"""

import random
import math
from typing import Dict, List, Tuple, Set
from collections import defaultdict

class LouvainModuleDetector:
    """
    Louvain 模块度检测器 - Blondel (2008) 完整两步迭代实现

    用于检测 LTM 记忆图中的社区结构，识别认知分割状态。
    """

    def __init__(self, resolution: float = 1.0, min_community_size: int = 2):
        """
        Args:
            resolution: 分辨率参数 γ，控制社区粒度。
                        > 1 倾向于发现更多更小的社区；
                        < 1 倾向于发现更少更大的社区。
                        Blondel 原论文使用 γ=1。
            min_community_size: 最终结果中最小社区大小。
                        小于此值的社区会被合并到最近的大社区。
        """
        self.resolution = resolution
        self.min_community_size = min_community_size
        self.partition: Dict[str, int] = {}
        self.modularity: float = 0.0
        self.hierarchy_levels: int = 0

    def _build_graph_structures(
        self,
        nodes: Set[str],
        edges: List[Tuple[str, str, float]]
    ) -> Tuple[Dict[str, Dict[str, float]], Dict[str, float], float]:
        """
        构建图的邻接表、节点度和总权重

        Returns:
            (adjacency, node_degree, total_weight_2m)
            - adjacency: {node: {neighbor: weight}}
            - node_degree: {node: degree} (包含自环的两倍)
            - total_weight_2m: 2m (所有边权重之和 x 2, 自环计一次)
        """
        adjacency: Dict[str, Dict[str, float]] = {n: {} for n in nodes}
        node_degree: Dict[str, float] = {n: 0.0 for n in nodes}
        total_weight = 0.0

        for from_node, to_node, weight in edges:
            if from_node not in nodes or to_node not in nodes:
                continue

            if from_node == to_node:
                # 自环：度贡献为 2*weight (标准定义)，但边权重只计一次
                adjacency[from_node][from_node] = adjacency[from_node].get(from_node, 0.0) + weight
                node_degree[from_node] += 2.0 * weight
                total_weight += weight
            else:
                adjacency[from_node][to_node] = adjacency[from_node].get(to_node, 0.0) + weight
                adjacency[to_node][from_node] = adjacency[to_node].get(from_node, 0.0) + weight
                node_degree[from_node] += weight
                node_degree[to_node] += weight
                total_weight += weight

        two_m = 2.0 * total_weight
        return adjacency, node_degree, two_m

    def _compute_modularity(
        self,
        adjacency: Dict[str, Dict[str, float]],
        node_degree: Dict[str, float],
        partition: Dict[str, int],
        two_m: float
    ) -> float:
        """
        计算 Newman-Girvan 模块度 Q (含分辨率参数 γ)
        
        Q = (1/2m) Σ_ij [A_ij - γ k_i k_j / (2m)] δ(c_i, c_j)
        """
        if two_m == 0:
            return 0.0
            
        # 按社区汇总
        community_internal_weight: Dict[int, float] = defaultdict(float)
        community_total_degree: Dict[int, float] = defaultdict(float)
        
        for node, comm in partition.items():
            community_total_degree[comm] += node_degree.get(node, 0.0)
            for neighbor, weight in adjacency.get(node, {}).items():
                if partition.get(neighbor) == comm:
                    community_internal_weight[comm] += weight
                    
        # 无向图中每条内部边被计算了两次 (from->to 和 to->from)，除以 2
        # 自环在 adjacency 中只出现一次但度贡献为 2，此处正好抵消
        modularity = 0.0
        for comm in set(partition.values()):
            sigma_in = community_internal_weight[comm] / 2.0
            sigma_tot = community_total_degree[comm]
            modularity += sigma_in / (two_m / 2.0) - self.resolution * (sigma_tot / two_m) ** 2
            
        return modularity

    def _phase1_local_moving(
        self,
        adjacency: Dict[str, Dict[str, float]],
        node_degree: Dict[str, float],
        partition: Dict[str, int],
        two_m: float
    ) -> bool:
        """
        Phase 1: 局部移动阶段
        
        对每个节点计算移入邻居社区的模块度增益 ΔQ (Blondel 2008 公式):
        ΔQ = [k_{i,in} / m - Σ_tot * k_i / (2m^2)]
        
        其中 k_{i,in} 是节点 i 到目标社区的连接权重总和。
        
        Returns:
            是否有任何节点被移动
        """
        if two_m == 0:
            return False
            
        m = two_m / 2.0
        nodes = list(partition.keys())
        random.shuffle(nodes)
        
        # 预计算每个社区的 Σ_tot (社区内所有节点度之和)
        community_total_degree: Dict[int, float] = defaultdict(float)
        for node, comm in partition.items():
            community_total_degree[comm] += node_degree.get(node, 0.0)
            
        any_moved = False
        improved = True
        
        while improved:
            improved = False
            random.shuffle(nodes)
            
            for node in nodes:
                current_comm = partition[node]
                k_i = node_degree.get(node, 0.0)
                
                if k_i == 0:
                    continue
                    
                # 计算节点到各邻居社区的连接权重
                neighbor_comm_weights: Dict[int, float] = defaultdict(float)
                for neighbor, weight in adjacency.get(node, {}).items():
                    if neighbor == node:
                        continue
                    neighbor_comm_weights[partition[neighbor]] += weight
                    
                # 计算从当前社区移出的"损失"
                k_i_in_current = neighbor_comm_weights.get(current_comm, 0.0)
                sigma_tot_current = community_total_degree[current_comm] - k_i
                
                # 移出增益 (负的损失)
                delta_remove = (k_i_in_current / m
                                  - self.resolution * sigma_tot_current * k_i / (2.0 * m * m))
                                  
                # 对每个邻居社区计算移入增益
                best_comm = current_comm
                best_delta = 0.0
                
                for target_comm, k_i_in_target in neighbor_comm_weights.items():
                    if target_comm == current_comm:
                        continue
                        
                    sigma_tot_target = community_total_degree[target_comm]
                    
                    # 移入增益
                    delta_add = (k_i_in_target / m
                                 - self.resolution * sigma_tot_target * k_i / (2.0 * m * m))
                                 
                    # 净增益 = 移入增益 - 移出增益
                    net_delta = delta_add - delta_remove
                    
                    if net_delta > best_delta:
                        best_delta = net_delta
                        best_comm = target_comm
                        
                # 执行移动
                if best_comm != current_comm and best_delta > 1e-10:
                    # 更新社区度数
                    community_total_degree[current_comm] -= k_i
                    community_total_degree[best_comm] += k_i
                    partition[node] = best_comm
                    improved = True
                    any_moved = True
                    
        return any_moved

    def _phase2_aggregate(
        self,
        adjacency: Dict[str, Dict[str, float]],
        node_degree: Dict[str, float],
        partition: Dict[str, int]
    ) -> Tuple[Set[str], List[Tuple[str, str, float]], Dict[str, int]]:
        """
        Phase 2: 社区聚合阶段
        
        将同一社区的节点合并为超级节点：
        - 社区内部边权重 -> 超级节点的自环权重
        - 社区间边权重 -> 超级节点间的边权重 (合并)
        
        Returns:
            (new_nodes, new_edges, super_node_to_comm)
            - new_nodes: 超级节点集合 (用社区 ID 的字符串表示)
            - new_edges: 超级节点图的边列表
            - super_node_to_comm: 超级节点 -> 自身社区 ID
        """
        # 收集所有唯一社区
        communities = set(partition.values())
        super_nodes = {str(comm) for comm in communities}
        
        # 计算社区间和社区内的边权重
        inter_community_weight: Dict[Tuple[int, int], float] = defaultdict(float)
        intra_community_weight: Dict[int, float] = defaultdict(float)
        
        for node, neighbors in adjacency.items():
            node_comm = partition[node]
            for neighbor, weight in neighbors.items():
                neighbor_comm = partition[neighbor]
                if node_comm == neighbor_comm:
                    # 社区内部边 (无向图中每条边被遍历两次，各计 0.5)
                    intra_community_weight[node_comm] += weight / 2.0
                else:
                    # 社区间边 (同理，每条边被遍历两次)
                    pair = (min(node_comm, neighbor_comm), max(node_comm, neighbor_comm))
                    inter_community_weight[pair] += weight / 2.0
                    
        # 构建超级节点图的边列表
        new_edges: List[Tuple[str, str, float]] = []
        
        # 自环 (社区内部权重)
        for comm, weight in intra_community_weight.items():
            if weight > 0:
                new_edges.append((str(comm), str(comm), weight))
                
        # 社区间边
        for (comm_a, comm_b), weight in inter_community_weight.items():
            if weight > 0:
                new_edges.append((str(comm_a), str(comm_b), weight))
                
        # 每个超级节点的初始社区就是自己
        super_node_partition = {str(comm): i for i, comm in enumerate(communities)}
        
        return super_nodes, new_edges, super_node_partition

    def detect_communities(
        self,
        nodes: Set[str],
        edges: List[Tuple[str, str, float]]
    ) -> Dict[str, List[str]]:
        """
        使用完整 Louvain 两步迭代检测社区结构
        
        算法流程 (严格按 Blondel 2008):
        1. 初始化: 每个节点自成一个社区
        2. Phase 1: 局部移动，直到收敛
        3. Phase 2: 社区聚合为超级节点
        4. 在超级节点图上重复 Phase 1 + Phase 2
        5. 直到 Phase 1 不再产生移动 (模块度收敛)
        6. 后处理: 合并小于 min_community_size 的社区
        
        Args:
            nodes: 原始节点 ID 集合
            edges: 原始边列表 [(from, to, weight), ...]
            
        Returns:
            社区划分 {community_label: [原始节点 ID 列表]}
        """
        if not nodes or not edges:
            return {}
            
        # 构建图
        adjacency, node_degree, two_m = self._build_graph_structures(nodes, edges)
        if two_m == 0:
            return {}
            
        # 初始化: 每个节点自成一个社区
        partition = {node: i for i, node in enumerate(sorted(nodes))}
        
        # 记录"原始节点 -> 当前层社区"的映射
        # 每次 Phase 2 聚合后，需要更新这个映射
        original_node_to_community: Dict[str, int] = partition.copy()
        
        # 当前层的图数据
        current_adjacency = adjacency
        current_node_degree = node_degree
        current_partition = partition
        current_two_m = two_m
        current_nodes = nodes.copy()
        
        self.hierarchy_levels = 0
        max_levels = 20
        
        while self.hierarchy_levels < max_levels:
            # Phase 1: 局部移动
            moved = self._phase1_local_moving(
                current_adjacency, current_node_degree,
                current_partition, current_two_m
            )
            
            if not moved:
                break
                
            self.hierarchy_levels += 1
            
            # 检查社区数量是否减少
            unique_communities = set(current_partition.values())
            if len(unique_communities) >= len(current_nodes):
                break
                
            # 更新原始节点到社区的映射
            if self.hierarchy_levels == 1:
                # 第一层直接用 partition
                original_node_to_community = current_partition.copy()
            else:
                # 后续层: 超级节点名是上一层的社区ID字符串
                # 需要把原始节点的社区映射更新为当前层的社区
                new_mapping: Dict[str, int] = {}
                for orig_node, prev_comm in original_node_to_community.items():
                    super_node_name = str(prev_comm)
                    new_mapping[orig_node] = current_partition.get(super_node_name, prev_comm)
                original_node_to_community = new_mapping
                
            # Phase 2: 社区聚合
            new_nodes, new_edges, new_partition = self._phase2_aggregate(
                current_adjacency, current_node_degree, current_partition
            )
            
            if len(new_nodes) >= len(current_nodes):
                break
                
            # 在超级节点图上重建数据结构
            current_nodes = new_nodes
            current_adjacency, current_node_degree, current_two_m = \
                self._build_graph_structures(new_nodes, new_edges)
            current_partition = new_partition
            
        # 后处理: 合并小社区
        self.partition = original_node_to_community
        self._merge_small_communities(adjacency)
        
        # 计算最终模块度
        self.modularity = self._compute_modularity(
            adjacency, node_degree, self.partition, two_m
        )
        
        # 转换为 {社区标签: [节点列表]} 格式
        communities: Dict[str, List[str]] = defaultdict(list)
        for node, comm in self.partition.items():
            communities[str(comm)].append(node)
            
        return dict(communities)

    def _merge_small_communities(self, adjacency: Dict[str, Dict[str, float]]):
        """将小于 min_community_size 的社区合并到连接最强的邻居社区"""
        community_sizes: Dict[int, int] = defaultdict(int)
        for comm in self.partition.values():
            community_sizes[comm] += 1
            
        small_comms = {comm for comm, size in community_sizes.items()
                       if size < self.min_community_size}
                       
        if not small_comms:
            return
            
        for node, comm in list(self.partition.items()):
            if comm not in small_comms:
                continue
                
            # 找到连接权重最大的非小社区
            neighbor_comm_weight: Dict[int, float] = defaultdict(float)
            for neighbor, weight in adjacency.get(node, {}).items():
                n_comm = self.partition.get(neighbor)
                if n_comm is not None and n_comm not in small_comms:
                    neighbor_comm_weight[n_comm] += weight
                    
            if neighbor_comm_weight:
                best_comm = max(neighbor_comm_weight.items(), key=lambda x: x[1])[0]
                self.partition[node] = best_comm

    def check_fragmentation(
        self,
        communities: Dict[str, List[str]],
        total_nodes: int
    ) -> Dict:
        """
        检查认知分割状态
        
        分割判定基于两个维度:
        1. 社区数量与节点总数的比值 (越高越碎片化)
        2. 社区大小的不平衡性 (越不平衡越碎片化)
        
        Args:
            communities: detect_communities() 的返回值
            total_nodes: 节点总数
            
        Returns:
            分割状态报告
        """
        num_communities = len(communities)
        
        if num_communities <= 1:
            return {
                "is_fragmented": False,
                "num_communities": num_communities,
                "fragmentation_score": 0.0,
                "modularity": self.modularity,
                "status": "unified",
                "hierarchy_levels": self.hierarchy_levels
            }
            
        community_sizes = sorted([len(n) for n in communities.values()], reverse=True)
        avg_size = sum(community_sizes) / len(community_sizes)
        variance = sum((x - avg_size) ** 2 for x in community_sizes) / len(community_sizes)
        coefficient_of_variation = math.sqrt(variance) / avg_size if avg_size > 0 else 0
        
        # 分割分数: 社区占比 x 0.5 + 大小不平衡性 x 0.3 + 最大最小差异 x 0.2
        ratio_score = num_communities / max(total_nodes, 1)
        imbalance_score = min(coefficient_of_variation, 2.0) / 2.0
        range_score = 1.0 - (community_sizes[-1] / community_sizes[0]) if community_sizes[0] > 0 else 0
        
        fragmentation_score = 0.5 * ratio_score + 0.3 * imbalance_score + 0.2 * range_score
        fragmentation_score = min(fragmentation_score, 1.0)
        
        # 状态判定
        if num_communities >= total_nodes * 0.5:
            status = "severely_fragmented"
        elif num_communities >= total_nodes * 0.3:
            status = "moderately_fragmented"
        elif num_communities >= 3 and fragmentation_score > 0.4:
            status = "mildly_fragmented"
        elif num_communities >= 3:
            status = "well_modularized"
        else:
            status = "well_modularized"
            
        return {
            "is_fragmented": status not in ("unified", "well_modularized"),
            "num_communities": num_communities,
            "community_sizes": community_sizes,
            "fragmentation_score": round(fragmentation_score, 4),
            "modularity": round(self.modularity, 4),
            "status": status,
            "hierarchy_levels": self.hierarchy_levels
        }

    def get_report(self) -> Dict:
        """获取完整检测报告"""
        return {
            "modularity": round(self.modularity, 4),
            "num_communities": len(set(self.partition.values())),
            "hierarchy_levels": self.hierarchy_levels,
            "partition": self.partition,
            "resolution": self.resolution,
            "min_community_size": self.min_community_size
        }

def create_ltm_detector(
    resolution: float = 1.0,
    min_community_size: int = 2
) -> LouvainModuleDetector:
    """
    创建用于 sleep-cycle Step 3.5 的 LTM 模块度检测器
    
    Args:
        resolution: 分辨率参数 γ (默认 1.0, Blondel 原论文值)
        min_community_size: 最小社区大小 (默认 2, 单节点社区会被合并)
        
    Returns:
        配置好的 LouvainModuleDetector 实例
    """
    return LouvainModuleDetector(
        resolution=resolution,
        min_community_size=min_community_size
    )

def apply_cd_weight_correction(
    edges: List[Tuple[str, str, float]],
    cd_edges: List[Dict],
    node_agent_map: Dict[str, str],
    cd_boost_scale: float = 0.5
) -> List[Tuple[str, str, float]]:
    """
    用 CD 因果密度修正 LTM 边权重 (agent 选择机制在离线侧的落地)
    
    核心语义:
    CD 量化了 agent 之间因果交互的密度。CD 高的 agent 配对产生的 LTM 边
    获得更高拓扑权重 -> 在 Louvain 社区检测中更难被分割 -> 保留更强的整合结构。
    这等价于 "CD 作为 agent 选择机制，在离线侧影响记忆的保留-淘汰"。
    
    Args:
        edges: LTM reasoning_chain 边列表 [(from_id, to_id, strength), ...]
        cd_edges: causal_density.py 输出的 edges 列表，
            每条为 {"from": "agent_a", "to": "agent_b", "cte": 0.0~1.0}
        node_agent_map: LTM 节点 id -> 关联 agent 名的映射
            (通过 node 的 source_session 或 importance_vector 归属推断)
        cd_boost_scale: CD 修正幅度系数 (默认 0.5，最大上浮 50%)
        
    Returns:
        修正后的边列表 [(from_id, to_id, adjusted_strength), ...]
        与输入格式完全一致，可直接传入 detect_communities()
    """
    if not cd_edges:
        return edges
        
    # 构建 agent_pair -> cte 的快速查找表 (无向，正反都可匹配)
    cd_lookup: Dict[Tuple[str, str], float] = {}
    for entry in cd_edges:
        agent_from = entry.get("from", "")
        agent_to = entry.get("to", "")
        cte = entry.get("cte", 0.0)
        if agent_from and agent_to:
            pair = (min(agent_from, agent_to), max(agent_from, agent_to))
            cd_lookup[pair] = max(cd_lookup.get(pair, 0.0), cte)
            
    corrected_edges: List[Tuple[str, str, float]] = []
    for from_id, to_id, strength in edges:
        agent_a = node_agent_map.get(from_id, "")
        agent_b = node_agent_map.get(to_id, "")
        
        if agent_a and agent_b and agent_a != agent_b:
            pair = (min(agent_a, agent_b), max(agent_a, agent_b))
            cd_factor = cd_lookup.get(pair, 0.0)
        else:
            cd_factor = 0.0
            
        adjusted = strength * (1.0 + cd_boost_scale * cd_factor)
        corrected_edges.append((from_id, to_id, round(adjusted, 6)))
        
    return corrected_edges
