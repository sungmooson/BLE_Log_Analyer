import re
import math
import pandas as pd

from pathlib import Path
from datetime import datatime, timedelta



def parser_ref_point(folder_name):

    coord_name = folder_name

    print("원본 폴더명:", folder_name)
    print("분리 결과:", coord_name.split("_"))

    x_text, y_text = coord_name.split("_")

    if not x_text.startswith("X") or not y_text.startswith("Y"):
        raise ValueError(f"잘못된 좌표 폴더명: {folder_name}")

    # X, Y 문자 제거 후 실수형으로 변환
    ref_x = float(x_text[1:])
    ref_y = float(y_text[1:])

    return ref_x, ref_y