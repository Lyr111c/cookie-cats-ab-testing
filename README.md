# 游戏关卡调整的 A/B 实验评估

使用 Cookie Cats 公开历史实验数据，复盘游戏门槛从第30关移动至第40关后的留存与局数变化。项目面向数据分析、产品分析实习准备，包含SQL指标、数据质量诊断、统计检验、Bootstrap、敏感性分析、样本量规划及中文产品报告。

## 建议阅读顺序

1. 阅读 [项目说明](项目说明.md)，快速了解业务问题、文件作用及学习顺序。
2. 在浏览器打开 [中文分析报告](reports/report.html)，查看结论、图表和实验有效性约束。
3. 打开 [逐步分析Notebook](notebooks/analysis.ipynb)，已保存各步输出。
4. 阅读 [分析方案](analysis_plan.md) 和 [SQL指标](sql/metrics.sql)，理解分母与方法选择。
5. 阅读 [简历与面试准备](reports/resume_and_interview.md)，结合亲自复跑的理解准备表达。

## 环境与运行

当前项目带有位于pro1内的 .venv，使用Python 3.12。Windows PowerShell在pro1目录执行以下命令可重算所有分析、生成报告、运行Notebook并完成自动验收。

```powershell
.\.venv\Scripts\python.exe -X utf8 run_project.py
```

运行会更新 reports 下的表格、图表和报告，以及 notebooks/analysis.ipynb 的输出。随机种子为20261209。局数Bootstrap为3,000次，留存Bootstrap为20,000次。

在其他电脑需要重新创建虚拟环境。优先使用Python 3.12，并安装锁定依赖。

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -X utf8 run_project.py
```

本项目的CSV已保存在 data/raw，重跑分析无需联网下载。Jupyter运行需要本机回环连接。主入口将Jupyter和Matplotlib运行缓存配置到pro1/tmp内。迁移项目时重建 .venv。

单独重算表格与图表可执行 .venv/Scripts/python.exe src/analyze.py。报告与Notebook源内容生成入口为 src/build_deliverables.py，该脚本会重建Notebook并清空旧输出，随后运行 run_project.py恢复全部执行输出。

## 数据与复盘边界

数据共90,189名玩家，含用户ID、分组、前14天局数、次日留存及7日留存。详见 [来源与字段](data/README.md)。项目分析公开样本，实验分流配置、事件日志和完整观察窗口需由实际业务补充。预期1∶1分流为显式假设，SRM诊断阈值设为0.01。分析方案制定前已查看基础汇总。

## 方法依据

- [statsmodels 两比例检验](https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.proportions_ztest.html)
- [statsmodels 两比例差异区间](https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.confint_proportions_2indep.html)
- [statsmodels 功效与样本量](https://www.statsmodels.org/stable/generated/statsmodels.stats.power.NormalIndPower.html)
- [Microsoft SRM诊断](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/)

验收结果保存在 reports/tables/verification.json。代码内的输入校验在发现缺失、重复用户或不合法字段时终止，避免静默修改分析人群。
