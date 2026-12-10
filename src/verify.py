"""Validate the requested deliverables against the raw data and independent formulas."""

from pathlib import Path
import hashlib
import json
import math
import os

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / "tmp" / "matplotlib"))

import nbformat
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import proportion_effectsize

import analyze
TABLES = ROOT / "reports/tables"


def verify():
    checks = []
    frame, quality = analyze.load_data()
    saved_quality = json.loads((TABLES / "data_quality.json").read_text("utf-8"))
    assert len(frame) == 90189, "Unexpected snapshot size"
    assert saved_quality["sha256"] == hashlib.sha256((ROOT / "data/raw/cookie_cats.csv").read_bytes()).hexdigest()
    assert not frame.isna().any().any() and frame.userid.is_unique
    checks.append("原始输入与90,189条快照一致，哈希、缺失和用户唯一性通过")

    saved_metrics = pd.read_csv(TABLES / "group_metrics.csv")
    actual_metrics = analyze.calculate_metrics(frame)
    pd.testing.assert_frame_equal(saved_metrics, actual_metrics, check_dtype=False, atol=1e-12, rtol=1e-12)
    counts = frame.groupby("version").size().to_numpy()
    statistic = float(np.sum((counts - len(frame)/2)**2 / (len(frame)/2)))
    np.testing.assert_allclose(saved_quality["srm_p_value"], stats.chi2.sf(statistic, df=1), atol=1e-14)
    assert saved_quality["srm_pass"] == (saved_quality["srm_p_value"] >= 0.01)
    checks.append("SQL与Python全部汇总指标一致，SRM卡方独立公式复核通过")

    saved_retention = pd.read_csv(TABLES / "retention_results.csv")
    recomputed_retention = analyze.analyze_retention(frame)
    pd.testing.assert_frame_equal(saved_retention, recomputed_retention, check_dtype=False, atol=1e-12, rtol=1e-12)
    for row in saved_retention.itertuples():
        pooled = (row.control_successes + row.treatment_successes) / (row.control_users + row.treatment_users)
        standard_error = math.sqrt(pooled*(1-pooled)*(1/row.control_users + 1/row.treatment_users))
        p_value = 2 * stats.norm.sf(abs(row.difference / standard_error))
        np.testing.assert_allclose(p_value, row.p_value, rtol=1e-10)
        assert row.ci_low < row.difference < row.ci_high
        assert abs(row.bootstrap_ci_low - row.ci_low) < 0.001
        assert abs(row.bootstrap_ci_high - row.ci_high) < 0.001
    checks.append("留存检验由独立z统计量复算通过，固定种子Bootstrap可复现，区间交叉核对通过")

    # Empirical bootstrap mean moments must match theoretical moments on a tiny sample.
    toy = np.array([0, 1, 1, 4])
    simulated = analyze.bootstrap_round_means(toy, np.random.default_rng(37), 30000)
    assert abs(simulated.mean() - toy.mean()) < 0.025
    assert abs(simulated.var() - toy.var() / len(toy)) < 0.025
    rounds = pd.read_csv(TABLES / "rounds_sensitivity.csv")
    pd.testing.assert_frame_equal(rounds, analyze.analyze_rounds(frame), check_dtype=False, atol=1e-12, rtol=1e-12)
    assert rounds.iloc[0].control_users + rounds.iloc[0].treatment_users == len(frame)
    assert rounds.iloc[1].control_users == rounds.iloc[0].control_users
    assert rounds.iloc[1].treatment_users == rounds.iloc[0].treatment_users
    assert rounds.iloc[2].control_users + rounds.iloc[2].treatment_users < len(frame)
    checks.append("局数Bootstrap经验矩校验通过，三种敏感性口径可复现且人数一致")

    auxiliary = pd.read_csv(TABLES / "auxiliary_tests.csv")
    p_values = auxiliary.p_value.to_numpy()
    order = np.argsort(p_values)
    expected_holm = np.minimum(1, np.maximum.accumulate((2 - np.arange(2)) * p_values[order]))
    np.testing.assert_allclose(auxiliary.holm_p_value.to_numpy()[order], expected_holm, atol=1e-14)
    sizes = pd.read_csv(TABLES / "sample_size_plan.csv")
    for row in sizes.itertuples():
        effect = abs(proportion_effectsize(row.target_rate, row.baseline))
        power = NormalIndPower().power(effect, nobs1=row.per_group, alpha=0.05, ratio=1)
        assert power >= row.power
        assert row.total == 2*row.per_group
    checks.append("辅助指标Holm校正独立复核通过，六组样本量均达到规划功效")

    notebook = nbformat.read(ROOT / "notebooks/analysis.ipynb", as_version=4)
    nbformat.validate(notebook)
    cells = [cell for cell in notebook.cells if cell.cell_type == "code"]
    assert all(cell.execution_count is not None and cell.outputs for cell in cells)
    assert not any(output.output_type == "error" for cell in cells for output in cell.outputs)
    for figure in ["retention_rates.png", "retention_effects.png", "rounds_sensitivity.png", "sample_size.png"]:
        from PIL import Image
        with Image.open(ROOT / "reports/figures" / figure) as image:
            image.verify()
    for path in ["analysis_plan.md", "README.md", "项目说明.md", "requirements.txt",
                 "requirements-lock.txt", "data/README.md", "reports/report.md",
                 "reports/report.html", "reports/resume_and_interview.md"]:
        assert (ROOT / path).stat().st_size > 50, f"Missing or empty deliverable: {path}"
    assert f"{saved_retention.iloc[0].difference_pp:+.3f}" in (ROOT / "reports/report.md").read_text("utf-8")
    checks.append("Notebook全部代码单元执行成功，四张图可解码，报告与说明文件齐全，主指标与报告一致")
    result = {"status": "passed", "checks": checks, "raw_sha256": quality["sha256"], "notebook_code_cells": len(cells)}
    (TABLES / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), "utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    verify()
