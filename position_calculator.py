import pandas as pd

def calculate_xy(valid_groups):

    results = []

    for group_key, group_data in valid_groups:

        # Tag ID 및 Sequence
        tag_id, tag_seq = group_key

        # 대표 timestamp 산출 
        ts = pd.to_datetime(group_data["ts"]).mean()

        # Scanner 별 RSSI 산출
        rssi1 = group_data[group_data["sensorOrder"] == 1]["rssi"].iloc[0]
        rssi2 = group_data[group_data["sensorOrder"] == 2]["rssi"].iloc[0]
        rssi3 = group_data[group_data["sensorOrder"] == 3]["rssi"].iloc[0]
        rssi4 = group_data[group_data["sensorOrder"] == 4]["rssi"].iloc[0]

        # Differential 계산
        diff_x = rssi4 - rssi2
        diff_y = rssi3 - rssi1

        # BLE X/Y 좌표 계산
        x = diff_x * 0.2
        y = diff_y * 0.2

        results.append( {
            "tagId": tag_id,
            "tagSeq": tag_seq,
            "ts": ts,
            "rssi1": rssi1,
            "rssi2": rssi2,
            "rssi3": rssi3,
            "rssi4": rssi4,
            "diff_x": diff_x,
            "diff_y": diff_y,
            "x": x,
            "y": y
        })

    columns = [
    "tagId", "tagSeq", "ts",
    "rssi1", "rssi2", "rssi3", "rssi4",
    "diff_x", "diff_y",
    "x", "y"
    ]

    position_df = pd.DataFrame(
        results,
        columns=columns
    )
    
    # Tag별 시간순 정렬
    position_df = position_df.sort_values(
        ["tagId", "ts"]
    ).reset_index(drop=True)

    return position_df
