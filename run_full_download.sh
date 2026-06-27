#!/bin/bash
cd /mnt/models/CODE/data-download
LOG="wikihow_download_full.log"
python3 -u download_wikihow_v2.py --full > "$LOG" 2>&1
