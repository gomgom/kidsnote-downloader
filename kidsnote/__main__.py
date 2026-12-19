"""실행: python -m kidsnote  (시작.bat 이 이것을 부릅니다)

    python -m kidsnote                화면 열기
    python -m kidsnote --demo         가짜 사진으로 화면 둘러보기 (키즈노트 로그인 없이)
    python -m kidsnote --no-browser   브라우저를 자동으로 열지 않음
"""

from __future__ import annotations

import argparse
import os
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="kidsnote", description="키즈노트 다운로더")
    ap.add_argument("--demo", action="store_true", help="가짜 사진으로 화면 둘러보기")
    ap.add_argument("--no-browser", action="store_true", help="브라우저를 열지 않음")
    ap.add_argument("--port", type=int, default=0, help="포트 (기본: 8765부터 빈 것)")
    ap.add_argument("--data", help="데이터 폴더 (기본: 앱 폴더 안 data)")
    args = ap.parse_args(argv)

    if sys.platform == "win32":
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    if args.demo:
        from .demo import prepare_demo

        os.environ["KIDSNOTE_DATA"] = str(prepare_demo(args.data))
        os.environ["KIDSNOTE_DEMO"] = "1"
    elif args.data:
        os.environ["KIDSNOTE_DATA"] = args.data

    from .web.server import App, already_running

    url = already_running()
    if url:
        print("이미 켜져 있어서 그 화면을 다시 열게요.")
        if not args.no_browser:
            from .web.window import open_window

            open_window(url, attach=False)
        return 0
    App(port=args.port).serve(open_browser=not args.no_browser)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
