"""难度建议。固定输入得到固定动作，不调用模型，也不改计划。"""

from __future__ import annotations


def suggest_difficulty(*, coverage_ratio: float, topic_round: int, probe_count: int) -> str:
    if topic_round >= 3 or probe_count >= 2:
        return "next_topic"
    if coverage_ratio < 0.3:
        return "decrease_difficulty"
    if coverage_ratio >= 0.8:
        return "increase_difficulty"
    return "probe_detail"
