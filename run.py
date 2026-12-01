import argparse

from src.app import serve


def main() -> None:
    parser = argparse.ArgumentParser(description="错题计划助手（MistakePlanner）")
    parser.add_argument("--port", type=int, default=8000, help="本地端口，默认 8000")
    parser.add_argument("--data", default="data/mistakes.json", help="首账号迁移用错题 JSON 路径")
    parser.add_argument("--planner-data", default="data/planner.json", help="首账号迁移用课表与计划 JSON 路径")
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("端口必须在 0 到 65535 之间")
    serve(args.port, args.data, args.planner_data)


if __name__ == "__main__":
    main()
