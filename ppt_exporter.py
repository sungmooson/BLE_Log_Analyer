
from io import BytesIO
from math import ceil
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.util import Inches


# PPT 기본 설정
MAX_GRAPHS_PER_SLIDE = 11
SLIDE_WIDTH = 13.333
SLIDE_HEIGHT = 7.5

MARGIN = 0.30
GAP_X = 0.12
GAP_Y = 0.20


# 그래프 개수에 따른 행별 배치 개수 계산
def _row_counts(count):

    if count <= 2:
        return [count]

    return [ceil(count / 2), count // 2]


# 그래프 이미지 비율 통일 (원본 이미지 왜곡 방지)
def _image_with_padding(image_path, target_ratio):

    with Image.open(image_path) as src:

        rgba = src.convert("RGBA")
        src_w, src_h = rgba.size

        if src_w == 0 or src_h == 0:
            raise ValueError(
                f"이미지 크기가 올바르지 않습니다: {image_path}"
            )

        # 이미지 비율을 유지하면서 캔버스 크기 계산
        if src_w / src_h < target_ratio:
            canvas_w = ceil(src_h * target_ratio)
            canvas_h = src_h
        else:
            canvas_w = src_w
            canvas_h = ceil(src_w / target_ratio)

        # 흰색 배경 생성
        canvas = Image.new(
            "RGB",
            (canvas_w, canvas_h),
            "white"
        )

        white = Image.new(
            "RGB",
            (src_w, src_h),
            "white"
        )

        white.paste(
            rgba,
            mask=rgba.getchannel("A")
        )

        # 이미지를 중앙에 배치
        canvas.paste(
            white,
            (
                (canvas_w - src_w) // 2,
                (canvas_h - src_h) // 2
            )
        )

        # 메모리에 PNG 저장
        image_data = BytesIO()

        canvas.save(
            image_data,
            format="PNG"
        )

        image_data.seek(0)

        return image_data


# PPT 그래프 자동 배치
def export_graphs_to_ppt(
    image_paths,
    output_path="BLE_Result.pptx",
    graphs_per_slide=11
):

    # 1. 그래프 개수 매개변수 검사
    if (
        type(graphs_per_slide) is not int
        or not 1 <= graphs_per_slide <= MAX_GRAPHS_PER_SLIDE
    ):
        raise ValueError(
            "graphs_per_slide는 1~11 사이의 정수여야 합니다."
        )

    # 2. 이미지 경로 확인
    image_paths = [Path(path) for path in image_paths]

    if not image_paths:
        raise ValueError("PPT에 넣을 그래프 이미지가 없습니다.")

    for path in image_paths:

        if not path.is_file():
            raise FileNotFoundError(
                f"그래프 이미지가 없습니다: {path}"
            )

    # 3. 첫 번째 이미지의 가로세로 비율 확인
    with Image.open(image_paths[0]) as first_image:

        image_w, image_h = first_image.size

        if image_w <= 0 or image_h <= 0:
            raise ValueError(
                "첫 번째 이미지 크기가 올바르지 않습니다."
            )

        aspect_ratio = image_w / image_h

    # 4. PPT 생성 및 슬라이드 크기 설정
    prs = Presentation()

    prs.slide_width = Inches(SLIDE_WIDTH)
    prs.slide_height = Inches(SLIDE_HEIGHT)

    # 5. 모든 그래프에 적용할 공통 크기 계산
    template_rows = _row_counts(graphs_per_slide)

    max_cols = max(template_rows)
    row_total = len(template_rows)

    max_cell_w = (
        SLIDE_WIDTH
        - 2 * MARGIN
        - (max_cols - 1) * GAP_X
    ) / max_cols

    max_cell_h = (
        SLIDE_HEIGHT
        - 2 * MARGIN
        - (row_total - 1) * GAP_Y
    ) / row_total

    picture_w = min(
        max_cell_w,
        max_cell_h * aspect_ratio
    )

    picture_h = picture_w / aspect_ratio

    # 6. 그래프 개수에 따라 슬라이드 생성
    for offset in range(
        0,
        len(image_paths),
        graphs_per_slide
    ):

        batch = image_paths[
            offset:offset + graphs_per_slide
        ]

        # 빈 슬라이드 생성
        slide = prs.slides.add_slide(
            prs.slide_layouts[6]
        )

        # 현재 슬라이드의 행별 그래프 개수
        row_counts = _row_counts(len(batch))

        # 그래프 전체 영역의 세로 중앙 배치
        block_h = (
            len(row_counts) * picture_h
            + (len(row_counts) - 1) * GAP_Y
        )

        start_y = (SLIDE_HEIGHT - block_h) / 2

        image_index = 0

        # 7. 행별 그래프 배치
        for row, count_in_row in enumerate(row_counts):

            # 현재 행의 전체 가로 길이
            row_w = (
                count_in_row * picture_w
                + (count_in_row - 1) * GAP_X
            )

            # 현재 행의 가로 중앙 위치
            start_x = (SLIDE_WIDTH - row_w) / 2

            # 현재 행의 Y 위치
            y = start_y + row * (picture_h + GAP_Y)

            # 8. 해당 행에 그래프 삽입
            for col in range(count_in_row):

                x = start_x + col * (picture_w + GAP_X)

                # 이미지 크기 및 비율 통일
                image_data = _image_with_padding(
                    batch[image_index],
                    aspect_ratio
                )

                # PPT에 그래프 삽입
                slide.shapes.add_picture(
                    image_data,
                    Inches(x),
                    Inches(y),
                    width=Inches(picture_w),
                    height=Inches(picture_h)
                )

                image_index += 1

    # 9. PPT 파일 저장
    output_path = Path(output_path)

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    prs.save(output_path)

    return str(output_path)
