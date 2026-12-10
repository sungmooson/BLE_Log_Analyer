import pandas as pd

from pathlib import Path
from csv_loader import load_csv
from rssi_filter import filter_rssi
from rssi_group import group_rssi
from position_calculator import calculate_xy
from sliding_window import apply_sliding_window
from graph_plotter import plot_xy
from ref_parser import parser_ref_point
from xlsx_exporter import save_stage_xlsx

def create_graphs_from_folders(
    root_dir,
    output_dir,
    tag_id=1,
    rssi_min=-80,
    rssi_max=-30,
    window_size=3,
):

    
    print("CSV 검색 경로:", root_dir)

    # glob() 지정한 패턴에 맞는 파일이나 폴더를 검색하는 메서드
    # *: 바로 아래에 있는 임의의 폴더 이름
    print("검색된 CSV:", sorted(root_dir.glob("*/measureLog.csv"))) 

    
    """Make one XY graph per coordinate folder and return PNG paths in order."""
    root_dir = Path(root_dir)
    output_dir = Path(output_dir)


    if not root_dir.is_dir():
        raise FileNotFoundError(f"측정 폴더를 찾을 수 없습니다: {root_dir}")

    # One measureLog.csv per immediate child folder (one coordinate point).
    csv_files = sorted(root_dir.glob("*/measureLog.csv"))
    if not csv_files:
        raise FileNotFoundError(
            f"하위 폴더에 measureLog.csv 파일이 없습니다: {root_dir}"
        )

    output_dir.mkdir(parents=True, exist_ok=True)
    image_paths = []
    # enumerate() 리스트를 순회하면서 각 요소의 순번(index)과 요소의 값(value)을 함께 제공하는 함수
    for index, csv_path in enumerate(csv_files, start=1):
        folder_name = csv_path.parent.name[3:]  # e.g. 01_X-0.4_Y-2.99
        # XLSX 저장 폴더
        xlsx_dir = output_dir.parent / "xlsx"/ folder_name
        # f-string 문자열 안에 변수나 계산 결과를 넣을 수 있도록 하는 문법 
        print(f"\n[{index}/{len(csv_files)}] 처리 중: {folder_name}")

        # Reuse the existing single-file processing modules.
        df = load_csv(str(csv_path))
        save_stage_xlsx(df, xlsx_dir, "01_Raw.xlsx")
        filtered_df = filter_rssi(df, rssi_min, rssi_max)
        save_stage_xlsx(filtered_df, xlsx_dir, "02_RSSI_Filtered.xlsx")
        valid_groups = group_rssi(filtered_df)
        
        if not valid_groups:
            print("  Scanner 4대가 모두 수신된 그룹이 없어 건너뜁니다.")
            continue

        position_df = calculate_xy(valid_groups)
        save_stage_xlsx(position_df, xlsx_dir, "04_Position_XY.xlsx")
        ref_x, ref_y = parser_ref_point(folder_name)

        if position_df.empty or not (position_df["tagId"] == tag_id).any():
            print(f"  Tag {tag_id}의 유효 좌표가 없어 건너뜁니다.")
            continue

        filtered_position_df = apply_sliding_window(
            position_df,
            window_size=window_size,
        )
        save_stage_xlsx(filtered_position_df, xlsx_dir, "05_Sliding_Window.xlsx")
        image_path = output_dir / f"{index:02d}_{folder_name}_tag{tag_id}.png"

    

        plot_xy(
            filtered_position_df,
            tag_id=tag_id,
            save_path=str(image_path),
            show=False,
            title=f"{folder_name} | Tag {tag_id}",
            ref_point=(ref_x, ref_y)
        )
        image_paths.append(str(image_path))
        print(f"  그래프 저장: {image_path.name}")

    return image_paths
