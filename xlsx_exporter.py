from pathlib import Path

def save_stage_xlsx(df, output_dir, file_name):

    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    file_path = output_dir / file_name

    df.to_excel(
        file_path,
        index=False,
        sheet_name="Data"
    )

    print(f"XLSX 저장 완료: {file_path}")
