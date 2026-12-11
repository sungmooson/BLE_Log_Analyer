
from pathlib import Path
import re

import numpy as np
import pandas as pd
import math


# RTK 좌표 기준 원점
ORIGIN_LAT = 36.363259500
ORIGIN_LON = 127.345600833
EARTH_RADIUS_M = 6378137.0

# ORIGIN_LAT = 36.36073733333333
# ORIGIN_LON = 127.34465966666667
# EARTH_RADIUS_M = 6378137.0

# 바이너리 파일에서 NMEA GGA 문장 검색
_GGA_PATTERN = re.compile(
    rb"\$[A-Z]{2}GGA,[^\r\n$]{0,180}?\*[0-9A-Fa-f]{2}"
)


# 1. NMEA 위경도 -> 십진수 변환
def nmea_to_decimal(value, direction):

    value = float(value)

    degrees = int(value // 100)
    minutes = value - degrees * 100

    if not (0 <= minutes < 60):
        raise ValueError("Invalid NMEA minutes")

    decimal = degrees + minutes / 60.0

    if direction in ("S", "W"):
        decimal = -decimal
    elif direction not in ("N", "E"):
        raise ValueError("Invalid NMEA hemisphere")

    return decimal


# 2. BLE KST -> UTC 변환
def _utc_reference_from_ble(ble_start_kst):

    start = pd.Timestamp(ble_start_kst)

    if pd.isna(start):
        raise ValueError("BLE 시작 시각이 비어 있습니다.")

    if start.tzinfo is None:
        start = start.tz_localize("Asia/Seoul")
    else:
        start = start.tz_convert("Asia/Seoul")

    return start.tz_convert("UTC").tz_localize(None)


# 3. UBX 파일에서 GGA 문장 추출
def _extract_gga(raw):

    found = _GGA_PATTERN.findall(raw)

    if found:
        return found

    # 체크섬이 없는 일반 NMEA 텍스트도 처리
    sentences = []

    for line in raw.splitlines():

        match = re.search(
            rb"\$[A-Z]{2}GGA,[^\r\n$]*",
            line
        )

        if match:
            sentences.append(match.group(0))

    return sentences


# 4. RTK 파일 파싱
def load_rtk_gga(
    rtk_path,
    ble_start_kst=None,
    origin_lat=ORIGIN_LAT,
    origin_lon=ORIGIN_LON,
    fix_only=True
):

    # 파일을 바이너리 형태로 읽기
    raw = Path(rtk_path).read_bytes()

    # GGA 문장 검색
    sentences = _extract_gga(raw)

    if not sentences:
        raise ValueError("GGA 데이터를 찾지 못했습니다.")

    # UTC 날짜 결정
    if ble_start_kst is not None:

        ble_start_utc = _utc_reference_from_ble(
            ble_start_kst
        )

    else:
        # 파일명 YYMMDD_HHMMSS에서 날짜 추출
        match = re.search(
            r"(?<!\d)(\d{6})_\d{6}(?!\d)",
            Path(rtk_path).stem
        )

        if not match:
            raise ValueError(
                "파일명에서 날짜를 찾지 못했습니다."
            )

        date = pd.to_datetime(
            match.group(1),
            format="%y%m%d"
        )

        ble_start_utc = date + pd.Timedelta(hours=6)

    utc_midnight = ble_start_utc.normalize()

    records = []

    # 각 GGA 문장 처리
    for sentence in sentences:

        body = sentence.decode(
            "ascii", errors="ignore"
        ).split("*", 1)[0]

        fields = body.split(",")

        if len(fields) < 10:
            continue

        try:
            # RTK FIX 상태 확인
            quality = int(fields[6])

            if quality == 0 or (fix_only and quality != 4):
                continue

            # UTC 시각 추출
            time_text = fields[1]

            if len(time_text) < 6:
                continue

            hour = int(time_text[:2])
            minute = int(time_text[2:4])
            second = float(time_text[4:])

            if not (
                0 <= hour < 24
                and 0 <= minute < 60
                and 0 <= second < 60
            ):
                continue

            # 위도 및 경도 변환
            lat = nmea_to_decimal(
                fields[2], fields[3]
            )

            lon = nmea_to_decimal(
                fields[4], fields[5]
            )

            if not (
                -90 <= lat <= 90
                and -180 <= lon <= 180
            ):
                continue

            # UTC 날짜 + 시각 결합
            time_of_day = pd.Timedelta(
                hours=hour,
                minutes=minute,
                seconds=second
            )

            candidates = [
                utc_midnight
                + pd.Timedelta(days=delta)
                + time_of_day
                for delta in (-1, 0, 1)
            ]

            utc_ts = min(
                candidates,
                key=lambda candidate: abs(
                    candidate - ble_start_utc
                )
            )

            
            # RTK 위경도 -> 로컬 좌표 변환
            # X: North (+), Y: West (+)
            rtk_x, rtk_y = latlon_to_xy(
                lat, lon, origin_lat, origin_lon
            )

            records.append({
                "rtk_utc": utc_ts,
                "rtk_kst": utc_ts + pd.Timedelta(hours=9),
                "latitude": lat,
                "longitude": lon,
                "rtk_x": rtk_x,
                "rtk_y": rtk_y,
                "fix_quality": quality,
                "satellites": (
                    int(fields[7])
                    if fields[7] else np.nan
                ),
                "hdop": (
                    float(fields[8])
                    if fields[8] else np.nan
                ),
                "altitude_m": (
                    float(fields[9])
                    if fields[9] else np.nan
                )
            })

        except (ValueError, IndexError, OverflowError):
            continue

    # 리스트 -> DataFrame
    rtk_df = pd.DataFrame(records)

    if rtk_df.empty:
        raise ValueError(
            "유효한 RTK 데이터를 찾지 못했습니다."
        )

    # 시간순 정렬 및 중복 시각 제거
    rtk_df = (
        rtk_df.sort_values("rtk_utc")
        .drop_duplicates(
            subset="rtk_utc",
            keep="last"
        )
        .reset_index(drop=True)
    )

    return rtk_df


def latlon_to_xy(lat, lon, origin_lat, origin_lon):

    # WGS84 타원체
    a = EARTH_RADIUS_M
    e2 = 6.69437999014e-3

    mid_lat = math.radians(
        (lat + origin_lat) / 2
    )

    sin_lat = math.sin(mid_lat)
    w = math.sqrt(1 - e2 * sin_lat**2)

    M = a * (1 - e2) / w**3
    N = a / w

    dlat = math.radians(lat - origin_lat)
    dlon = math.radians(lon - origin_lon)

    east = N * math.cos(mid_lat) * dlon
    north = M * dlat

    # 기존 동적 그래프 좌표계
    # X: 북쪽 (+)
    # Y: 서쪽 (+)
    rtk_x = north
    rtk_y = -east

    return rtk_x, rtk_y




# 6. 단독 실행 시 Excel 저장
if __name__ == "__main__":

    import argparse

    parser = argparse.ArgumentParser(
        description="RTK GGA 데이터 파싱"
    )

    parser.add_argument("rtk_file")

    parser.add_argument(
        "ble_start_kst",
        nargs="?",
        default=None
    )

    parser.add_argument(
        "--output",
        default="RTK_Parsed.xlsx"
    )

    parser.add_argument(
        "--all",
        action="store_true"
    )

    args = parser.parse_args()

    df = load_rtk_gga(
        args.rtk_file,
        args.ble_start_kst,
        fix_only=not args.all
    )

    df.to_excel(
        args.output,
        index=False
    )

    print("RTK 데이터 개수:", len(df))
    print(df.head())
    print(df.tail())
    print("Excel 저장 완료:", args.output)
