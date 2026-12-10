# Palmimo Daruma

Palmimoが鬼になり、カメラでプレイヤーの姿勢変化を検出する「だるまさんがころんだ」です。公式`palmimo-app-template`の起動方式を維持し、Palmimo Portalからインストール・起動・更新できます。

## 構成

- `palmimo.toml`: Portal用の公式App Manifest。`motor_display`、`camera`、`audio`を宣言し、ゲーム設定をPortalのフォームから変更できます。
- `main.py`: Portalが`uv run python main.py ...`で起動するエントリーポイント。FastAPIのWeb管理画面を起動します。
- `daruma/`: ゲーム状態機械、MediaPipe姿勢判定、Player Tracker、Palmimo SDK Adapter、Web API。
- `web/`: Node.jsなしで配布できるブラウザ管理画面の成果物。Portalインストール時にフロントエンドのビルドは不要です。
- `pyproject.toml` / `uv.lock` / `.python-version`: Python 3.13とuvによる依存固定。

ゲームロジックはロボット操作とカメラ取得から分離しています。Simulator Modeは`MockRobotAdapter`とシミュレーター姿勢ソースを使い、Hardware Modeは`PalmimoRobotAdapter`を通じて公式SDKへ接続します。

## 開発環境

必要なものはPython 3.13、[uv](https://docs.astral.sh/uv/)、gitです。依存のインストールは必ずuvで行います。

```bash
uv sync
```

`mediapipe`のPose Landmarkerモデル（`.task`）はサイズと配布条件を考慮してリポジトリに同梱していません。Hardware Modeで骨格判定を有効にする場合は、公式の`pose_landmarker_lite.task`を`models/pose_landmarker_lite.task`に配置してください。モデルがない状態でもアプリ自体とSimulator Modeは起動します。

## Simulator Mode

実機へ接続せず、ゲーム進行・状態遷移・動作スコア・WebSocket配信を確認できます。

```bash
uv run python main.py --mode simulator --play-mode solo --no-web --game-time 10
```

ブラウザ画面を使う場合は次のコマンドを実行し、`http://localhost:8000/`を開きます。ゲームは画面のSTARTボタンから開始します。

```bash
uv run python main.py --mode simulator --play-mode solo
```

ブラウザ管理画面には次を表示します。

- ゲーム状態（`IDLE`、`TURN_BACK`、`CHANTING`、`JUDGING`など）と遷移履歴
- Simulator／Hardwareモード、Palmimoの表情、方向、首のPitch/Yaw
- プレイヤーごとの`SAFE`、`MOVING`、`OUT`、`GOAL`、`UNKNOWN`
- 動作スコア、残り時間、START / PAUSE / RESET / SETTINGS / EMERGENCY STOP

## Hardware Mode

実機で検証するときだけ、明示的にHardware Modeを選択してください。今回の開発・検証では実機へ接続していません。

```bash
uv run python main.py \
  --mode hardware \
  --play-mode multiplayer \
  --player-count 2 \
  --pose-model models/pose_landmarker_lite.task
```

Hardware Adapterが使うのは公式SDKの公開APIだけです。

- `Palmimo.connect()` / `disconnect()`
- `rotate_left()` / `rotate_right()` と`run(seconds=...)`
- `look(pitch=..., yaw=...)`
- `set_expression(...)`
- `say(...)`
- `stop()`
- `camera.read()`

SDKに正確な胴体角度指定APIが存在することは前提にせず、旋回時間をAdapter内で調整します。初回のモーション検証は公式の安全手順に従い、ロボットを浮かせた状態で行ってください。

## ゲーム判定

MediaPipe Pose Landmarkerの33点ランドマークを使い、次の値を基準姿勢から計算します。

```text
body_motion  = 身体中心の移動量 / 基準胴体長
joint_motion = 身体中心基準の関節移動量 / 基準胴体長
motion_score = body_motion * 0.6 + joint_motion * 0.4
```

JUDGING開始前に複数フレームを校正し、JUDGING中は基準姿勢を更新しません。ランドマーク信頼度が低い場合や人物を見失った場合は`UNKNOWN`とし、単独ではアウトにしません。動作継続時間を満たした場合だけ`OUT`にします。

Player IDは顔認証やフレーム配列順ではなく、バウンディングボックス中心とサイズの近傍追跡で`PLAYER_01`から割り当てます。

## Portalからの利用

公式テンプレートと同じ手順で、GitHub URLからインストールしてください。

1. `palmimo.toml`がリポジトリ直下にあることを確認する。
2. Portalの「アプリを追加」からGitHub URLとブランチを指定する。
3. パラメータを保存し、ブラウザ管理画面を開く。
4. 更新時はGitHubへ`uv.lock`を含むコミットをpushし、Portalの「更新を確認」→「更新」を実行する。

テンプレートの仕様どおり、`uv.lock`はGit管理対象、`.venv/`はGit管理対象外です。Node.js、npm、Viteの実行はPortalインストール時に必要ありません。

## 参照した公式資料

- [Palmimo公式サイト](https://jizai.ai/services/palmimo/)
- [Palmimo DevKitドキュメント](https://docs.palmimo.dev/)
- [Python API Reference](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/api-reference.md)
- [Motion Reference](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/motions.md)
- [Controlling Motions](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/guides/controlling-motions.md)
- [System Architecture](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/explanation/architecture.md)
- [MediaPipe Pose Landmarker](https://ai.google.dev/edge/mediapipe/solutions/vision/pose_landmarker)
- [Palmimo App Manifest](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/app-manifest.md)
