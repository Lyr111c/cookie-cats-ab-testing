"""Build the Chinese review, resume wording, and an executable learning notebook."""

from pathlib import Path
import html
import json

import nbformat
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"


def markdown_table(frame, columns, digits=4):
    subset = frame[list(columns)].rename(columns=columns)
    header = "| " + " | ".join(subset.columns) + " |"
    separator = "| " + " | ".join(["---"] * len(subset.columns)) + " |"
    lines = [header, separator]
    for row in subset.itertuples(index=False, name=None):
        cells = [f"{value:.{digits}f}" if isinstance(value, float) else str(value) for value in row]
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def markdown_to_html(text):
    """Render the limited headings, tables, images and paragraphs generated here."""
    output, table_rows = [], []
    def flush_table():
        if table_rows:
            head = "".join(f"<th>{html.escape(cell)}</th>" for cell in table_rows[0])
            body = "".join("<tr>" + "".join(f"<td>{html.escape(cell)}</td>" for cell in row) + "</tr>" for row in table_rows[2:])
            output.append(f"<div class='table-wrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")
            table_rows.clear()
    for line in text.splitlines():
        if line.startswith("| "):
            table_rows.append([cell.strip() for cell in line.strip("|").split("|")])
            continue
        flush_table()
        if not line:
            continue
        if line.startswith("#"):
            level = len(line) - len(line.lstrip("#"))
            output.append(f"<h{level}>{html.escape(line[level:].strip())}</h{level}>")
        elif line.startswith("!["):
            label, path = line[2:].split("](", 1)
            output.append(f"<figure><img src='{html.escape(path[:-1])}' alt='{html.escape(label)}'></figure>")
        else:
            output.append(f"<p>{html.escape(line)}</p>")
    flush_table()
    return "\n".join(output)


def build_report():
    quality = json.loads((REPORTS / "tables/data_quality.json").read_text("utf-8"))
    metrics = pd.read_csv(REPORTS / "tables/group_metrics.csv")
    retention = pd.read_csv(REPORTS / "tables/retention_results.csv")
    rounds = pd.read_csv(REPORTS / "tables/rounds_sensitivity.csv")
    sizes = pd.read_csv(REPORTS / "tables/sample_size_plan.csv")
    auxiliary = pd.read_csv(REPORTS / "tables/auxiliary_tests.csv")
    day7 = retention.iloc[0]
    srm_message = "在本项目假设的1∶1分流比例和0.01诊断阈值下触发SRM告警，需核实真实分流配置及样本完整性。该告警提示实验有效性需要核查，对策略效果的方向需结合留存指标判断。" if not quality["srm_pass"] else "在预期1∶1假设下，当前样本人数通过预设SRM诊断。"
    if day7.ci_high < 0:
        effect_message = "在随机分流和观察完整性成立的前提下，观测结果支持保留gate_30。"
        decision_message = "基于7日留存的负向差异，当前建议保留gate_30。SRM诊断为这一效果结论增加了有效性约束，需取得真实分流配置与事件日志复核后，再判断该差异能否归因于关卡调整。"
    elif day7.ci_low > 0:
        effect_message = "在随机分流和观察完整性成立的前提下，gate_40具有正向留存证据，仍需评估业务价值。"
        decision_message = "7日留存呈正向差异，gate_40可进入业务价值评估。推广前需结合分流诊断核实实验有效性，并评估辅助指标。"
    else:
        effect_message = "当前主指标区间跨0，方向性证据不足，应结合区间宽度规划下一轮实验。"
        decision_message = "当前证据不足以支持gate_40推广，建议结合可兼容的效果范围规划下一轮实验，并核实分流配置和样本完整性。"
    view = retention.copy()
    for column in ["control_rate", "treatment_rate", "relative_change", "ci_low", "ci_high", "bootstrap_ci_low", "bootstrap_ci_high"]:
        view[column] *= 100
    report = f"""# 游戏关卡调整 A/B 实验复盘

公开历史数据分析项目 · 2026年12月9日 · Python / SQL / 实验分析

## 1. 决策摘要

业务问题为将游戏首次门槛从第30关移至第40关，能否改善玩家留存。共分析{quality['rows']:,}名玩家，对照组gate_30共{quality['group_counts']['gate_30']:,}人，实验组gate_40共{quality['group_counts']['gate_40']:,}人。

7日留存率由{day7.control_rate:.2%}变为{day7.treatment_rate:.2%}，实验组减对照组为{day7.difference_pp:+.3f}个百分点，相对变化{day7.relative_change:+.2%}，Newcombe 95%差异区间为[{day7.ci_low*100:+.3f}, {day7.ci_high*100:+.3f}]个百分点，双侧p值为{day7.p_value:.6f}。

{srm_message} {effect_message}

{decision_message} 以下指标及区间描述当前公开样本的组间差异。预期1∶1分流和0.01诊断阈值均为本项目分析设定，来源文件未提供真实配置。

## 2. 实验与分析设计

分析单位为用户。主指标为7日留存，辅助指标为次日留存和前14天人均游戏局数。差异统一为gate_40减gate_30。主指标采用双侧两比例pooled z检验，alpha为0.05，并给出Newcombe区间。辅助两项检验使用Holm校正。分析方案制定前已查看基础汇总，属于历史数据事后复盘。

留存采用每组全体用户作为分母。没有到达关卡日志，不能估计实际接触门槛玩家的处理效应。分组后按局数筛选会改变人群，主留存分析保留零局数和高局数玩家。

## 3. 数据质量与SRM

缺失单元格{quality['missing_cells']}个，重复用户ID为{quality['duplicate_userids']}个。局数最小值为0，零局数玩家{quality['zero_round_users']:,}人，最大值为{quality['max_rounds']:,}。输入通过字段类型、实验组枚举、布尔标签和非负整数检查。SQL与Python的所有汇总指标均已交叉核对。

假设预期1∶1分流，卡方统计量为{quality['srm_statistic']:.4f}，p值为{quality['srm_p_value']:.6f}，预设诊断阈值0.01。按该口径{'触发告警' if not quality['srm_pass'] else '通过诊断'}。在0.05、0.01、0.001三个阈值下的判定分别为{'、'.join('告警' if quality['srm_p_value'] < threshold else '通过' for threshold in [0.05, 0.01, 0.001])}。保留预设阈值，其他阈值用于展示诊断敏感性。

现有文件缺少真实分流权重。首先核实是否确为1∶1，其次核实分组后日志丢失、过滤、跨组用户和观察窗口完成情况。当前数据也无法检验分组前特征平衡。

{markdown_table(metrics, {'version':'版本','users':'用户数','retained_day_1':'次日留存人数','retained_day_7':'7日留存人数','mean_rounds':'人均局数','median_rounds':'局数中位数'})}

## 4. 留存效果

{markdown_table(view, {'metric':'指标','control_rate':'对照组/%','treatment_rate':'实验组/%','difference_pp':'差异/百分点','relative_change':'相对变化/%','ci_low':'区间下限/百分点','ci_high':'区间上限/百分点','p_value':'原始p值'}, digits=6)}

![两组留存率](figures/retention_rates.png)

![留存差异区间](figures/retention_effects.png)

使用20,000次独立经验分布Bootstrap复核，7日留存差异区间为[{day7.bootstrap_ci_low*100:+.3f}, {day7.bootstrap_ci_high*100:+.3f}]个百分点。次日留存区间见结果CSV。二元重采样通过二项分布模拟组内成功人数，与从该组用户标签有放回抽样等价。Bootstrap复核沿用相同样本，因此同样依赖实验数据有效性。

## 5. 游戏局数与异常值敏感性

局数长尾明显，共同P99阈值为{quality['pooled_p99']:.0f}局。原始口径保留全部玩家。截尾口径将超过该阈值的局数替换为阈值，剔除口径移除超过该阈值的玩家。区间使用3,000次用户级经验分布Bootstrap。p值来自Welch检验，后两个口径为探索分析。

{markdown_table(rounds, {'scenario':'口径','control_users':'对照人数','treatment_users':'实验人数','control_mean':'对照均值','treatment_mean':'实验均值','difference':'均值差/局','ci_low':'区间下限','ci_high':'区间上限','p_value':'Welch p值'})}

![局数分布与敏感性](figures/rounds_sensitivity.png)

原始均值差为{rounds.iloc[0].difference:+.3f}局/人。极端值处理后均值差的幅度发生变化，各口径均应结合区间解释。共同P99处理改变结果变量或分析人群，无法据此判定极端玩家是否真实，也无法据此决定应剔除哪些玩家。

辅助指标多重检验如下，区间仍为逐指标95%区间。

{markdown_table(auxiliary, {'metric':'辅助指标','p_value':'原始p值','holm_p_value':'Holm校正p值'}, digits=6)}

## 6. 下一轮实验样本量

以对照组观测7日留存率{day7.control_rate:.2%}为规划基准，1∶1分流、双侧alpha=0.05。采用Cohen's h和正态近似，下面是场景估算，未来实验需结合真实基准与最小有价值效果重新规划。

{markdown_table(sizes, {'delta_pp':'目标提升/百分点','power':'目标功效','per_group':'每组人数','total':'总人数'})}

![样本量规划](figures/sample_size.png)

当前两组人数对应的80%功效最小可检测正向提升约为{quality['current_sample_mde_pp']:.3f}个百分点。若每日合格新增用户数为D，计划入组时长约为ceil(总样本量/D)天，随后为最后入组用户补足至少14天观察窗口，以覆盖本项目的局数指标，并预留数据延迟。实际实验还应覆盖完整周周期。

下一轮先核实分流配置与完整性，增加注册日期、分组时间、分组前特征、门槛到达事件、每日登录及商业化指标。正式入组前记录主指标、最小有价值效果、停止规则和异常数据规则，按预定样本量收集后统一分析。

## 7. 结论边界

来源提供了随机分组的教学案例背景，本地字段无法独立验证随机化实施、每位玩家的完整观察窗口及留存事件定义。真实分流比例未知，本项目显式采用1∶1诊断假设。缺少商业化、长期留存和渠道数据，结论覆盖当前样本的短期指标。此项目用于公开数据复盘，分析者承担数据处理、统计评估、可视化及报告编写。

## 8. 复现与来源

从项目根目录执行 .venv/Scripts/python.exe src/analyze.py，然后执行 .venv/Scripts/python.exe src/build_deliverables.py。完整运行与验收入口为 .venv/Scripts/python.exe run_project.py。

原始CSV的SHA-256为 {quality['sha256']}。

数据镜像 https://github.com/Anna-Konovalova/AB-Testing-Project-Mobile-Game

教学案例 https://www.datacamp.com/projects/184

两比例区间 https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.confint_proportions_2indep.html

两比例检验 https://www.statsmodels.org/stable/generated/statsmodels.stats.proportion.proportions_ztest.html

样本量与功效 https://www.statsmodels.org/stable/generated/statsmodels.stats.power.NormalIndPower.html

SRM诊断 https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/
"""
    (REPORTS / "report.md").write_text(report, "utf-8")
    page = """<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>游戏关卡 A/B 实验复盘</title><style>
body{margin:0;background:#f4f6fa;color:#233147;font:16px/1.8 'Microsoft YaHei',sans-serif}main{max-width:1080px;margin:32px auto;padding:40px 48px;background:white;border-radius:12px}h1{font-size:30px;color:#18365e}h2{margin-top:38px;border-bottom:2px solid #e5ebf4;padding-bottom:8px;font-size:23px}p{overflow-wrap:anywhere}img{display:block;max-width:100%;height:auto;margin:auto}figure{margin:24px 0}.table-wrap{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:13px;margin:18px 0}th,td{padding:9px 10px;text-align:right;border-bottom:1px solid #e1e6ef;white-space:nowrap}th{background:#edf2fa}th:first-child,td:first-child{text-align:left}@media print{body{background:white}main{margin:0;padding:0}figure,table{break-inside:avoid}h2{break-after:avoid}}@media(max-width:700px){main{margin:0;padding:22px}}
</style><main>""" + markdown_to_html(report) + "</main></html>"
    (REPORTS / "report.html").write_text(page, "utf-8")
    resume = f"""# 简历表述与面试准备

## 三条项目描述

游戏关卡调整的A/B实验评估 / 公开数据独立分析项目

- 基于90,189名玩家公开实验数据，使用SQL与Python构建留存及局数指标，完成数据质量校验与分流比例检查，识别1∶1假设下的SRM告警并提出日志核查方案。
- 围绕7日留存开展两比例检验、Newcombe区间估计及20,000次Bootstrap复核，观测gate_40组留存较gate_30组变化{day7.difference_pp:+.2f}个百分点，95%区间为[{day7.ci_low*100:+.2f}, {day7.ci_high*100:+.2f}]个百分点，结合实验有效性约束提出暂缓推广建议。
- 完成人均游戏局数的P99敏感性分析和辅助指标Holm校正，规划不同目标提升及80%/90%功效下的样本量，交付可复现代码、可视化及实验复盘报告。

## STAR讲解

背景为游戏希望评估门槛后移对留存的影响。任务为使用公开历史实验数据形成推广建议。行动包括质量检查、SQL指标、SRM、效果估计、Bootstrap、敏感性分析及样本量规划。成果为发现负向留存差异与分流诊断问题，形成有条件的产品建议及下一轮实验方案。

## 面试自查问题

1. 为什么把7日留存作为主指标？如何说明这是事后复盘中的选择？
2. 下降0.82个百分点和相对下降约4.31%分别如何计算？
3. 为什么次日留存p值大于0.05仍需报告区间？
4. 为什么SRM需要真实分流权重？阈值从0.01改为0.001会怎样？
5. 为什么零局数用户仍在留存分母中？
6. 为什么按实验后的局数筛选人群会改变解释？
7. 二项分布和多项分布如何实现用户级经验Bootstrap？
8. 为什么原始局数均值受极端值影响？共同阈值是否保证公平比较？
9. 主指标与辅助指标怎样处理多重检验？
10. 样本量中的alpha、功效和目标提升分别意味着什么？

项目实际来源与工作方式请如实说明，亲自复跑并理解后使用上述描述。这里的结果为离线样本分析，业务建议的采纳与上线收益需要后续真实实验验证。
"""
    (REPORTS / "resume_and_interview.md").write_text(resume, "utf-8")


def build_notebook():
    notebook = nbformat.v4.new_notebook()
    notebook.metadata.kernelspec = {"display_name": "Cookie Cats (.venv)", "language": "python", "name": "cookie-cats"}
    markdown = nbformat.v4.new_markdown_cell
    code = nbformat.v4.new_code_cell
    notebook.cells = [
        markdown("# 游戏关卡 A/B 实验逐步分析\n\n本Notebook按分析方案逐步展示已实现逻辑。请从头运行，并结合项目说明理解每个函数。分析日期为2026年12月9日。"),
        code("from pathlib import Path\nimport sys\nROOT = Path.cwd().resolve()\nif not (ROOT / 'src' / 'analyze.py').exists():\n    ROOT = ROOT.parent\nif not (ROOT / 'src' / 'analyze.py').exists():\n    raise RuntimeError('请从项目根目录或 notebooks 目录启动')\nsys.path.insert(0, str(ROOT / 'src'))\nimport analyze\nfrom IPython.display import display, Image\nresult = analyze.run_analysis()\nprint('项目根目录', ROOT)"),
        markdown("## 1. 检查输入与分流\n\n先检查质量诊断，再阅读效果。预期1∶1分流是显式假设，真实配置需要核实。"),
        code("display(result['data'].head())\ndisplay(result['data'].dtypes.to_frame('dtype'))\nresult['quality']"),
        markdown("## 2. 使用SQL计算指标并与Python复核\n\n所有记录都进入留存分母，包括零局数用户。"),
        code("print((ROOT / 'sql' / 'metrics.sql').read_text(encoding='utf-8'))\ndisplay(result['metrics'])"),
        markdown("## 3. 留存估计与检验\n\n差异采用gate_40减gate_30，difference单位为比例，difference_pp单位为百分点。区间跨0表示该区间覆盖两种方向的效果。"),
        code("display(result['retention'])\ndisplay(result['auxiliary'])\ndisplay(Image(filename=str(ROOT / 'reports/figures/retention_rates.png')))\ndisplay(Image(filename=str(ROOT / 'reports/figures/retention_effects.png')))"),
        markdown("## 4. 局数长尾与敏感性\n\n报告原始值、共同P99截尾和超过共同P99剔除三种口径，并展示每组剩余人数。"),
        code("display(result['rounds'])\ndisplay(Image(filename=str(ROOT / 'reports/figures/rounds_sensitivity.png')))"),
        markdown("## 5. 规划下一轮实验\n\n以观测对照组留存为规划基准。目标提升为情景假设，需与未来产品目标对齐。"),
        code("display(result['sample_sizes'])\nprint('当前样本80%功效的MDE/百分点', result['quality']['current_sample_mde_pp'])\ndisplay(Image(filename=str(ROOT / 'reports/figures/sample_size.png')))"),
        markdown("## 6. 产品决策\n\n阅读 reports/report.md，将SRM诊断和主指标效果共同纳入判断。先复核分流比例和样本完整性，再讨论有条件的推广建议。"),
        code("from IPython.display import Markdown\ndisplay(Markdown((ROOT / 'reports/report.md').read_text(encoding='utf-8')))"),
    ]
    nbformat.write(notebook, ROOT / "notebooks/analysis.ipynb")


if __name__ == "__main__":
    build_report()
    build_notebook()
    print("Built report, resume wording and notebook")
