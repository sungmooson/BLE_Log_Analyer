"""BLE 위치 좌표와 RTK GGA 위치 좌표를 KST 타임스탬프 기준으로 보간해 매칭.

BLE: ts, x, y (선택: tagId, x_filtered, y_filtered)
RTK: rtk_kst, rtk_x, rtk_y (rtk_parser.load_rtk_gga 결과)
좌표계: 양쪽 모두 X=북쪽(+), Y=서쪽(+)이라고 가정.
"""

import numpy as np
import pandas as pd


def _kst_naive(values):
    """Datetime 문자열/시각을 한국 현지시간의 timezone 없는 Timestamp로 통일."""
    times = pd.to_datetime(values, errors="coerce")
    if isinstance(times.dtype, pd.DatetimeTZDtype):
        times = times.dt.tz_convert("Asia/Seoul").dt.tz_localize(None)
    return times


def match_ble_rtk(position_df, rtk_df, max_gap_sec=0.5):
    """BLE 측정시각에 대응하는 RTK X/Y를 선형 보간하고 오차를 계산.

    - RTK 기록 시간 밖에 있는 BLE 데이터는 제외.
    - 좌우 RTK 샘플 간격이 max_gap_sec를 초과하면 제외.
    - 매칭된 행만 반환하며, 원본 BLE 열은 보존.
    """
    if max_gap_sec <= 0:
        raise ValueError("max_gap_sec는 0보다 커야 합니다.")

    ble_required = {"ts", "x", "y"}
    rtk_required = {"rtk_kst", "rtk_x", "rtk_y"}
    if not ble_required.issubset(position_df.columns):
        raise ValueError(f"BLE 필수 컬럼 누락: {sorted(ble_required - set(position_df.columns))}")
    if not rtk_required.issubset(rtk_df.columns):
        raise ValueError(f"RTK 필수 컬럼 누락: {sorted(rtk_required - set(rtk_df.columns))}")

    ble = position_df.copy()
    rtk = rtk_df.copy()
    ble["ts"] = _kst_naive(ble["ts"])
    rtk["rtk_kst"] = _kst_naive(rtk["rtk_kst"])

    for col in ("x", "y"):
        ble[col] = pd.to_numeric(ble[col], errors="coerce")
    for col in ("rtk_x", "rtk_y"):
        rtk[col] = pd.to_numeric(rtk[col], errors="coerce")

    ble = ble.dropna(subset=["ts", "x", "y"]).sort_values("ts").reset_index(drop=True)
    rtk = (
        rtk.dropna(subset=["rtk_kst", "rtk_x", "rtk_y"])
           .sort_values("rtk_kst")
           .drop_duplicates(subset="rtk_kst", keep="last")
           .reset_index(drop=True)
    )
    if len(rtk) < 2:
        raise ValueError("보간하려면 RTK 시각이 서로 다른 유효 샘플 2개 이상이 필요합니다.")
    if ble.empty:
        raise ValueError("유효한 BLE 좌표가 없습니다.")

    # 나노초 정수로 시간 범위를 찾고, RTK 시작시각을 빼서 부동소수점 정밀도 유지
    rtk_ns = rtk["rtk_kst"].astype("int64").to_numpy()
    ble_ns = ble["ts"].astype("int64").to_numpy()

    in_range = (ble_ns >= rtk_ns[0]) & (ble_ns <= rtk_ns[-1])
    right = np.searchsorted(rtk_ns, ble_ns, side="left")
    right = np.clip(right, 0, len(rtk_ns) - 1)
    left = np.maximum(right - 1, 0)
    gaps = (rtk_ns[right] - rtk_ns[left]) / 1e9

    valid = in_range & (gaps <= max_gap_sec)
    matched = ble.loc[valid].copy().reset_index(drop=True)
    if matched.empty:
        raise ValueError("RTK 매칭 결과 0개: BLE/RTK 시간대 또는 max_gap_sec를 확인하세요.")

    origin_ns = rtk_ns[0]
    rtk_seconds = (rtk_ns - origin_ns) / 1e9
    ble_seconds = (ble_ns[valid] - origin_ns) / 1e9

    matched["rtk_x"] = np.interp(ble_seconds, rtk_seconds, rtk["rtk_x"].to_numpy())
    matched["rtk_y"] = np.interp(ble_seconds, rtk_seconds, rtk["rtk_y"].to_numpy())
    matched["rtk_gap_sec"] = gaps[valid]

    matched["error_x"] = matched["x"] - matched["rtk_x"]
    matched["error_y"] = matched["y"] - matched["rtk_y"]
    matched["error_2d"] = np.hypot(matched["error_x"], matched["error_y"])

    # Sliding Window 결과가 있다면 필터 결과 오차도 별도로 계산
    if {"x_filtered", "y_filtered"}.issubset(matched.columns):
        fx = pd.to_numeric(matched["x_filtered"], errors="coerce")
        fy = pd.to_numeric(matched["y_filtered"], errors="coerce")
        matched["filtered_error_2d"] = np.hypot(fx - matched["rtk_x"], fy - matched["rtk_y"])

    return matched
