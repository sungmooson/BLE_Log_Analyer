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

def plot_ble_rtk_compare(
    ble_df,
    rtk_df,
    ble_x_col,
    ble_y_col,
    title,
    save_path=None
):
    fig, ax = plt.subplots(figsize=(8, 9))

    # RTK 원본 기준 궤적
    ax.plot(
        rtk_df["rtk_x"],
        rtk_df["rtk_y"],
        "kx-",
        label="RTK Reference",
        linewidth=1.5,
        markersize=5,
        markeredgewidth=1.5
    )

    # BLE 좌표
    ax.plot(
        ble_df[ble_x_col],
        ble_df[ble_y_col],
        "bx--",
        label="BLE Position",
        linewidth=1,
        markersize=6
    )

    ax.set_xlabel("X (m)", fontsize=14)
    ax.set_ylabel("Y (m)", fontsize=14)
    ax.set_title(title, fontsize=14)

    ax.tick_params(axis="both", labelsize=12)

    # 축 범위
    ax.set_xlim(-6, 6)
    ax.set_ylim(-8, 8)

    # 축 눈금
    ax.set_xticks(np.arange(-6, 6, 1))
    ax.set_yticks(np.arange(-8, 8, 1))

    # 굵은 기준선
    ax.axvline(x=0, color="black", linewidth=1.5)
    ax.axhline(y=0, color="black", linewidth=1.5)

    # 격자
    ax.grid(True, alpha=0.3)

    # 비율 고정
    ax.set_aspect("equal", adjustable="box")

    ax.legend()

    fig.tight_layout()

    # 저장은 맨 마지막에
    if save_path is not None:
        fig.savefig(
            save_path,
            dpi=300,
            bbox_inches="tight"
        )

    plt.close(fig)