def apply_sliding_window(position_df, window_size=3):

    if window_size <1:
        raise ValueError("Window Size는 1 이상이어야 합니다.")

    #원본 좌표 보존
    result_df = position_df.copy()

    # Tag 별 X 좌표 Sliding Window
    result_df["x_filtered"] = (
        result_df.groupby("tagId")["x"]
        .transform(
            lambda x: x.rolling(
                window=window_size,
                min_periods=1
            ).mean()
        )
    )

    # Tag 별 Y 좌표 Sliding Window
    result_df["y_filtered"] = (
        result_df.groupby("tagId")["y"]
        .transform(
            lambda y: y.rolling(
                window=window_size,
                min_periods=1
            ).mean()
        )
    )

    return result_df