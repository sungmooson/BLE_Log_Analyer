"""Dynamic 폴더별 BLE/RTK 비교 그래프 생성 + PowerPoint 일괄 내보내기.

디렉터리 예시:
    study/
      dynamic_batch_processor.py
      csv_loader.py, rssi_filter.py, rssi_group.py, ...
      Dynamic/
        X0_1/measureLog.csv, *.ubx
        X1_1/measureLog.csv, *.ubx
        results/  <-- 자동 생성

각 측정 폴더의 Scanner 2/4 RSSI Threshold 필터 전/후 그래프를 PPT 슬라이드 1개에 배치한다.
"""

from pathlib import Path
import numpy as np
import pandas as pd

# 폴더 배치 실행 시 matplotlib 그래프 창이 실행을 막지 않도록 파일 저장 전용 사용
import matplotlib
matplotlib.use("Agg")

from csv_loader import load_csv
from rssi_filter import filter_rssi
from rssi_group import group_rssi
from position_calculator import calculate_xy
from sliding_window import apply_sliding_window
from rtk_parser import load_rtk_gga
from rtk_matcher import match_ble_rtk
from graph_plotter import plot_ble_rtk_compare
from ppt_exporter import export_graphs_to_ppt
from dynamic_rmse_3d import export_dynamic_rmse_3d, RTK_GRID_SIZE_M, RMSE_3D_MIN_SAMPLES


BASE_DIR = Path(__file__).resolve().parent
DYNAMIC_DIR = BASE_DIR / "Dynamic"
OUTPUT_ROOT = DYNAMIC_DIR / "results"

TAG_ID = 2
RSSI_MIN = -80
RSSI_MAX = 0
WINDOW_SIZE = 3
MAX_RTK_GAP_SEC = 0.5
# Scanner 2와 4에 공통 적용할 수동 RSSI Threshold (dBm)
RSSI_THRESHOLD = -65


def rmse_from(df, column):
    """RTK 매칭 행이 비어 있는 경우 NaN을 돌려준다."""
    if column not in df.columns:
        return np.nan
    errors = df[column].dropna().to_numpy(dtype=float)
    if errors.size == 0:
        return np.nan
    return float(np.sqrt(np.mean(errors ** 2)))


def find_input_files(folder):
    """각 측정 폴더에는 measureLog.csv 및 UBX 파일이 정확히 하나씩 있어야 한다."""
    csv_path = folder / "measureLog.csv"
    ubx_files = sorted(
        p for p in folder.iterdir()
        if p.is_file() and p.suffix.lower() == ".ubx"
    )

    if not csv_path.is_file():
        raise FileNotFoundError(f"measureLog.csv 없음: {csv_path}")
    if len(ubx_files) != 1:
        raise ValueError(
            f"UBX 파일은 폴더당 1개가 필요합니다: {folder} "
            f"(검색된 수: {len(ubx_files)})"
        )
    return csv_path, ubx_files[0]


def process_folder(folder):
    """폴더 하나를 처리하고 (Before PNG, After PNG) 경로를 반환."""
    folder_name = folder.name
    print(f"\n========== {folder_name} ==========")

    ble_path, rtk_path = find_input_files(folder)
    print("BLE:", ble_path.name, "/ RTK:", rtk_path.name)

    # 1. BLE 로그 로드 / Threshold
    raw_df = load_csv(str(ble_path))
    filtered_df = filter_rssi(raw_df, RSSI_MIN, RSSI_MAX)

    # 2. Scanner별 수신 그룹 / 좌표 계산
    groups = group_rssi(filtered_df)
    position_df = calculate_xy(groups)
    if not {"tagId", "ts", "x", "y"}.issubset(position_df.columns):
        raise ValueError("BLE 좌표 필수 컬럼(tagId, ts, x, y) 누락")

    position_df = (
        position_df.loc[position_df["tagId"] == TAG_ID]
        .sort_values("ts", kind="stable")
        .reset_index(drop=True)
    )
    if position_df.empty:
        raise ValueError(f"Tag {TAG_ID}의 유효 BLE 좌표가 없습니다.")

    # 3. Scanner 2, 4 공통 RSSI Threshold (원본 position_df 보존)
    required_rssi_cols = {"rssi2", "rssi4"}
    if not required_rssi_cols.issubset(position_df.columns):
        raise ValueError(
            "좌표 데이터에 RSSI 컬럼 누락: "
            + ", ".join(sorted(required_rssi_cols - set(position_df.columns)))
            + ". position_calculator.py가 rssi1~4를 함께 반환하는지 확인하세요."
        )

    marked_position_df = position_df.copy()
    rssi2 = pd.to_numeric(marked_position_df["rssi2"], errors="coerce")
    rssi4 = pd.to_numeric(marked_position_df["rssi4"], errors="coerce")
    marked_position_df["rssi_keep"] = (
        (rssi2 >= RSSI_THRESHOLD) & (rssi4 >= RSSI_THRESHOLD)
    )
    rssi_position_df = (
        marked_position_df.loc[marked_position_df["rssi_keep"]]
        .copy()
        .reset_index(drop=True)
    )
    if rssi_position_df.empty:
        raise ValueError(
            f"Scanner 2, 4 RSSI Threshold({RSSI_THRESHOLD} dBm) 통과 좌표가 없습니다."
        )

    print(
        f"RSSI Threshold {RSSI_THRESHOLD} dBm (Scanner 2 AND 4): "
        f"{len(position_df)}개 → {len(rssi_position_df)}개 "
        f"(제거 {len(position_df) - len(rssi_position_df)}개)"
    )

    # 4. RSSI 필터 통과 좌표에 Sliding Window 적용 (원본 x/y는 보존)
    filtered_position_df = apply_sliding_window(
        rssi_position_df.copy(), window_size=WINDOW_SIZE
    ).reset_index(drop=True)
    if len(filtered_position_df) != len(rssi_position_df):
        raise ValueError("Sliding Window 전/후 행 개수가 달라졌습니다.")

    if {"x_filtered", "y_filtered"}.issubset(filtered_position_df.columns):
        rssi_position_df["x_filtered"] = filtered_position_df["x_filtered"]
        rssi_position_df["y_filtered"] = filtered_position_df["y_filtered"]
    elif {"x", "y"}.issubset(filtered_position_df.columns):
        rssi_position_df["x_filtered"] = filtered_position_df["x"]
        rssi_position_df["y_filtered"] = filtered_position_df["y"]
    else:
        raise ValueError("Sliding Window 출력 좌표 컬럼이 없습니다.")

    # 5. RTK 파싱 / 동일 RTK 데이터로 원본과 필터 결과를 각각 매칭
    rtk_df = load_rtk_gga(
        str(rtk_path), ble_start_kst=position_df["ts"].min()
    )
    baseline_matched_df = match_ble_rtk(
        position_df, rtk_df, max_gap_sec=MAX_RTK_GAP_SEC
    )
    matched_df = match_ble_rtk(
        rssi_position_df, rtk_df, max_gap_sec=MAX_RTK_GAP_SEC
    )

    baseline_rmse = rmse_from(baseline_matched_df, "error_2d")
    rssi_rmse = rmse_from(matched_df, "error_2d")
    final_rmse = rmse_from(matched_df, "filtered_error_2d")
    print(f"원본 좌표: {len(position_df)}개 → RSSI 통과: {len(rssi_position_df)}개")
    print(f"RTK 매칭: 원본 {len(baseline_matched_df)}개, 필터 후 {len(matched_df)}개")
    print(f"RMSE 원본 {baseline_rmse:.3f}m / RSSI {rssi_rmse:.3f}m / RSSI+Window {final_rmse:.3f}m")

    # 6. 폴더별 분석 결과 및 이미지 저장
    output_dir = OUTPUT_ROOT / folder_name
    output_dir.mkdir(parents=True, exist_ok=True)
    matched_df.to_excel(output_dir / f"{folder_name}_RTK_BLE_Matched.xlsx", index=False)

    before_path = output_dir / f"{folder_name}_Before.png"
    after_path = output_dir / f"{folder_name}_After.png"

    plot_ble_rtk_compare(
        ble_df=baseline_matched_df,
        rtk_df=rtk_df,
        ble_x_col="x", ble_y_col="y",
        title=f"{folder_name} - BLE vs RTK - Before Filter",
        save_path=before_path,
    )
    plot_ble_rtk_compare(
        ble_df=matched_df,
        rtk_df=rtk_df,
        ble_x_col="x_filtered", ble_y_col="y_filtered",
        title=f"{folder_name} - BLE vs RTK - After Filter",
        save_path=after_path,
    )
    print("그래프 저장 완료:", before_path.name, "/", after_path.name)
    return before_path, after_path, baseline_matched_df, matched_df


def main():
    if not DYNAMIC_DIR.is_dir():
        raise FileNotFoundError(f"Dynamic 폴더 없음: {DYNAMIC_DIR}")
    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)

    folders = sorted(
        (p for p in DYNAMIC_DIR.iterdir()
         if p.is_dir() and p.name.lower() != "results"),
        key=lambda p: p.name.lower(),
    )
    if not folders:
        raise ValueError(f"처리할 측정 폴더가 없습니다: {DYNAMIC_DIR}")

    image_paths = []
    before_matched_frames = []
    after_matched_frames = []
    failures = []
    for folder in folders:
        try:
            before_path, after_path, before_matched_df, after_matched_df = process_folder(folder)
            # 각 폴더별 Before/After를 한 슬라이드에 배치한다.
            image_paths.extend([str(before_path), str(after_path)])
            before_matched_frames.append(before_matched_df.assign(source_folder=folder.name))
            after_matched_frames.append(after_matched_df.assign(source_folder=folder.name))
        except (ValueError, FileNotFoundError, KeyError, TypeError) as exc:
            # 입력 파일 누락 또는 유효 좌표 부족 시 해당 폴더만 건너뜀.
            print(f"[SKIP] {folder.name}: {exc}")
            failures.append((folder.name, str(exc)))

    if image_paths:
        # 전체 폴더 통합 3D RMSE: RTK 공간 격자별 RMSE 계산
        try:
            before_all = pd.concat(before_matched_frames, ignore_index=True)
            after_all = pd.concat(after_matched_frames, ignore_index=True)
            three_d_before, three_d_after = export_dynamic_rmse_3d(
                before_all,
                after_all,
                output_dir=OUTPUT_ROOT / "3D_RMSE",
                tag_id=TAG_ID,
                grid_size_m=RTK_GRID_SIZE_M,
                min_samples=RMSE_3D_MIN_SAMPLES,
            )
            # 폴더별 2D 슬라이드 이후 마지막 슬라이드에 3D Before/After 추가
            image_paths.extend([str(three_d_before), str(three_d_after)])
        except (ValueError, KeyError, TypeError) as exc:
            print(f"[WARN] 3D RMSE 그래프 미생성: {exc}")

        ppt_path = OUTPUT_ROOT / "BLE_Result.pptx"
        export_graphs_to_ppt(
            image_paths,
            output_path=str(ppt_path),
            graphs_per_slide=2,
            per_slide_aspect=True,
        )
        print(f"\nPPT 저장 완료: {ppt_path}")
        print(f"완료: {len(before_matched_frames)}/{len(folders)} 폴더, PPT 슬라이드 {len(image_paths)//2}장")
    else:
        print("\nPPT 미생성: 정상적으로 처리된 측정 폴더가 없습니다.")

    if failures:
        print("\n처리 실패한 폴더:")
        for name, reason in failures:
            print(f"  - {name}: {reason}")


if __name__ == "__main__":
    main()
