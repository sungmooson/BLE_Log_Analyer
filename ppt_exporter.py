"""Export graph images into a widescreen PowerPoint with uniform image size.

* 1-11 graphs per slide (graphs_per_slide parameter).
* Up to two rows, with independent horizontal centering per row.
* The image size stays identical on all slides, including the final slide.
* Different original PNG aspect ratios are padded rather than stretched.

Install: python -m pip install python-pptx pillow
"""

from io import BytesIO
from math import ceil
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.util import Inches


MAX_GRAPHS_PER_SLIDE = 11
SLIDE_WIDTH = 13.333   # inches: 16:9 widescreen
SLIDE_HEIGHT = 7.5
MARGIN = 0.30
GAP_X = 0.12
GAP_Y = 0.20


def _row_counts(count):
    """Return row lengths: 9 -> [5, 4], 11 -> [6, 5], 2 -> [2]."""
    if count <= 2:
        return [count]
    return [ceil(count / 2), count // 2]


def _image_with_padding(image_path, target_ratio):
    """Return an in-memory PNG with uniform aspect ratio, without stretching."""
    with Image.open(image_path) as src:
        rgba = src.convert("RGBA")
        src_w, src_h = rgba.size
        if src_w == 0 or src_h == 0:
            raise ValueError(f"이미지 크기가 올바르지 않습니다: {image_path}")

        # Extend the canvas only, so every inserted picture has the same shape.
        if src_w / src_h < target_ratio:
            canvas_w, canvas_h = ceil(src_h * target_ratio), src_h
        else:
            canvas_w, canvas_h = src_w, ceil(src_w / target_ratio)

        canvas = Image.new("RGB", (canvas_w, canvas_h), "white")
        # Preserve transparency over white; helps when graphs have transparent BG.
        white = Image.new("RGB", (src_w, src_h), "white")
        white.paste(rgba, mask=rgba.getchannel("A"))
        canvas.paste(white, ((canvas_w - src_w) // 2, (canvas_h - src_h) // 2))

        image_data = BytesIO()
        canvas.save(image_data, format="PNG")
        image_data.seek(0)
        return image_data


def export_graphs_to_ppt(
    image_paths,
    output_path="BLE_Result.pptx",
    graphs_per_slide=11,
    per_slide_aspect=False,
):
    """Put graph PNGs into PPT, using a maximum of graphs_per_slide per slide.

    Args:
        image_paths: List of image paths in placement order.
        output_path: Destination PPTX file path.
        graphs_per_slide: Number of images per slide (1 through 11).
        per_slide_aspect: If True, size each slide using that slide's first image aspect.
            This allows 2D portrait slides and 3D landscape slides to share one PPT.

    Returns:
        str: Path of the saved PowerPoint file.
    """
    if type(graphs_per_slide) is not int or not 1 <= graphs_per_slide <= MAX_GRAPHS_PER_SLIDE:
        raise ValueError("graphs_per_slide는 1~11 사이의 정수여야 합니다.")

    image_paths = [Path(path) for path in image_paths]
    if not image_paths:
        raise ValueError("PPT에 넣을 그래프 이미지가 없습니다.")

    for path in image_paths:
        if not path.is_file():
            raise FileNotFoundError(f"그래프 이미지가 없습니다: {path}")

    # Use the first graph as the reference aspect ratio for every picture.
    with Image.open(image_paths[0]) as first_image:
        image_w, image_h = first_image.size
        if image_w <= 0 or image_h <= 0:
            raise ValueError("첫 번째 이미지 크기가 올바르지 않습니다.")
        aspect_ratio = image_w / image_h

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_WIDTH)
    prs.slide_height = Inches(SLIDE_HEIGHT)

    # Compute picture dimensions only once from the requested capacity.
    # Consequently, all pictures stay the SAME size even on the last slide.
    template_rows = _row_counts(graphs_per_slide)
    max_cols = max(template_rows)
    row_total = len(template_rows)

    max_cell_w = (SLIDE_WIDTH - 2 * MARGIN - (max_cols - 1) * GAP_X) / max_cols
    max_cell_h = (SLIDE_HEIGHT - 2 * MARGIN - (row_total - 1) * GAP_Y) / row_total
    picture_w = min(max_cell_w, max_cell_h * aspect_ratio)
    picture_h = picture_w / aspect_ratio

    for offset in range(0, len(image_paths), graphs_per_slide):
        batch = image_paths[offset:offset + graphs_per_slide]
        slide = prs.slides.add_slide(prs.slide_layouts[6])  # Blank slide
        row_counts = _row_counts(len(batch))

        # Optional: use independent image aspect on each slide.
        # Default remains the original uniform sizing behavior for compatibility.
        if per_slide_aspect:
            with Image.open(batch[0]) as first_slide_image:
                w, h = first_slide_image.size
                if not w or not h:
                    raise ValueError(f"잘못된 이미지 크기: {batch[0]}")
                slide_ratio = w / h
            slide_picture_w = min(max_cell_w, max_cell_h * slide_ratio)
            slide_picture_h = slide_picture_w / slide_ratio
        else:
            slide_ratio = aspect_ratio
            slide_picture_w = picture_w
            slide_picture_h = picture_h

        # Center the entire 1- or 2-row block vertically.
        block_h = len(row_counts) * slide_picture_h + (len(row_counts) - 1) * GAP_Y
        start_y = (SLIDE_HEIGHT - block_h) / 2

        image_index = 0
        for row, count_in_row in enumerate(row_counts):
            # Center each row separately, WITHOUT changing picture size.
            row_w = count_in_row * slide_picture_w + (count_in_row - 1) * GAP_X
            start_x = (SLIDE_WIDTH - row_w) / 2
            y = start_y + row * (slide_picture_h + GAP_Y)

            for col in range(count_in_row):
                x = start_x + col * (slide_picture_w + GAP_X)
                image_data = _image_with_padding(batch[image_index], slide_ratio)
                slide.shapes.add_picture(
                    image_data,
                    Inches(x),
                    Inches(y),
                    width=Inches(slide_picture_w),
                    height=Inches(slide_picture_h),
                )
                image_index += 1

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(output_path)
    return str(output_path)
