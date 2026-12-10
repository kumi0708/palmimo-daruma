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

### SIMPLE SOLOをすぐ遊ぶ

一人で試す場合は、次のコマンドでSimulatorを起動します。

```powershell
uv run python main.py --mode simulator --play-mode simple_solo --difficulty easy --camera-input webcam
```

ブラウザで`http://localhost:8000/`を開き、`SIMPLE SOLO`を押してください。プレイヤー登録後、Palmimoが後ろを向いて詠唱し、振り返って静止判定を行います。安全にゴールした場合は、管理画面のプレイヤー行にある`GOAL`を押すと`GAME_CLEAR`になります。動作判定だけを確認する場合は、身体を動かして`OUT`判定を発生させます。

Webカメラを使わず画面とゲーム状態だけを確認する場合は、`--camera-input synthetic`に変更できます。Simulatorではロボットの動作・表情・発声文を再現し、発声文はログへ出力します。Piper音声の生成確認は、後述の「Piper音声」手順を使用してください。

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

## 姿勢モデルとWebカメラ

モデル取得用スクリプトを用意しています。モデルはサイズとライセンスの都合でGitへ同梱せず、`models/*.task`もGit管理対象外です。

```bash
uv run python scripts/setup_pose_model.py
```

このスクリプトはGoogleの公式MediaPipe Pose Landmarker LiteモデルをHTTPSで取得し、SHA-256を表示します。モデルはApache License 2.0です。出典とライセンスは[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)に記載しています。姿勢推定はローカルで実行し、外部の有料AI APIは使用しません。

Simulator Modeの初期値は実機不要のSynthetic入力です。PCのWebカメラを使う場合は、モデルを配置したうえで次のように起動します。

```bash
uv run python main.py --mode simulator --camera-input webcam --camera-device 0 --play-mode multiplayer --player-count 2
```

モデル未配置、カメラ未接続の場合もアプリは起動しますが、人物状態は`UNKNOWN`になります。実機接続テストはまだ実施していません。

## フロントエンド

`frontend/`にReact + TypeScript + Vite + Three.jsのソースを配置しています。開発者がUIを変更するときだけNode.jsでビルドし、生成物を`web/`へ出力します。

```bash
cd frontend
npm install
npm run build
```

Portalは`web/`に生成済みのHTML/CSS/JavaScriptだけをFastAPIから配信するため、インストール時にNode.jsは必要ありません。`/`はオペレーター用コンソール、`/play`は観客向け画面です。カメラフレーム、骨格オーバーレイ、3D Palmimo、Motion Score、状態履歴、操作パネル、設定ダイアログを含みます。

## ゲームモードとゴール

Portalの設定で`SIMPLE_SOLO`、`SOLO`、`MULTIPLAYER`、`SURVIVAL`、`TIME_ATTACK`、`PRACTICE`を選択できます。`SIMPLE_SOLO`はプレイヤー1人・EASY相当です。管理画面の`SIMPLE SOLO`ボタンからも、1人用の設定を適用してすぐ開始できます。`PRACTICE`は動作を可視化しますがアウトにはしません。

ゴール判定の初期値は安全な`MANUAL`です。`IMAGE_LINE`は固定カメラ画像上の正規化X座標を使う候補判定、`EXTERNAL_CAMERA`は将来の固定カメラ連携用設定です。単眼カメラから実距離は推定しません。

設定変更は次のラウンドから適用されます。ゲーム状態、Player ID、動作スコア、カメラFPS、MediaPipe推論時間はWebSocketで更新します。

## 現在の検証状況

Simulator Modeを開発の基準環境としています。実機の接続、モーター駆動、Palmimo内蔵カメラによる検証はまだ行っていません。

自動テストはリポジトリ内の`.venv`で実行します。

```bash
uv run pytest -q
```

現在のテスト内容は次のとおりです。

- 動作スコアの基準姿勢・信頼度判定
- 複数プレイヤーの安定ID追跡
- Portal Manifestの必須デバイス・設定項目
- Hardware Modeを使わないSimulatorゲームの終端遷移

Simulatorの起動確認は次のコマンドで行えます。

```bash
uv run python main.py --mode simulator --play-mode practice --difficulty easy --game-time 10 --no-web
```

PC Webカメラの疎通だけを確認する場合は、映像を保存せずに次のコマンドを実行します。`device 0`は必要に応じて変更してください。

```bash
uv run python scripts/test_webcam.py --device 0 --frames 30
```

このテストでは、カメラからのフレーム取得、人物検出数、MediaPipeの推論時間を確認します。

ブラウザ画面とWebSocketを確認する場合は、別のターミナルで次を実行します。

```bash
uv run python main.py --mode simulator --play-mode multiplayer --player-count 2
```

その後、`http://localhost:8000/`を開いて操作コンソールを表示します。観客向け画面は`http://localhost:8000/play`です。

## Portal Manifestの設定

`palmimo.toml`では次のデバイスを宣言しています。

- `motor_display`
- `camera`
- `audio`

Portalから変更できる主な項目は、Simulator / Hardware、プレイモード、難易度、プレイヤー数、ゲーム時間、動作検出閾値、音量、カメラ入力、ゴール判定方式です。Portalが実行するPython依存は`pyproject.toml`とGit管理された`uv.lock`から解決されます。

## OUT時の顔キャプチャ

カメラ映像が利用できるSimulator Mode（PC Webカメラ）またはHardware Modeでプレイヤーが`OUT`になると、判定時のフレームから顔付近を切り出してメモリ上に一時保持します。管理画面の`OUT CAPTURE / FACE SNAPSHOT`に表示され、次の`RESET`で破棄されます。画像はディスクへ保存せず、外部サービスにも送信しません。

Palmimoの円形ディスプレイについては、公式SDKの公開APIが表情（expression）の制御を提供しており、任意のカメラ画像を表示するAPIは確認できないため、顔写真を実機ディスプレイへ送る処理は実装していません。OUT時の実機表示は従来どおり`ANGRY`表情です。任意画像表示を追加する場合は、公式SDKに対応APIが追加された後にAdapter経由で実装してください。

顔キャプチャの確認手順：

1. `uv run python scripts/setup_pose_model.py`でPose Landmarkerモデルを用意します。
2. `uv run python main.py --mode simulator --camera-input webcam --camera-device 0`を起動します。
3. `http://localhost:8000/`でSTARTし、JUDGING中に身体を動かしてOUT判定を発生させます。
4. 管理画面右側の`OUT CAPTURE / FACE SNAPSHOT`を確認します。

この機能は公式Palmimo APIの範囲に合わせています。参照：[Palmimo Python API Reference](https://github.com/Jizai-inc/palmimo-devkit/blob/main/doc/reference/api-reference.md)

## Piper音声

Palmimo SDKの音声機能が使用する`piper-plus[cpu]`をプロジェクト依存へ追加しています。日本語の標準モデルはリポジトリへ同梱せず、Palmimo SDK共有キャッシュへ配置します。

```powershell
$voiceDir = "$env:USERPROFILE\.cache\palmimo\models\piper\ja_JP-tsukuyomi-chan-medium"
New-Item -ItemType Directory -Force $voiceDir | Out-Null
uv run python -m piper_plus --download-model ja_JP-tsukuyomi-chan-medium --data-dir $voiceDir --download-dir $voiceDir
```

Simulator Modeではゲーム内の発声テキストをログで確認できます。Piper自体の日本語音声生成をPCで確認する場合は、次のコマンドを使用します。

```powershell
uv run python -m piper_plus -m "$voiceDir\tsukuyomi-chan-6lang-fp16.onnx" -f "$env:TEMP\palmimo-daruma-test.wav" -- "だるまさんがころんだ"
```

このモデルは利用時に`Piper Plus:つくよみちゃん`のクレジット表記が必要です。モデルは自動取得・キャッシュされますが、リポジトリにはコミットしません。利用条件はモデル配布元を確認してください。
