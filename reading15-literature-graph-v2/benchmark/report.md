# 基准对照（合成材料，可本地复现）

同一份合成输入分别跑「无 Skill 朴素做法」与「本 Skill」，指标由 `benchmark/run_compare.py` 实测。

| 指标 | 本 Skill | 无 Skill 基线 |
|-|-|-|
| 契约字段存在率 | 1.0 | 0.0 |
| 契约字段非空率 | 1.0 | 0.0 |
| 结构化条目数 | 38 | 1 |
| 条目锚点率 | 0.737 | 0.0 |
| 证据条目数 | 2 | 0 |
| 上报的不确定项 | 0 | 0 |

- 重复运行一致：True
- 独立自查（scripts/validate_output.py）：exit=0 validator: 9/9 passed
- 运行状态：Skill=success，基线=success
- 数字来自本机实测；非官方案例得分，也不替代正式评测。
