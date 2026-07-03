# Gate Controller: 丢弃率统计 (门控-熵闭环)
#
# 常用指令测试：
# 调试输入 JSON stdin + JSON stdout
#
# 推荐单次统计：
# echo '{"action": "discard_stats", "k": 3, "input_count": 5, "peripheral_count": 1, \
#        "competition_log": [...] }' | python3 gate_controller.py
#

import json
import sys

def compute_discard_stats(k, input_count, peripheral_count, competition_log):
    """计算丢弃率与期望，并返回偏差量"""
    discard_count = input_count - k - peripheral_count
    discard_rate = discard_count / max(input_count, 1)

    if len(competition_log) >= 7:
        recent = competition_log[-3:]
        rates = []
        for entry in recent:
            entry_k = entry.get("selected_count", 0)
            entry_p = len(entry.get("peripheral", []))
            entry_n = entry.get("input_count", 1) or 1
            rates.append((entry_n - entry_k - entry_p) / entry_n)
        expected_rate = sum(rates) / len(rates)
    else:
        expected_rate = 0.4

    deviation = discard_rate - expected_rate

    return {
        "k": k,
        "input_count": input_count,
        "discard_rate": round(discard_rate, 4),
        "expected_rate": round(expected_rate, 4),
        "deviation": round(deviation, 4)
    }

def main():
    try:
        data = json.load(sys.stdin)
    except Exception as e:
        json.dump({"error": f"Invalid JSON input: {str(e)}"}, sys.stdout)
        return

    action = data.get("action")

    if action == "discard_stats":
        result = compute_discard_stats(
            data.get("k"),
            data.get("input_count"),
            data.get("peripheral_count", 0),
            data.get("competition_log", [])
        )
        json.dump(result, sys.stdout, ensure_ascii=False)
    else:
        json.dump({"error": f"Unknown action: {action}"}, sys.stdout, ensure_ascii=False)

if __name__ == "__main__":
    main()
