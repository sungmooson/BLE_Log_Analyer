
from pathlib import Path
import numpy as np
from ppt_exporter import export_graphs_to_ppt

from csv_loader import load_csv
from rssi_filter import filter_rssi
from rssi_group import group_rssi
from position_calculator import calculate_xy
from sliding_window import apply_sliding_window

from rtk_parser import load_rtk_gga
from rtk_matcher import match_ble_rtk


from graph_plotter import plot_ble_rtk_compare

BASE_DIR = Path(__file__).resolve().parent

BLE_PATH = BASE_DIR / "measureLog.csv"
RTK_PATH = BASE_DIR / "COM3___9600_261016_053213.ubx"
OUTPUT_PATH = BASE_DIR / "RTK_BLE_Matched.xlsx"

TAG_ID = 2

RSSI_MIN = -80
RSSI_MAX = 0

# Scanner 2, 4 RSSI 기준값 (직접 설정)
RSSI_THRESHOLD = -65

WINDOW_SIZE = 3
MAX_RTK_GAP_SEC = 0.5


def main():

    # 1. BLE RSSI 데이터 로드 및 필터링
    raw_df = load_csv(str(BLE_PATH))

    filtered_df = filter_rssi(
        raw_df,
        RSSI_MIN,
        RSSI_MAX
    )

    # 2. Scanner 데이터 그룹화 및 좌표 계산
    groups = group_rssi(filtered_df)

    position_df = calculate_xy(groups)

    RSSI_

    if "ts" not in position_df.columns:
        raise ValueError("BLE 좌표에 ts 컬럼이 없습니다.")





    # 3. Tag 선택 및 Timestamp 정렬
    position_df = (
        position_df[
            position_df["tagId"] == TAG_ID
        ]
        .sort_values("ts", kind="stable")
        .reset_index(drop=True)
    )

    

    if position_df.empty:
        raise ValueError("유효한 BLE 좌표가 없습니다.")

    print("BLE 원본 좌표:", len(position_df))

 
    # 4. Scanner 2, 4 RSSI Threshold 필터 적용

    # 원본 좌표 보존
    marked_position_df = position_df.copy()

    # Scanner 2와 4가 모두 Threshold 이상이면 유지
    marked_position_df["rssi_keep"] = (
        (marked_position_df["rssi2"] >= RSSI_THRESHOLD) &
        (marked_position_df["rssi4"] >= RSSI_THRESHOLD)
    )

    # RSSI 필터 통과 좌표 추출
    rssi_position_df = (
        marked_position_df[
            marked_position_df["rssi_keep"]
        ]
        .copy()
        .reset_index(drop=True)
    )

    if rssi_position_df.empty:
        raise ValueError(
            "RSSI 필터 후 유효한 좌표가 없습니다."
        )

    print("RSSI Threshold:", RSSI_THRESHOLD)
    print("BLE 원본 좌표:", len(position_df))
    print("RSSI 필터 후:", len(rssi_position_df))
    print(
        "제거된 좌표:",
        len(position_df) - len(rssi_position_df)
    )


    # 5. Sliding Window 적용

    filtered_position_df = apply_sliding_window(
        rssi_position_df.copy(),
        window_size=WINDOW_SIZE
    ).reset_index(drop=True)

    if len(filtered_position_df) != len(rssi_position_df):
        raise ValueError(
            "Sliding Window 적용 전후 행 개수가 다릅니다."
        )

    # 필터 좌표를 별도 컬럼에 저장
    if {"x_filtered", "y_filtered"}.issubset(
        filtered_position_df.columns
    ):
        rssi_position_df["x_filtered"] = (
            filtered_position_df["x_filtered"]
        )
        rssi_position_df["y_filtered"] = (
            filtered_position_df["y_filtered"]
        )

    elif {"x", "y"}.issubset(
        filtered_position_df.columns
    ):
        rssi_position_df["x_filtered"] = (
            filtered_position_df["x"]
        )
        rssi_position_df["y_filtered"] = (
            filtered_position_df["y"]
        )

    else:
        raise ValueError(
            "Sliding Window 결과 좌표 컬럼을 확인하세요."
        )

    print("Sliding Window 적용 완료")

    # 6. RTK 데이터 파싱
    rtk_df = load_rtk_gga(
        RTK_PATH,
        ble_start_kst=position_df["ts"].min()
    )

    # A. RSSI Threshold 적용 전 원본 좌표
    baseline_matched_df = match_ble_rtk(
        position_df,
        rtk_df,
        max_gap_sec=MAX_RTK_GAP_SEC
    )

    # B. RSSI Threshold 적용 후 좌표
    matched_df = match_ble_rtk(
        rssi_position_df,
        rtk_df,
        max_gap_sec=MAX_RTK_GAP_SEC
    )

    print("RTK 원본 매칭:", len(baseline_matched_df))
    print("RTK 필터 매칭:", len(matched_df))


    # 7. BLE Timestamp 기준 RTK 보간
    matched_df = match_ble_rtk(
        rssi_position_df,
        rtk_df,
        max_gap_sec=MAX_RTK_GAP_SEC
    )

    
    # 7. RMSE 계산
    def calc_rmse(errors):
        errors = errors.dropna()

        if errors.empty:
            return np.nan

        return np.sqrt(np.mean(errors ** 2))

    # A. 필터 적용 전
    baseline_rmse = calc_rmse(
        baseline_matched_df["error_2d"]
    )

    # B. RSSI Threshold 적용 후
    rssi_rmse = calc_rmse(
        matched_df["error_2d"]
    )

    # C. RSSI Threshold + Sliding Window
    filtered_errors = matched_df[
        "filtered_error_2d"
    ].dropna()

    filtered_rmse = calc_rmse(filtered_errors)

    print("\n========== RMSE 비교 ==========")

    print(
        f"원본 RMSE: {baseline_rmse:.3f}m "
        f"({len(baseline_matched_df)}개)"
    )

    print(
        f"RSSI 필터 RMSE: {rssi_rmse:.3f}m "
        f"({len(matched_df)}개)"
    )

    print(
        f"RSSI + Window RMSE: {filtered_rmse:.3f}m "
        f"({len(filtered_errors)}개)"
    )

    print("\n========== 최종 좌표 ==========")

    print(
        matched_df[
            [
                "ts",
                "rssi1", "rssi2",
                "rssi3", "rssi4",
                "diff_x", "diff_y",
                "x", "y",
                "x_filtered", "y_filtered",
                "rtk_x", "rtk_y",
                "error_2d",
                "filtered_error_2d"
            ]
        ].to_string(index=False)
    )

   


    # 9. Excel 저장
    matched_df.to_excel(
        OUTPUT_PATH,
        index=False
    )

    print("Excel 저장 완료:", OUTPUT_PATH)

    # 10. BLE / RTK 좌표 그래프 생성

    # 그래프 1: 필터 적용 전
    plot_ble_rtk_compare(
        ble_df=baseline_matched_df,
        rtk_df=rtk_df,
        ble_x_col="x",
        ble_y_col="y",
        title="BLE vs RTK - Before Filter",
        save_path=BASE_DIR / "BLE_RTK_Before_Filter.png"
    )

    # 그래프 2: Differential + Sliding Window 적용 후
    plot_ble_rtk_compare(
        ble_df=matched_df,
        rtk_df=rtk_df,
        ble_x_col="x_filtered",
        ble_y_col="y_filtered",
        title="BLE vs RTK - After Filter",
        save_path=BASE_DIR / "BLE_RTK_After_Filter.png"
    )

        # 11. PPT 생성
    image_paths = [
        str(BASE_DIR / "BLE_RTK_Before_Filter.png"),
        str(BASE_DIR / "BLE_RTK_After_Filter.png")
    ]

    export_graphs_to_ppt(
        image_paths,
        output_path=str(BASE_DIR / "BLE_Result.pptx"),
        graphs_per_slide=2
    )

    print("PPT 저장 완료")


    print("그래프 2개 저장 완료")


if __name__ == "__main__":
    main()

