"""Dynamic BLE/RTK 위치 오차의 3D RMSE 막대그래프.

- 바닥 X/Y: 타임스탬프에 매칭된 RTK 좌표를 일정 격자(기본 1m)로 묶은 중심 위치.
- 높이 Z: 해당 위치의 sqrt(mean(2D distance error ** 2)).
- Before: 기존 BLE 좌표의 error_2d, After: RSSI+Sliding Window filtered_error_2d.
- 두 그래프는 동일한 위치 축, Z축, 연속 열화상 색상 범위를 사용한다.
- 수집된 실측 좌표만 표시하며, 누락 격자는 보간하지 않는다.

정적 3D 그래프의 thermal 색상/시점/막대 스타일을 재사용함.
"""
from pathlib import Path
import math

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
from matplotlib.cm import ScalarMappable
import matplotlib.patheffects as pe

THERMAL_STOPS = [
    "#10102B", "#1C3172", "#57298A", "#AF246B",
    "#EC4B45", "#FF9434", "#FFD04A", "#FFF8BF",
]

# 이 값들은 기존 정적 3D RMSE 그래프 스타일에 맞춘 설정
RMSE_3D_VIEW_ELEV = 28
RMSE_3D_VIEW_AZIM = 118
RMSE_3D_BAR_WIDTH = 0.58
RMSE_3D_LABEL_FONT_SIZE = 10
RMSE_3D_SHOW_LABELS = True
RMSE_3D_MAX_LABELS = 22  # 겹침 방지를 위해 일부 위치만 숫자로 표시
RMSE_3D_DPI = 220

# 사용자가 수정할 설정
RTK_GRID_SIZE_M = 1.0       # X/Y 위치별 RMSE 집계 격자 간격
RMSE_3D_MIN_SAMPLES = 1     # 격자 내 최소 BLE/RTK 매칭 개수
RMSE_3D_X_MIN = -6          # Before/After 공통 축 기본 범위
RMSE_3D_X_MAX = 6
RMSE_3D_Y_MIN = -6
RMSE_3D_Y_MAX = 6
RMSE_3D_AUTO_ZOOM = True  # 실측 RTK 위치에 맞춰 두 그래프의 축을 함께 확대
RMSE_3D_VIEW_AZIM = 128


def build_spatial_rmse(matched_df, error_col, grid_size_m=1.0, min_samples=1):
    """RTK X/Y의 공간 격자별 2D RMSE 계산: sqrt(sum(error_2d^2) / n).

    같은 격자에 서로 다른 시각/폴더의 측정값이 들어오면 표본 수를 기준으로
    합산하여 집계한다. 이미 계산된 RMSE 값의 단순 산술평균은 사용하지 않는다.
    """
    if grid_size_m <= 0:
        raise ValueError("grid_size_m은 0보다 커야 합니다.")
    if min_samples < 1:
        raise ValueError("min_samples는 1 이상이어야 합니다.")

    required = {"rtk_x", "rtk_y", error_col}
    if not required.issubset(matched_df.columns):
        raise ValueError(f"3D RMSE 입력 컬럼 누락: {sorted(required - set(matched_df.columns))}")

    data = matched_df.loc[:, ["rtk_x", "rtk_y", error_col]].copy()
    for col in data.columns:
        data[col] = pd.to_numeric(data[col], errors="coerce")
    data = data.replace([np.inf, -np.inf], np.nan).dropna()
    data = data.loc[data[error_col] >= 0].copy()

    columns = ["ref_x", "ref_y", "sample_count", "sum_error_sq", "rmse_2d"]
    if data.empty:
        return pd.DataFrame(columns=columns)

    # 가장 가까운 grid_size_m 격자점에 할당 (반올림; -0.5m는 -1m로)
    def _nearest_grid(values):
        units = values.to_numpy(dtype=float) / grid_size_m
        rounded = np.sign(units) * np.floor(np.abs(units) + 0.5)
        return np.round(rounded * grid_size_m, 8)

    data["ref_x"] = _nearest_grid(data["rtk_x"])
    data["ref_y"] = _nearest_grid(data["rtk_y"])
    data["error_sq"] = data[error_col].to_numpy(dtype=float) ** 2

    grouped = data.groupby(["ref_x", "ref_y"], as_index=False).agg(
        sample_count=("error_sq", "size"),
        sum_error_sq=("error_sq", "sum"),
    )
    grouped = grouped.loc[grouped["sample_count"] >= min_samples].copy()
    grouped["rmse_2d"] = np.sqrt(grouped["sum_error_sq"] / grouped["sample_count"])
    return grouped.sort_values(["ref_x", "ref_y"]).reset_index(drop=True)[columns]



def _choose_label_indices(summary, max_labels, grid_size_m):
    """근접한 격자의 RMSE 수치끼리 겹치지 않도록 레이블 후보 선택.

    최대 RMSE 등 큰 값을 우선 선택하고, 이미 선택된 격자와
    X/Y가 동시에 가까운 포인트의 숫자는 생략한다. 막대는 절대 생략하지 않는다.
    """
    n = len(summary)
    if max_labels <= 0 or n <= max_labels:
        return list(range(n))

    x = summary["ref_x"].to_numpy(dtype=float)
    y = summary["ref_y"].to_numpy(dtype=float)
    z = summary["rmse_2d"].to_numpy(dtype=float)
    order = np.argsort(-z, kind="stable")
    picked = []
    for i in order:
        if len(picked) >= max_labels:
            break
        # 1m 이내 인접 위치는 최대한 숫자 중복 방지.
        if any(abs(x[i] - x[j]) <= grid_size_m * 1.01 and
               abs(y[i] - y[j]) <= grid_size_m * 1.01 for j in picked):
            continue
        picked.append(int(i))
    return picked


def _draw_thermal_bars(summary, title, save_path, *, grid_size_m, axis_bounds, zmax, norm, cmap):
    fig = plt.figure(figsize=(12, 9), facecolor="white")
    ax = fig.add_subplot(111, projection="3d")

    width = min(RMSE_3D_BAR_WIDTH, grid_size_m * 0.65)
    xs = summary["ref_x"].to_numpy(dtype=float)
    ys = summary["ref_y"].to_numpy(dtype=float)
    zs = summary["rmse_2d"].to_numpy(dtype=float)

    if len(summary):
        ax.bar3d(
            xs - width / 2, ys - width / 2, np.zeros(len(zs)),
            np.full(len(zs), width), np.full(len(zs), width), zs,
            color=cmap(norm(zs)),
            edgecolor=(.12, .12, .17, .54), linewidth=.23,
            shade=False, alpha=.98, zsort="average"
        )
        if RMSE_3D_SHOW_LABELS:
            # 모든 막대는 표시하되 숫자는 근접한 위치끼리 겹치지 않게 일부만 표시.
            # 각 위치 구간을 골고루 보여주면서 큰 RMSE 값도 우선 표시한다.
            keep_indices = _choose_label_indices(summary, RMSE_3D_MAX_LABELS, grid_size_m)
            for idx in keep_indices:
                x, y, z = xs[idx], ys[idx], zs[idx]
                ax.text(
                    x, y, z + max(zmax * 0.025, 0.09), f"{z:.2f}",
                    color="#111827", fontsize=RMSE_3D_LABEL_FONT_SIZE,
                    weight="semibold", ha="center", va="bottom",
                    path_effects=[pe.withStroke(linewidth=3.0, foreground="white")],
                )
    else:
        ax.text2D(.5, .5, "No valid RMSE bins", transform=ax.transAxes,
                  ha="center", va="center", fontsize=16)

    xmin, xmax, ymin, ymax = axis_bounds
    ax.set(xlim=(xmin, xmax), ylim=(ymin, ymax), zlim=(0, zmax))
    ax.set_xticks(np.arange(math.ceil(xmin), math.floor(xmax) + 1, 1))
    ax.set_yticks(np.arange(math.ceil(ymin), math.floor(ymax) + 1, 1))
    ax.set_zticks(np.arange(0, math.floor(zmax) + 1, 1))
    ax.set_xlabel("RTK Reference X (m)", labelpad=11)
    ax.set_ylabel("RTK Reference Y (m)", labelpad=11)
    ax.set_zlabel("2D RMSE (m)", labelpad=11)
    ax.tick_params(labelsize=9, colors="#20242C")
    ax.view_init(elev=RMSE_3D_VIEW_ELEV, azim=RMSE_3D_VIEW_AZIM)
    # X축 거리가 좁은 동적 경로에서도 3D 상자가 지나치게 가늘어지지 않도록 표시 비율 사용
    ax.set_box_aspect((1.1, 1.2, 0.85), zoom=1.10)
    for axis in (ax.xaxis, ax.yaxis, ax.zaxis):
        axis.pane.set_facecolor((.95, .96, .98, 1.))
        axis._axinfo["grid"]["color"] = (.70, .72, .77, .60)

    fig.suptitle(title, fontsize=19, weight="medium", y=.96, color="#111827")
    fig.subplots_adjust(left=.015, right=.84, top=.92, bottom=.10)
    cax = fig.add_axes([.89, .21, .022, .57])
    cb = fig.colorbar(ScalarMappable(norm=norm, cmap=cmap), cax=cax)
    cb.set_label("2D RMSE (m)", fontsize=11)
    cb.ax.tick_params(labelsize=9)
    fig.text(
        .04, .018,
        f"Thermal colors by 2D RMSE (m) | RTK {grid_size_m:g}m grid | Measured samples only",
        fontsize=9, color="#555B66",
    )
    save_path = Path(save_path)
    save_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(save_path, dpi=RMSE_3D_DPI, facecolor="white")
    plt.close(fig)
    return save_path


def export_dynamic_rmse_3d(before_df, after_df, output_dir, tag_id=2,
                           grid_size_m=RTK_GRID_SIZE_M,
                           min_samples=RMSE_3D_MIN_SAMPLES):
    """모든 측정 폴더를 합쳐 Before/After 3D RMSE PNG 2장과 CSV 2장을 만든다.

    Returns:
        (before_png_path, after_png_path)
    """
    before = build_spatial_rmse(before_df, "error_2d", grid_size_m, min_samples)
    after = build_spatial_rmse(after_df, "filtered_error_2d", grid_size_m, min_samples)
    if before.empty and after.empty:
        raise ValueError("3D RMSE를 계산할 수 있는 RTK 매칭 데이터가 없습니다.")

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    before.to_csv(output_dir / "Dynamic_3D_RMSE_Before.csv", index=False, encoding="utf-8-sig")
    after.to_csv(output_dir / "Dynamic_3D_RMSE_After.csv", index=False, encoding="utf-8-sig")

    all_rmse = np.concatenate([before["rmse_2d"].to_numpy(), after["rmse_2d"].to_numpy()])
    zmax = max(1.0, float(math.ceil(all_rmse.max() * 1.12 + .1)))
    norm = Normalize(vmin=0.0, vmax=zmax)
    cmap = LinearSegmentedColormap.from_list("BLE Thermal", THERMAL_STOPS, N=256)

    xs = pd.concat([before["ref_x"], after["ref_x"]], ignore_index=True)
    ys = pd.concat([before["ref_y"], after["ref_y"]], ignore_index=True)
    if RMSE_3D_AUTO_ZOOM:
        # 두 그래프에 동일한 축 범위 적용. 기존 -6~+6 고정 축 대신
        # 실제 RTK 포인트가 존재하는 범위만 확대한다.
        margin = max(grid_size_m * 0.6, RMSE_3D_BAR_WIDTH * 0.8)
        xlow = float(xs.min()) - margin
        xhigh = float(xs.max()) + margin
        ylow = float(ys.min()) - margin
        yhigh = float(ys.max()) + margin

        # 한 줄 이동 등 한 축의 범위가 거의 0이어도 보기 좋은 최소 공간 확보
        def _min_span(lo, hi, min_span):
            if hi - lo < min_span:
                mid = (lo + hi) / 2
                return mid - min_span / 2, mid + min_span / 2
            return lo, hi

        xlow, xhigh = _min_span(xlow, xhigh, 3.0)
        ylow, yhigh = _min_span(ylow, yhigh, 3.0)
        axis_bounds = (xlow, xhigh, ylow, yhigh)
    else:
        margin = max(grid_size_m, RMSE_3D_BAR_WIDTH) * .6
        axis_bounds = (
            min(RMSE_3D_X_MIN, float(xs.min())) - margin,
            max(RMSE_3D_X_MAX, float(xs.max())) + margin,
            min(RMSE_3D_Y_MIN, float(ys.min())) - margin,
            max(RMSE_3D_Y_MAX, float(ys.max())) + margin,
        )

    before_path = _draw_thermal_bars(
        before, f"Dynamic 3D RMSE - Tag {tag_id} | Original",
        output_dir / f"Dynamic_3D_RMSE_Tag{tag_id}_Before.png",
        grid_size_m=grid_size_m, axis_bounds=axis_bounds, zmax=zmax, norm=norm, cmap=cmap,
    )
    after_path = _draw_thermal_bars(
        after, f"Dynamic 3D RMSE - Tag {tag_id} | RSSI + Sliding Window",
        output_dir / f"Dynamic_3D_RMSE_Tag{tag_id}_After.png",
        grid_size_m=grid_size_m, axis_bounds=axis_bounds, zmax=zmax, norm=norm, cmap=cmap,
    )
    print(f"3D RMSE 생성: Before {len(before)}격자 / After {len(after)}격자, 공통 Z 최대 {zmax:.1f}m")
    return before_path, after_path
