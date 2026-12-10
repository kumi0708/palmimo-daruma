"""PC WebカメラとPose Landmarkerの疎通を確認する。映像ファイルは保存しない。"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description="PC WebカメラのPose Landmarker疎通テスト")
    parser.add_argument("--device", type=int, default=0)
    parser.add_argument("--frames", type=int, default=30)
    parser.add_argument("--model", default="models/pose_landmarker_lite.task")
    args = parser.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

    import cv2

    from daruma.motion import MediaPipePoseDetector

    if not Path(args.model).is_file():
        print(f"モデルがありません: {args.model}")
        print("先に uv run python scripts/setup_pose_model.py を実行してください")
        return 2

    capture = cv2.VideoCapture(args.device)
    if not capture.isOpened():
        print(f"Webカメラを開けませんでした: device={args.device}")
        return 3

    detector = MediaPipePoseDetector(args.model, num_poses=4)
    detected_frames = 0
    total_poses = 0
    inference_times: list[float] = []
    try:
        for _ in range(max(1, args.frames)):
            ok, frame = capture.read()
            if not ok or frame is None:
                print("フレーム取得に失敗しました")
                continue
            observations = detector.detect(frame, int(time.monotonic() * 1000))
            detected_frames += 1
            total_poses += len(observations)
            inference_times.append(detector.last_inference_ms)
            print(f"frame={detected_frames:03d} poses={len(observations)} inference_ms={detector.last_inference_ms:.1f}")
    finally:
        detector.close()
        capture.release()

    if not inference_times:
        print("テスト失敗: 有効なフレームを取得できませんでした")
        return 4
    average_ms = sum(inference_times) / len(inference_times)
    print(f"完了: frames={detected_frames} total_poses={total_poses} average_inference_ms={average_ms:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
