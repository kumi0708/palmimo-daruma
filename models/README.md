# Pose Landmarkerモデル

このディレクトリには、公式のMediaPipe Pose Landmarker Liteモデルを配置します。

```bash
uv run python scripts/setup_pose_model.py
```

取得先はGoogleが公開している次のURLです。

`https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task`

モデルはMediaPipe BlazePose GHUM 3DのLiteバリエーションです。MediaPipe公式のModel Cardでは、Apache License 2.0でライセンスされています。再配布する場合は、[THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)とApache 2.0の条件を維持してください。

モデル本体は大きいためGitには含めず、セットアップスクリプトで取得します。取得後、Hardware ModeまたはPC Webカメラ入力で`models/pose_landmarker_lite.task`が使われます。
