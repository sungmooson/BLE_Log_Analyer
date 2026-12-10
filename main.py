from csv_loader import load_csv
from rssi_filter import filter_rssi
from rssi_group import group_rssi
from position_calculator import calculate_xy
from sliding_window import apply_sliding_window
from graph_plotter import plot_xy
from ppt_exporter import export_graphs_to_ppt
from pathlib import Path
from batch_processor import create_graphs_from_folders


def main():

     # 1. 경로 설정
     # __file__ : 현재 실행 중인 Python 소스 파일의 경로를 나타내는 변수
     # .resolve(): 경로를 절대경로로 변환하고 정리하는 메서드
     # .parent:  파일 경로에서 상위 폴더를 가져오는 속성
    base_dir = Path(__file__).resolve().parent

    root_dir = base_dir / "logs_2"
    output_dir = base_dir / "output_tag5"

    # 2. 좌표 폴더별 그래프 생성
    # image_paths = create_graphs_from_folders(
    #     root_dir=root_dir,
    #     output_dir=output_dir / "graphs",
    #     tag_id=2,
    #     rssi_min=-90,
    #     rssi_max=-30,
    #     window_size=3
    # )

    image_paths = create_graphs_from_folders(
        root_dir=root_dir,
        output_dir=output_dir / "graphs",
        tag_id=2,
        rssi_min=-65,
        rssi_max=-35,
        window_size=3
    )

    # 3. 생성된 그래프 개수 확인
    print("생성된 그래프 개수:", len(image_paths))

    if not image_paths:
        print("생성할 PPT 그래프가 없습니다.")
        return

    # 4. PPT 생성
    export_graphs_to_ppt(
        image_paths,
        output_path=str(output_dir / "BLE_Result.pptx"),
        graphs_per_slide=11
    )

    print("PPT 생성 완료")


if __name__ == "__main__":
    main()