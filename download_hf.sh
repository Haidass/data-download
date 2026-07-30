# 过滤多个 --allow-patterns "data/zh/*" "data/en/*" "meta/*.json" \
# --allow-patterns "data/ultrafineweb_zh_l3/*" \


# 1. 手动导入export
export HF_ENDPOINT=https://hf-mirror.com
python download_hf.py \
--repo-id stepfun-ai/Step-3.5-Flash-SFT \
--repo-type dataset \
--local-dir /mnt/models/DATA_INIT/Step-3.5-Flash-SFT \
--max-retries 999 \
--delay-seconds 5




python download_hf.py \
--repo-id edugp/kenlm \
--repo-type model \
--local-dir /mnt/models/DATA_INIT/Step-3.5-Flash-SFT \
--max-retries 999 \
--delay-seconds 5
