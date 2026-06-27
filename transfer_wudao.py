import json
import gzip
from tqdm import tqdm


def convert_to_json_gz(input_path, output_path):
    with open(input_path, 'r', encoding='utf-8') as f_in, \
            gzip.open(output_path, 'wt', encoding='utf-8') as f_out:

        for line in tqdm(f_in, desc="Converting"):
            line = line.strip()
            if not line:
                continue

            # 构建字典结构
            data_dict = {"text": line}

            # 写入 jsonl 格式（每行一个 JSON 对象）
            f_out.write(json.dumps(data_dict, ensure_ascii=False) + '\n')


if __name__ == "__main__":
    input_file = "/mnt/nfs_03_data/WuDao/high_data.txt"
    output_file = "/mnt/nfs_03_data/WuDao/high_data.json.gz"
    convert_to_json_gz(input_file, output_file)