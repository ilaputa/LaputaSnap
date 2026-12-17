"""LaputaSnap 启动入口（源码运行与 PyInstaller 打包共用）。"""
import sys
import os

# 保证包路径
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.main import main

if __name__ == "__main__":
    main()
