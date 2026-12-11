"""BLE 동적 테스트: Y Differential(RSSI3 - RSSI1) 기반 유효 구간 검출.

0 교차점을 중심으로 좌우로 확장하며 |diff_y|가 증가하다가 감소하는
첫 지점을 찾는다. 감소가 시작된 지점부터 각 방향으로 지정된 개수의
포인트를 포함하고, 그 바깥의 포인트는 필터링한다.
0이면 감소 직전 포인트까지만 유지한다.

왕복 로그는 한 번의 편도 이동(pass)씩 따로 전달해야 한다.
"""

import numpy as np
import pandas as pd


def _find_sign_crossings(values):
    """0 값은 건너뛰되 0을 사이에 둔 부호 전환도 검출한다."""
    nonzero = np.flatnonzero(np.isfinite(values) & (values != 0))
    return [
        (int(i), int(j))
        for i, j in zip(nonzero[:-1], nonzero[1:])
        if np.sign(values[i]) != np.sign(values[j])
    ]


def _outer_boundary(values, indices, decrease_points, min_drop_db):
    """교차점 가까운 곳 -> 바깥쪽으로 탐색하여 유지 경계 인덱스를 결정."""
    magnitudes = np.abs(values)
    first_decrease = None
    for step in range(1, len(indices)):
        prev_i, cur_i = indices[step - 1], indices[step]
        if magnitudes[cur_i] < magnitudes[prev_i] - min_drop_db:
            first_decrease = step
            break

    if first_decrease is None:
        return indices[-1], None

    # 0: 감소 직전 지점까지만 유지, 1: 감소 첫 지점까지 포함
    last_step = min(first_decrease + decrease_points - 1, len(indices) - 1)
    return indices[last_step], indices[first_decrease]


def mark_y_differential_segment(
    position_df,
    decrease_points=1,
    min_drop_db=0.0,
    tag_col="tagId",
    time_col="ts",
    diff_col="diff_y",
):
    """각 Tag의 Y Differential 유효 구간 표시.

    Args:
        decrease_points: 좌/우 각각, 절댓값이 감소하기 시작한 포인트를
                         몇 개까지 포함할지 지정 (0 이상).
                         0이면 감소 시작 직전까지만 유지.
        min_drop_db: 감소 시작으로 간주할 최소 감소량(dB). 기본 0.

    Returns:
        입력 DataFrame의 모든 열 + ``diff_keep``(bool). 시간순 정렬.
        값이 0을 교차하지 않으면 그 Tag는 모두 유지한다(보수적 처리).

    주의: 부호 교차가 여러 번이면 왕복/노이즈 가능성이 있으므로
          임의로 자르지 않고 ValueError를 발생시킨다.
    """
    if isinstance(decrease_points, bool) or not isinstance(decrease_points, int) or decrease_points < 0:
        raise ValueError("decrease_points는 0 이상의 정수여야 합니다.")
    if min_drop_db < 0:
        raise ValueError("min_drop_db는 0 이상이어야 합니다.")

    df = position_df.copy()
    if diff_col not in df.columns:
        if {"rssi1", "rssi3"}.issubset(df.columns):
            df[diff_col] = pd.to_numeric(df["rssi3"], errors="coerce") - pd.to_numeric(df["rssi1"], errors="coerce")
        else:
            raise ValueError(f"{diff_col} 컬럼 또는 rssi1/rssi3 컬럼이 필요합니다.")

    required = {tag_col, time_col}
    if not required.issubset(df.columns):
        raise ValueError(f"필수 컬럼이 없습니다: {required - set(df.columns)}")

    df[time_col] = pd.to_datetime(df[time_col], errors="coerce")
    df[diff_col] = pd.to_numeric(df[diff_col], errors="coerce")
    if df[[tag_col, time_col, diff_col]].isna().any().any():
        raise ValueError("tagId, ts 또는 diff_y에 결측/비정상 값이 있습니다.")

    df = df.sort_values([tag_col, time_col], kind="stable").reset_index(drop=True)
    df["diff_keep"] = True

    for tag_id, group in df.groupby(tag_col, sort=False):
        values = group[diff_col].to_numpy(dtype=float)
        crossings = _find_sign_crossings(values)
        if not crossings:
            print(f"Tag {tag_id}: 부호 교차 없음 → {len(group)}개 전체 유지")
            continue
        if len(crossings) > 1:
            print(
            f"Tag {tag_id}: 부호 교차 {len(crossings)}회 검출. "
            "구간 판단 불가 → Differential 필터 미적용"
            )
            continue

        left_cross, right_cross = crossings[0]
        left_indices = list(range(left_cross, -1, -1))
        right_indices = list(range(right_cross, len(group)))

        left_boundary, left_turn = _outer_boundary(values, left_indices, decrease_points, min_drop_db)
        right_boundary, right_turn = _outer_boundary(values, right_indices, decrease_points, min_drop_db)

        mask = np.zeros(len(group), dtype=bool)
        mask[left_boundary:right_boundary + 1] = True
        df.loc[group.index, "diff_keep"] = mask

        print(
            f"Tag {tag_id}: 부호 교차 {left_cross + 1}↔{right_cross + 1}, "
            f"유지 {left_boundary + 1}~{right_boundary + 1}번째 "
            f"({int(mask.sum())}/{len(group)}개), "
            f"감소 시작 좌/우={None if left_turn is None else left_turn + 1}/"
            f"{None if right_turn is None else right_turn + 1}"
        )

    return df


if __name__ == "__main__":
    sample = [-9, -10, -20, -19, -18, -17, 5, 10, 11, 7, 6]
    test_df = pd.DataFrame({
        "tagId": [2] * len(sample),
        "ts": pd.date_range("2026-10-16 14:49:00", periods=len(sample), freq="s"),
        "diff_y": sample,
    })
    expected = {
        0: [-20, -19, -18, -17, 5, 10, 11],
        1: [-10, -20, -19, -18, -17, 5, 10, 11, 7],
        2: [-9, -10, -20, -19, -18, -17, 5, 10, 11, 7, 6],
    }
    for points, expected_values in expected.items():
        marked = mark_y_differential_segment(test_df, decrease_points=points)
        kept = marked.loc[marked["diff_keep"], "diff_y"].tolist()
        print(f"decrease_points={points}: {kept}")
        assert kept == expected_values
    print("예시 수열 테스트 통과")
