"""公式MediaPipe Pose Landmarkerモデルをローカルへ取得する。"""

from __future__ import annotations

import argparse
import hashlib
import sys
import urllib.request
from pathlib import Path


MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/pose_landmarker/"
    "pose_landmarker_lite/float16/1/pose_landmarker_lite.task"
)


def download(output: Path, url: str = MODEL_URL) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(output.suffix + ".part")
    print(f"Downloading {url}")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, temporary.open("wb") as stream:
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    temporary.replace(output)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"Saved: {output}")
    print(f"SHA-256: {digest}")


def main() -> int:
    parser = argparse.ArgumentParser(description="公式Pose Landmarker Liteモデルを取得します")
    parser.add_argument("--output", type=Path, default=Path("models/pose_landmarker_lite.task"))
    parser.add_argument("--url", default=MODEL_URL)
    args = parser.parse_args()
    try:
        download(args.output, args.url)
    except Exception as exc:
        print(f"モデル取得に失敗しました: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
