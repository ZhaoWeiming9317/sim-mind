# PRE_TICK_GATE - 自动触发判断

⚠️ **触发词已废弃。** 编排器在收到用户每条消息后，不依赖关键词匹配判断是否走 Tick，而是执行 Pre-Tick Gate 自动判断。

## 单轮场景: Perplexity 自适应路由

借鉴 Lu et al. (2025) CAR (arXiv:2505.15154) 方案：

1. **生成短答案**：编排器对用户问题生成一个 1~3 句的简短回答 (不调用 sub agent)

2. **规则检查 (外部锚点) ** ⚠️ 优先于自评：编排器先执行硬性规则检测，**命中任一 -> 直接触发 Tick，跳过自评**：

| 规则 | 触发关键词/条件 |
| --- | --- |
| 设计架构类 | 设计、架构、方案、策略、重构 |
| 分析探究类 | 为什么、原因、对比、区别、影响、本质 |
| 编码实现类 | 实现、函数、方法、类、API、调用 |
| 调试诊断类 | 错误、异常、失败、不工作、bug |
| 灵感猜想类 | 猜想、假设、假说、灵感、直觉、预感、我觉得可能、是否可以 |
| 高复杂度信号 | 用户问题长度 > 50 字 或 含 >= 3 个技术术语 |

3. **自评困惑度** (仅在规则未命中时执行)：编排器自评该短答案的充分性，判定维度：
   - 答案是否仅表面正确但掩盖了复杂性？ (有 -> 困惑度高)
   - 是否存在在多维度视角被扁平化？ (有 -> 困惑度高)
   - 用户意图是否阐明且边界清晰？ (否 -> 困惑度高)

4. **保守触发防卫** (即使自评困惑度低，满足任一 -> 强制触发)：
   - 短答案中包含"可能/建议/考虑/或者"等模糊表达
   - 短答案中"一方面...另一方面..."等折中表述
   - 短答案中包含 >= 3 个技术术语

5. **触发判断**：困惑度高 -> 触发 Tick；困惑度低且未命中保守守卫 -> 直接输出短答案

⚠️ **反向约束**：快速事实查询、简单确认、闲聊不触发 Tick。

## 多轮场景: 动态池路由

### Core 池 (每 tick 必定激活)

| Agent | 角色 |
| --- | --- |
| Generator | 候选生成 |
| Challenger | 否定维度 |
| Critic | 评分维度 |
| Arbitrator | 决策维度 |

### Dynamic 池 (每 tick 广播，agent 自主响应)

| Agent | Self-Selection 判断 | 链式唤醒 |
| --- | --- | --- |
| Retriever | 是否有需外部验证的声称/可检索实体/STM 证据不足 | - |
| Pattern Detector | 是否有跨 tick 模式/异常/结构可检测 | CV |
| Causal Validator | 不接收广播，由 PD 输出触发 | - |

### 触发判断流程

```
1. Gate 判断 skip/active
2. active -> Core 池全部激活
3. Dynamic 池全部广播调用 -> agent 输出 {relevance, response|null}
4. response 非 null 的 agent >=2 -> 触发 Step 1c.3 Lateral Communication
5. Lateral Round 2 中 urgency=high 的 lateral_signal -> 触发 Top-Down Re-activation
6. CV: 等 PD 输出后判断 (链式唤醒)
7. activation_vector 在 tick 结束时最后确定
```

### inspiration_mode 保留

命中灵感猜想类规则 -> `inspiration_mode = true`，Retriever self-selection 时视为强相关信号。

### 退出机制

- skip 判断逻辑不变
- `current_mode == convergent` 且 Dynamic 池全部 self-selected out -> 降级为 skip
