from datasets import load_dataset

# 1. 正常加载（或指定临时缓存路径加载）
dataset = load_dataset("bookcorpus")

# 2. 将最终生成的数据集保存到你指定的本地目录
save_directory = "/mnt/models/DATA_INIT/processed_bookcorpus"
dataset.save_to_disk(save_directory)

# 3. 以后需要使用时，直接从本地加载，无需再次下载：
# from datasets import load_from_disk
# dataset = load_from_disk(save_directory)