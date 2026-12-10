import matplotlib.pyplot as plt
import numpy as np

def plot_xy(position_df, tag_id=None, save_path="xy_plot.png", show=True, title=None, ref_point=None):


    #Tag 선택 가능
    if tag_id is not None:
        plot_df = position_df[position_df["tagId"] == tag_id].copy()
    else:
        plot_df = positon_df.copy()

    # 그래프 생성
    plt.figure(figsize=(4, 4))

    plt.scatter(
        plot_df["x"],
        plot_df["y"],
        marker="x",
        s=15,
        label="Original XY"
    )

    # 필터 적용 후 좌표
    plt.scatter(
        plot_df["x_filtered"],
        plot_df["y_filtered"],
        marker="o",
        s=15,
        label="Filtered XY"
    )

    # 기준 좌표 (Reference Point)
    if ref_point is not None:
        ref_x, ref_y = ref_point

        plt.scatter(
            ref_x,
            ref_y,
            marker="*",
            s=150,
            color="red",
            edgecolors="black",
            label="Reference Point",
            zorder=5
        )

    plt.title(title if title is not None else "XY Position Plot", fontsize=16)
    plt.xlabel("X")
    plt.ylabel("Y")

    # 범례 함수
    legend = plt.legend()

    for handle, text in zip(legend.legend_handles, legend.get_texts()):
        if text.get_text() == "Original XY" or text.get_text() == "Filtered XY":
            handle.set_sizes([100])

    # 축 함수
    plt.xlim(-6, 6) # X축 범위
    plt.ylim(-6, 5) # y축 범위


    # 축 눈금 
    plt.xticks(np.arange(-6, 6, 1))
    plt.yticks(np.arange(-6, 5, 1))

    # 굵은 선
    # X = 0 위치에 세로선
    plt.axvline(x=0, color="black", linewidth=1.5)
    # Y = 0 위치에 가로선
    plt.axhline(y=0, color="black", linewidth=1.5)

    plt.grid(True)

    # 파일 저장
   
    plt.savefig(save_path, dpi=200)

    # 화면 표시
    # plt.show()

    # plt.close()

