# Palmimo Daruma アーキテクチャ

## 方針

Palmimoの公式SDKは、モーション計算とI/Oを分離し、`Palmimo` Facadeをアプリケーションから使う設計です。本アプリも同じ考え方で、ゲームルールはデバイスAPIを直接呼びません。

```text
CameraProvider -> MediaPipePoseDetector -> PlayerTracker -> MotionDetector
                                                    -> GameManager
GameManager -> RobotInterface -> MockRobotAdapter / PalmimoRobotAdapter
GameManager <-> FastAPI + WebSocket <-> web/index.html
```

## 状態機械

`GameManager`が状態遷移を一元管理します。

```text
IDLE -> PLAYER_REGISTRATION -> READY -> TURN_BACK -> CHANTING
  -> TURN_FRONT -> CALIBRATION -> JUDGING -> ROUND_RESULT
  -> TURN_BACK / GAME_CLEAR / GAME_OVER / TIME_UP
```

`PAUSED`、`ERROR`、`EMERGENCY_STOP`も状態として保持し、各遷移を履歴へ記録します。時間計測は`time.monotonic()`を使います。

## 判定

Pose Landmarkerの33点から、肩・腰の平均を身体中心とし、基準胴体長で正規化した身体移動量と関節移動量を計算します。基準姿勢はCALIBRATIONで複数フレームの中央値から作り、JUDGING中は更新しません。低信頼度や見失いは`UNKNOWN`として扱います。

`PlayerTracker`は顔認証を使わず、バウンディングボックス中心とサイズの近傍でセッション内IDを維持します。

## 実機安全

`PalmimoRobotAdapter`はSDKの公開APIだけを使用します。公式SDKに正確な胴体角度指定がないため、180度旋回を仮定した座標制御はせず、`rotate_left` / `rotate_right` と`run(seconds=...)`を使い、時間をキャリブレーション対象にします。JUDGING中は旋回・首振りを終えてから校正するため、カメラ揺れ中の判定を避けます。

実機の接続・動作検証は未実施です。`--mode hardware`は明示的な許可を得てから使用してください。

## Web配布

`web/`はPythonプロジェクトに同梱する静的成果物です。PortalがNode.jsをインストールしたり、Viteを実行したりする必要はありません。HTTP APIとWebSocketはFastAPIで提供し、ブラウザからSTART、PAUSE、RESET、SETTINGS、EMERGENCY STOPを操作します。
