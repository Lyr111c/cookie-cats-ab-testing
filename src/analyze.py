"""Reproduce the Cookie Cats historical experiment review from the raw CSV."""

from pathlib import Path
import argparse
import hashlib
import json
import math

import duckdb
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportion_confint,
    proportion_effectsize,
    proportions_ztest,
)

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "reports" / "tables"
FIGURES = ROOT / "reports" / "figures"
SEED = 20261209
ALPHA = 0.05


def load_data():
    path = ROOT / "data" / "raw" / "cookie_cats.csv"
    frame = pd.read_csv(path)
    expected = ["userid", "version", "sum_gamerounds", "retention_1", "retention_7"]
    if list(frame.columns) != expected:
        raise ValueError(f"Unexpected columns: {list(frame.columns)}")
    quality = {
        "rows": len(frame),
        "missing_cells": int(frame.isna().sum().sum()),
        "duplicate_userids": int(frame.userid.duplicated().sum()),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "expected_allocation_assumption": [0.5, 0.5],
        "srm_alpha": 0.01,
        "seed": SEED,
    }
    if quality["missing_cells"] or quality["duplicate_userids"]:
        raise ValueError("Missing values or duplicate user IDs require investigation")
    if set(frame.version) != {"gate_30", "gate_40"}:
        raise ValueError("Unexpected experiment groups")
    for column in ["userid", "sum_gamerounds"]:
        if not pd.api.types.is_integer_dtype(frame[column]) or (frame[column] < 0).any():
            raise ValueError(f"Invalid nonnegative integer column: {column}")
    for column in ["retention_1", "retention_7"]:
        if not pd.api.types.is_bool_dtype(frame[column]):
            raise ValueError(f"Invalid boolean column: {column}")
    counts = frame.groupby("version").size().sort_index()
    srm = stats.chisquare(counts.to_numpy(), np.repeat(len(frame) / 2, 2))
    quality.update(
        group_counts={key: int(value) for key, value in counts.items()},
        srm_statistic=float(srm.statistic),
        srm_p_value=float(srm.pvalue),
        srm_pass=bool(srm.pvalue >= 0.01),
        zero_round_users=int(frame.sum_gamerounds.eq(0).sum()),
        max_rounds=int(frame.sum_gamerounds.max()),
        pooled_p99=float(frame.sum_gamerounds.quantile(0.99)),
    )
    return frame, quality


def calculate_metrics(frame):
    with duckdb.connect() as connection:
        connection.register("players", frame)
        metrics = connection.execute((ROOT / "sql" / "metrics.sql").read_text("utf-8")).df()
    grouped = frame.groupby("version", sort=True)
    reference = grouped.agg(
        users=("userid", "size"),
        retained_day_1=("retention_1", "sum"),
        retained_day_7=("retention_7", "sum"),
        retention_day_1=("retention_1", "mean"),
        retention_day_7=("retention_7", "mean"),
        total_rounds=("sum_gamerounds", "sum"),
        mean_rounds=("sum_gamerounds", "mean"),
        median_rounds=("sum_gamerounds", "median"),
        max_rounds=("sum_gamerounds", "max"),
    )
    reference["p95_rounds"] = grouped.sum_gamerounds.quantile(0.95)
    reference["p99_rounds"] = grouped.sum_gamerounds.quantile(0.99)
    reference["zero_round_users"] = grouped.sum_gamerounds.agg(lambda values: values.eq(0).sum())
    actual = metrics.set_index("version")
    for column in reference:
        np.testing.assert_allclose(actual[column], reference[column], rtol=1e-12, atol=1e-12)
    return metrics


def analyze_retention(frame, resamples=20000):
    rng = np.random.default_rng(SEED)
    control = frame.loc[frame.version.eq("gate_30")]
    treatment = frame.loc[frame.version.eq("gate_40")]
    rows = []
    for metric in ["retention_7", "retention_1"]:
        n_control, n_treatment = len(control), len(treatment)
        count_control, count_treatment = int(control[metric].sum()), int(treatment[metric].sum())
        rate_control, rate_treatment = count_control / n_control, count_treatment / n_treatment
        z_statistic, p_value = proportions_ztest(
            [count_treatment, count_control], [n_treatment, n_control], alternative="two-sided"
        )
        low, high = confint_proportions_2indep(
            count_treatment, n_treatment, count_control, n_control, method="newcomb", alpha=ALPHA
        )
        bootstrap_control = rng.binomial(n_control, rate_control, resamples) / n_control
        bootstrap_treatment = rng.binomial(n_treatment, rate_treatment, resamples) / n_treatment
        bootstrap_low, bootstrap_high = np.quantile(bootstrap_treatment - bootstrap_control, [0.025, 0.975])
        rows.append(dict(
            metric=metric, control_users=n_control, treatment_users=n_treatment,
            control_successes=count_control, treatment_successes=count_treatment,
            control_rate=rate_control, treatment_rate=rate_treatment,
            difference=rate_treatment - rate_control,
            difference_pp=100 * (rate_treatment - rate_control),
            relative_change=rate_treatment / rate_control - 1,
            ci_low=low, ci_high=high, z_statistic=z_statistic, p_value=p_value,
            bootstrap_ci_low=bootstrap_low, bootstrap_ci_high=bootstrap_high,
            bootstrap_resamples=resamples,
        ))
    return pd.DataFrame(rows)


def bootstrap_round_means(values, rng, resamples):
    """Draw empirical user samples via counts of distinct observed round values."""
    support, counts = np.unique(values, return_counts=True)
    probabilities = counts / len(values)
    means = np.empty(resamples)
    for start in range(0, resamples, 100):
        stop = min(start + 100, resamples)
        draws = rng.multinomial(len(values), probabilities, size=stop - start)
        means[start:stop] = (draws @ support) / len(values)
    return means


def analyze_rounds(frame, resamples=3000):
    rng = np.random.default_rng(SEED + 1)
    threshold = float(frame.sum_gamerounds.quantile(0.99))
    raw = {group: part.sum_gamerounds.to_numpy() for group, part in frame.groupby("version")}
    scenarios = {
        "raw": raw,
        "winsorized_p99": {group: np.minimum(values, threshold) for group, values in raw.items()},
        "excluded_above_p99": {group: values[values <= threshold] for group, values in raw.items()},
    }
    rows = []
    for scenario, groups in scenarios.items():
        control, treatment = groups["gate_30"], groups["gate_40"]
        boot_control = bootstrap_round_means(control, rng, resamples)
        boot_treatment = bootstrap_round_means(treatment, rng, resamples)
        low, high = np.quantile(boot_treatment - boot_control, [0.025, 0.975])
        test = stats.ttest_ind(treatment, control, equal_var=False)
        rows.append(dict(
            scenario=scenario, threshold=threshold,
            control_users=len(control), treatment_users=len(treatment),
            control_mean=control.mean(), treatment_mean=treatment.mean(),
            control_median=float(np.median(control)), treatment_median=float(np.median(treatment)),
            control_p95=float(np.quantile(control, 0.95)), treatment_p95=float(np.quantile(treatment, 0.95)),
            difference=treatment.mean() - control.mean(),
            ci_low=low, ci_high=high, p_value=float(test.pvalue),
            bootstrap_resamples=resamples,
        ))
    return pd.DataFrame(rows)


def plan_sample_size(metrics):
    baseline = float(metrics.loc[metrics.version.eq("gate_30"), "retention_day_7"].iloc[0])
    power_model = NormalIndPower()
    rows = []
    for delta in [0.005, 0.01, 0.02]:
        effect = abs(proportion_effectsize(baseline + delta, baseline))
        for target_power in [0.8, 0.9]:
            sample = math.ceil(power_model.solve_power(
                effect_size=effect, power=target_power, alpha=ALPHA, ratio=1, alternative="two-sided"
            ))
            achieved = power_model.power(effect, nobs1=sample, alpha=ALPHA, ratio=1)
            rows.append(dict(
                baseline=baseline, delta_pp=delta * 100, target_rate=baseline + delta,
                power=target_power, alpha=ALPHA, per_group=sample, total=2 * sample,
                achieved_power=float(achieved),
            ))
    from scipy.optimize import brentq
    sizes = metrics.set_index("version").users
    n_control, n_treatment = int(sizes["gate_30"]), int(sizes["gate_40"])
    def objective(delta):
        effect = abs(proportion_effectsize(baseline + delta, baseline))
        return power_model.power(effect, nobs1=n_control, alpha=ALPHA, ratio=n_treatment / n_control) - 0.8
    mde = brentq(objective, 1e-8, 1 - baseline - 1e-8)
    return pd.DataFrame(rows), dict(current_sample_mde_pp=mde * 100, target_power=0.8)


def plot_results(frame, metrics, retention, rounds, sample_sizes):
    available = {font.name for font in font_manager.fontManager.ttflist}
    for name in ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC"]:
        if name in available:
            plt.rcParams["font.sans-serif"] = [name]
            break
    plt.rcParams.update({"axes.unicode_minus": False, "figure.dpi": 140, "axes.spines.top": False,
                         "axes.spines.right": False, "axes.titlepad": 16, "font.size": 11})
    colors = ["#4263A5", "#D67C45"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for axis, metric, title in zip(axes, ["retention_day_1", "retention_day_7"], ["次日留存", "7日留存（主指标）"]):
        success_column = "retained_day_1" if metric.endswith("1") else "retained_day_7"
        lows, highs = proportion_confint(metrics[success_column], metrics.users, method="wilson")
        rates = metrics[metric].to_numpy() * 100
        axis.bar(metrics.version, rates, color=colors, width=0.5)
        axis.errorbar(range(2), rates, yerr=[rates - np.array(lows)*100, np.array(highs)*100-rates], fmt="none", color="#24334A", capsize=5)
        for i, value in enumerate(rates):
            axis.text(i, value + 1.2, f"{value:.2f}%", ha="center")
        axis.set(title=title, ylabel="留存率（%）", ylim=(0, max(rates) * 1.2))
    fig.suptitle("关卡版本留存率与 Wilson 95%置信区间", fontsize=15)
    fig.tight_layout()
    fig.savefig(FIGURES / "retention_rates.png")
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(8, 4.5))
    for i, row in enumerate(retention.itertuples()):
        axis.errorbar(row.difference_pp, i, xerr=[[100*(row.difference-row.ci_low)], [100*(row.ci_high-row.difference)]], fmt="o", color=colors[i], capsize=6, markersize=8)
        axis.text(row.ci_low*100, i + 0.18, f"{row.difference_pp:+.3f} pp  [{row.ci_low*100:+.3f}, {row.ci_high*100:+.3f}]", fontsize=10)
    axis.axvline(0, color="#8792A3", linestyle="--")
    axis.set(yticks=[0, 1], yticklabels=["7日留存", "次日留存"], xlabel="gate_40 − gate_30（百分点）", title="留存差异与 Newcombe 95%置信区间", ylim=(-0.45, 1.6))
    fig.tight_layout()
    fig.savefig(FIGURES / "retention_effects.png")
    plt.close(fig)

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5))
    for group, color in zip(["gate_30", "gate_40"], colors):
        values = frame.loc[frame.version.eq(group), "sum_gamerounds"].to_numpy()
        axes[0].hist(np.log1p(values), bins=50, density=True, histtype="step", linewidth=1.8, color=color, label=group)
    axes[0].set(xlabel="log(1 + 前14天局数)", ylabel="密度", title="局数长尾分布（全体用户）")
    axes[0].legend(frameon=False)
    labels = ["原始全样本", "共同P99截尾", "剔除超过共同P99"]
    for i, row in enumerate(rounds.itertuples()):
        axes[1].errorbar(row.difference, i, xerr=[[row.difference-row.ci_low], [row.ci_high-row.difference]], fmt="o", color=colors[0], capsize=5)
    axes[1].axvline(0, color="#8792A3", linestyle="--")
    axes[1].set(yticks=range(3), yticklabels=labels, xlabel="gate_40 − gate_30（局/人）", title="均值差与 Bootstrap 95%区间")
    fig.tight_layout()
    fig.savefig(FIGURES / "rounds_sensitivity.png")
    plt.close(fig)

    fig, axis = plt.subplots(figsize=(8, 4.5))
    for (power, part), color in zip(sample_sizes.groupby("power"), colors):
        axis.plot(part.delta_pp, part.total, "o-", color=color, label=f"功效 {power:.0%}")
        for row in part.itertuples():
            vertical_offset = -7 if power < 0.9 and row.delta_pp == 2 else 12 if row.delta_pp == 2 else 4
            axis.annotate(f"{row.total:,}", (row.delta_pp, row.total), xytext=(7, vertical_offset), textcoords="offset points", fontsize=9)
    axis.set(xlabel="计划检测的7日留存绝对提升（百分点）", ylabel="两组合计用户数", title="未来实验样本量规划（1∶1分流，双侧 α=0.05）")
    axis.legend(frameon=False)
    axis.margins(x=0.15, y=0.18)
    fig.tight_layout()
    fig.savefig(FIGURES / "sample_size.png")
    plt.close(fig)


def run_analysis(root=ROOT):
    if Path(root).resolve() != ROOT:
        raise ValueError("Use the project root containing this source file")
    TABLES.mkdir(parents=True, exist_ok=True)
    FIGURES.mkdir(parents=True, exist_ok=True)
    frame, quality = load_data()
    metrics = calculate_metrics(frame)
    retention = analyze_retention(frame)
    rounds = analyze_rounds(frame)
    sizes, mde = plan_sample_size(metrics)
    auxiliary_p = [float(retention.loc[retention.metric.eq("retention_1"), "p_value"].iloc[0]), float(rounds.iloc[0].p_value)]
    adjusted = multipletests(auxiliary_p, alpha=ALPHA, method="holm")[1]
    auxiliary = pd.DataFrame({"metric": ["retention_1", "raw_mean_rounds"], "p_value": auxiliary_p, "holm_p_value": adjusted})
    for name, table in [("group_metrics", metrics), ("retention_results", retention),
                        ("rounds_sensitivity", rounds), ("sample_size_plan", sizes),
                        ("auxiliary_tests", auxiliary)]:
        table.to_csv(TABLES / f"{name}.csv", index=False, encoding="utf-8-sig")
    quality.update(mde, sql_python_metrics_match=True)
    (TABLES / "data_quality.json").write_text(json.dumps(quality, ensure_ascii=False, indent=2), "utf-8")
    plot_results(frame, metrics, retention, rounds, sizes)
    return dict(data=frame, quality=quality, metrics=metrics, retention=retention,
                rounds=rounds, sample_sizes=sizes, auxiliary=auxiliary)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args()
    result = run_analysis()
    print(result["retention"].to_string(index=False))
    print("Outputs saved under", ROOT / "reports")
