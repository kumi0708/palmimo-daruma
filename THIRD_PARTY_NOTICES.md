# Third-party notices

## MediaPipe Pose Landmarker Lite

- Asset: `models/pose_landmarker_lite.task`
- Source: Google MediaPipe model storage
- Model family: MediaPipe BlazePose GHUM 3D Lite
- License: Apache License 2.0
- Download URL: <https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task>
- Model Card: <https://storage.googleapis.com/mediapipe-assets/Model%20Card%20BlazePose%20GHUM%203D.pdf>
- Documentation: <https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker>

The model is executed locally. The application does not send camera frames to a paid external AI API. MediaPipe may send product metrics according to its official privacy notice; deployment operators must review that notice and obtain any required user consent.

The model file is not committed to this repository. Run `uv run python scripts/setup_pose_model.py` to retrieve it from the official source and retain this notice when distributing it.

## Piper Plus / つくよみちゃん音声モデル

- Engine package: `piper-plus` (MIT)
- Model: `ja_JP-tsukuyomi-chan-medium`
- Source: <https://huggingface.co/ayousanz/piper-plus-tsukuyomi-chan>
- Runtime dependency: `piper-plus` with ONNX Runtime (CPU)
- Distribution: downloaded to the Palmimo SDK shared model cache; not committed to this repository
- Credit: Generated audio must include `Piper Plus:つくよみちゃん`
- Terms: Review the model repository's usage restrictions before distributing generated audio or deploying the application.
