"""智训 · 一键启动.

用法：
    python serve.py            # 默认 http://127.0.0.1:8777
    python serve.py --port 9000
    python serve.py --reset    # 重置演示数据（42 名学生）
"""

from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app import seed, store  # noqa: E402
from app.main import create_app  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="智训原型服务")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8777)
    parser.add_argument("--reset", action="store_true", help="重置演示数据")
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()

    store.load()
    if args.reset or not store.all_sessions():
        store.reset(seed.seed)
        print("[智训] 演示数据已就绪：%d 名学生" % len(store.all_sessions()))

    app = create_app()
    print("[智训] 学生工作台   http://%s:%d/student.html" % (args.host, args.port))
    print("[智训] 教师决策台   http://%s:%d/teacher.html" % (args.host, args.port))
    print("[智训] 跨系统导轨   http://%s:%d/student.html?student=demo&task=py-avg-01" % (args.host, args.port))
    app.run(host=args.host, port=args.port, debug=args.debug, threaded=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
