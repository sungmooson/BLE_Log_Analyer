import pandas as pd

# 숫자만 rssi값으로 저장하기 위해서 to_numeric 사용, fittered_df 객체를 하나 만들어서 fitter 된 데이터 저장
def filter_rssi(df, rssi_min, rssi_max):

    if rssi_min > rssi_max:
        raise ValueError("RSSI 최소값이 최대값보다 큽니다.")

    rssi = pd.to_numeric(df["rssi"])

    condition = (
        (rssi >= rssi_min) &
        (rssi <= rssi_max)
    )

    filtered_df = df.loc[condition].copy()

    print(filtered_df.head())
    return filtered_df
