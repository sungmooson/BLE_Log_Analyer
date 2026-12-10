def group_rssi(df):

    # Tag ID, Tag Sequence 기준 그룹화
    grouped_df = df.groupby(["tagId", "tagSeq"])

    # 유효한 그룹 저장
    valid_groups = []

  
    for group_key, group_data in grouped_df:

        scanner_ids = set(group_data["sensorOrder"])
        print(group_data)
        if scanner_ids == {1, 2, 3, 4}:
            valid_groups.append((group_key, group_data))

    return valid_groups