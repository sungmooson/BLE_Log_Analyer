import pandas as pd

# dataframe 객체(행,열)
def load_csv(file_path):
    df = pd.read_csv(file_path)
    return df

