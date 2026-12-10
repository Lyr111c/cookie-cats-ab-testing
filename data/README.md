# 数据来源与字段

本项目使用 Cookie Cats 公开教学实验数据，下载日期为2026年12月9日。下载的原始CSV保存在 raw/cookie_cats.csv，运行分析时保持原文件内容，并将SHA-256写入 reports/tables/data_quality.json。

原始教学案例来自 DataCamp 项目 Mobile Games A/B Testing with Cookie Cats。

https://www.datacamp.com/projects/184

本次下载使用以下公开镜像。镜像可能随维护者更新，项目内保存的文件与SHA-256用于复现本次结果。公开仓库的可访问状态不代表数据已经获得特定开放许可，发布或商用前需核实来源使用条款。

https://github.com/Anna-Konovalova/AB-Testing-Project-Mobile-Game

https://raw.githubusercontent.com/Anna-Konovalova/AB-Testing-Project-Mobile-Game/main/cookie_cats.csv

| 字段 | 含义 | 分析用途 |
|---|---|---|
| userid | 用户标识 | 唯一性校验 |
| version | gate_30 / gate_40 | 实验分组 |
| sum_gamerounds | 前14天累计游戏局数 | 辅助结果指标及敏感性分析 |
| retention_1 | 次日是否返回游戏 | 辅助留存指标 |
| retention_7 | 第7日是否返回游戏 | 主指标 |

来源只提供上述字段。无法识别用户实际是否到达关卡门槛，无法复核事件级留存口径，也无法按日期、渠道或实验前活跃度分析。游戏局数是实验后的结果，按此划分的用户层次会受到实验处理影响。
