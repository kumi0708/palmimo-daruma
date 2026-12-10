import React, { useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import * as THREE from "three";
import "./styles.css";

type Player = {
  id: string; status: string; confidence: number; motion_score: number;
  body_motion_score: number; joint_motion_score: number; visible: boolean;
  bounding_box: { x: number; y: number; width: number; height: number };
  landmarks: { x: number; y: number; visibility: number }[];
};
type Snapshot = {
  state: string; mode: string; message: string; round_number: number;
  elapsed_seconds: number; remaining_seconds: number; active_player: string | null;
  players: Player[]; robot: { connected: boolean; expression: string; body_direction: string; neck_pitch: number; neck_yaw: number; motion: string; speaking: boolean };
  camera: { source: string; available: boolean; fps: number; inference_ms: number; pose_count: number; frame_width: number; frame_height: number };
  out_capture: { player_id: string | null; available: boolean; captured_at: number; source: string };
  history: { from: string; to: string; message: string; at: number }[];
};
const EMPTY: Snapshot = { state: "IDLE", mode: "simulator", message: "待機中", round_number: 0, elapsed_seconds: 0, remaining_seconds: 0, active_player: null, players: [], robot: { connected: false, expression: "idle", body_direction: "front", neck_pitch: 0, neck_yaw: 0, motion: "idle", speaking: false }, camera: { source: "synthetic", available: false, fps: 0, inference_ms: 0, pose_count: 0, frame_width: 0, frame_height: 0 }, out_capture: { player_id: null, available: false, captured_at: 0, source: "none" }, history: [] };
const timeline = ["READY", "TURN_BACK", "CHANTING", "TURN_FRONT", "CALIBRATION", "JUDGING", "ROUND_RESULT"];
const joints = [11, 12, 13, 14, 15, 16, 23, 24, 25, 26, 27, 28];

function api(path: string, method = "POST", body?: object) {
  return fetch(path, { method, headers: body ? { "Content-Type": "application/json" } : undefined, body: body ? JSON.stringify(body) : undefined });
}

function RobotPreview({ robot }: { robot: Snapshot["robot"] }) {
  const mount = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!mount.current) return;
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(28, 1.8, 0.1, 100);
    camera.position.set(0, 1.3, 4.8); camera.lookAt(0, 0.8, 0);
    const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    renderer.setPixelRatio(Math.min(devicePixelRatio, 2)); renderer.setSize(360, 200); mount.current.appendChild(renderer.domElement);
    scene.add(new THREE.AmbientLight(0x8ddcff, 2));
    const key = new THREE.DirectionalLight(0xffffff, 2); key.position.set(3, 4, 4); scene.add(key);
    const teal = new THREE.MeshStandardMaterial({ color: 0x18b6c9, metalness: .45, roughness: .26 });
    const dark = new THREE.MeshStandardMaterial({ color: 0x0b202b, metalness: .8, roughness: .2 });
    const body = new THREE.Mesh(new THREE.CylinderGeometry(.7, .62, .55, 6), teal); body.position.y = .68; scene.add(body);
    const head = new THREE.Mesh(new THREE.SphereGeometry(.5, 24, 16), dark); head.position.y = 1.35; scene.add(head);
    const face = new THREE.Mesh(new THREE.CircleGeometry(.27, 32), new THREE.MeshBasicMaterial({ color: robot.expression === "angry" ? 0xff5e4d : 0x7df4ff })); face.position.set(0, 1.35, .48); scene.add(face);
    for (let i = 0; i < 6; i++) { const leg = new THREE.Mesh(new THREE.CylinderGeometry(.055, .08, 1.0, 8), dark); const a = (i / 6) * Math.PI * 2; leg.position.set(Math.cos(a) * .68, .28, Math.sin(a) * .68); leg.rotation.z = Math.cos(a) * .48; leg.rotation.x = Math.sin(a) * .48; scene.add(leg); }
    let frame = 0; const animate = () => { frame = requestAnimationFrame(animate); body.rotation.y += (robot.body_direction === "back" ? -.01 : .01); head.rotation.y = robot.neck_yaw; renderer.render(scene, camera); }; animate();
    return () => { cancelAnimationFrame(frame); renderer.dispose(); mount.current?.removeChild(renderer.domElement); };
  }, [robot.expression, robot.body_direction, robot.neck_yaw]);
  return <div className="robot-stage" ref={mount} aria-label="3D Palmimo preview" />;
}

function CameraView({ snapshot }: { snapshot: Snapshot }) {
  const overlay = useRef<HTMLCanvasElement>(null);
  useEffect(() => {
    const canvas = overlay.current; if (!canvas) return; const ctx = canvas.getContext("2d"); if (!ctx) return;
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    snapshot.players.forEach((player) => {
      const b = player.bounding_box; const x = b.x * canvas.width, y = b.y * canvas.height, w = b.width * canvas.width, h = b.height * canvas.height;
      ctx.strokeStyle = player.status === "OUT" ? "#ff5e4d" : player.status === "MOVING" ? "#ffb347" : "#66f5ba"; ctx.lineWidth = 2; ctx.strokeRect(x, y, w, h);
      ctx.fillStyle = ctx.strokeStyle; ctx.font = "12px ui-monospace"; ctx.fillText(`${player.id} ${player.motion_score.toFixed(3)}`, x + 4, Math.max(14, y - 5));
      ctx.strokeStyle = "rgba(125,244,255,.75)"; ctx.lineWidth = 1;
      joints.forEach((index) => { const p = player.landmarks[index]; if (p && p.visibility >= .5) { ctx.beginPath(); ctx.arc(p.x * canvas.width, p.y * canvas.height, 2.5, 0, Math.PI * 2); ctx.stroke(); } });
    });
  }, [snapshot]);
  return <div className="camera-frame"><img src="/api/camera.jpg" onError={(event) => { event.currentTarget.style.opacity = "0"; }} /><div className="sim-camera">{snapshot.camera.available ? "LIVE CAMERA" : "SIMULATOR CAMERA"}</div><canvas ref={overlay} width={640} height={360} /></div>;
}

function App() {
  const [snapshot, setSnapshot] = useState(EMPTY); const [logs, setLogs] = useState<string[]>([]); const [scores, setScores] = useState<number[]>([]); const [settingsOpen, setSettingsOpen] = useState(false); const playerView = location.pathname === "/play";
  useEffect(() => { const ws = new WebSocket(`${location.protocol === "https:" ? "wss" : "ws"}://${location.host}/ws`); ws.onmessage = (event) => { const next = JSON.parse(event.data) as Snapshot; setSnapshot(next); setScores((old) => [...old.slice(-31), next.players[0]?.motion_score ?? 0]); setLogs(next.history.slice(-6).map((item) => `${item.to} · ${item.message}`)); }; return () => ws.close(); }, []);
  const maxScore = useMemo(() => Math.max(.05, ...scores), [scores]);
  const action = (path: string) => api(path).catch(() => undefined);
  return <main className={playerView ? "app player-mode" : "app"} data-state={snapshot.state}>
    <header className="topbar"><div><span className="eyebrow">INTERACTIVE ROBOT GAME / 06-LEG PLATFORM</span><h1>PALMIMO <em>DARUMA</em></h1></div><div className="system"><span className="dot" /> SYSTEM ONLINE <b>{snapshot.mode.toUpperCase()}</b></div></header>
    <section className="hero-grid"><div className="panel camera-panel"><div className="panel-head"><span>01 / LIVE CAMERA</span><span>{snapshot.camera.fps.toFixed(1)} FPS · {snapshot.camera.inference_ms.toFixed(1)} MS</span></div><CameraView snapshot={snapshot} /><div className="telemetry"><span>POSES <b>{snapshot.camera.pose_count}</b></span><span>RES <b>{snapshot.camera.frame_width || "—"}×{snapshot.camera.frame_height || "—"}</b></span><span>SOURCE <b>{snapshot.camera.source}</b></span></div></div><div className="panel robot-panel"><div className="panel-head"><span>02 / ROBOT STATUS</span><span className="signal">● CONNECTED</span></div><RobotPreview robot={snapshot.robot} /><div className="robot-readout"><span>EXPRESSION <b>{snapshot.robot.expression.toUpperCase()}</b></span><span>DIRECTION <b>{snapshot.robot.body_direction.toUpperCase()}</b></span><span>NECK <b>{snapshot.robot.neck_pitch.toFixed(2)} / {snapshot.robot.neck_yaw.toFixed(2)}</b></span></div><div className="out-capture"><div className="panel-head"><span>OUT CAPTURE / FACE SNAPSHOT</span><span>{snapshot.out_capture.available ? snapshot.out_capture.player_id : "NO DATA"}</span></div>{snapshot.out_capture.available ? <img src={`/api/out-capture.jpg?t=${snapshot.out_capture.captured_at}`} alt="アウト判定時の顔キャプチャ" /> : <div className="capture-empty">OUT判定時に顔領域を一時表示</div>}</div></div></section>
    <section className="panel state-panel"><div className="panel-head"><span>03 / GAME STATE</span><strong>ROUND {String(snapshot.round_number).padStart(2, "0")} · {Math.ceil(snapshot.remaining_seconds)} SEC</strong></div><div className="timeline">{timeline.map((state) => <div className={snapshot.state === state ? "active" : timeline.indexOf(snapshot.state) > timeline.indexOf(state) ? "passed" : ""} key={state}><i />{state.replace("_", " ")}</div>)}</div><div className="state-message">{snapshot.state} <span>— {snapshot.message}</span></div></section>
    {!playerView && <section className="lower-grid"><div className="panel players-panel"><div className="panel-head"><span>04 / PLAYER STATUS</span><span>TRACKING {snapshot.players.length}/4</span></div>{snapshot.players.length === 0 ? <div className="empty">PLAYER REGISTRATION AWAITING</div> : snapshot.players.map((player) => <div className="player-row" key={player.id}><b>{player.id}</b><span className={`status ${player.status.toLowerCase()}`}>{player.status}</span><div className="score"><i style={{ width: `${Math.min(100, player.motion_score / maxScore * 100)}%` }} /></div><code>{player.motion_score.toFixed(3)}</code><button onClick={() => action(`/api/players/${player.id}/goal`)}>GOAL</button></div>)}</div><div className="panel graph-panel"><div className="panel-head"><span>05 / MOTION SCORE</span><span>THRESHOLD {snapshot.players[0]?.motion_score ? "LIVE" : "—"}</span></div><div className="graph">{scores.map((score, index) => <i key={index} style={{ height: `${Math.max(3, score / maxScore * 100)}%` }} />)}</div><div className="axis"><span>0.000</span><span>REALTIME WINDOW</span><span>{maxScore.toFixed(3)}</span></div></div></section>}
    {!playerView && <section className="controlbar"><button className="primary" onClick={() => action("/api/start")}>START GAME</button><button className="quick" onClick={async () => { await api("/api/settings", "PATCH", { play_mode: "simple_solo", difficulty: "easy", game_time: 90, motion_threshold: 0.05, goal_mode: "manual" }); await action("/api/start"); }}>SIMPLE SOLO</button><button onClick={() => action(snapshot.state === "PAUSED" ? "/api/resume" : "/api/pause")}>{snapshot.state === "PAUSED" ? "RESUME" : "PAUSE"}</button><button onClick={() => action("/api/reset")}>RESET</button><button onClick={() => setSettingsOpen(!settingsOpen)}>SETTINGS</button><button className="danger" onClick={() => action("/api/emergency-stop")}>EMERGENCY STOP</button></section>}
    <footer><span>PALMIMO DARUMA / LOCAL PROCESSING</span><span>{playerView ? "PLAYER VIEW · /play" : "OPERATOR CONSOLE · /"}</span></footer>
    {settingsOpen && <SettingsPanel onClose={() => setSettingsOpen(false)} />}
  </main>;
}

function SettingsPanel({ onClose }: { onClose: () => void }) { const [threshold, setThreshold] = useState("0.03"); const [difficulty, setDifficulty] = useState("normal"); const [playMode, setPlayMode] = useState("solo"); const [gameTime, setGameTime] = useState("60"); const [volume, setVolume] = useState("70"); const [goalMode, setGoalMode] = useState("manual"); const save = () => api("/api/settings", "PATCH", { motion_threshold: Number(threshold), difficulty, play_mode: playMode, game_time: Number(gameTime), volume: Number(volume), goal_mode: goalMode }).then(onClose).catch(() => undefined); return <div className="settings"><div className="settings-card"><div className="panel-head"><span>SETTINGS / NEXT ROUND</span><button onClick={onClose}>×</button></div><label>DIFFICULTY<select value={difficulty} onChange={(event) => setDifficulty(event.target.value)}><option value="easy">EASY</option><option value="normal">NORMAL</option><option value="hard">HARD</option><option value="oni">ONI</option></select></label><label>PLAY MODE<select value={playMode} onChange={(event) => setPlayMode(event.target.value)}><option value="simple_solo">SIMPLE SOLO (1P)</option><option value="solo">SOLO</option><option value="multiplayer">MULTIPLAYER</option><option value="survival">SURVIVAL</option><option value="time_attack">TIME ATTACK</option><option value="practice">PRACTICE</option></select></label><label>MOTION THRESHOLD<input value={threshold} onChange={(event) => setThreshold(event.target.value)} type="number" min=".001" max="1" step=".001" /></label><label>GAME TIME (SEC)<input value={gameTime} onChange={(event) => setGameTime(event.target.value)} type="number" min="10" max="600" /></label><label>VOLUME<input value={volume} onChange={(event) => setVolume(event.target.value)} type="number" min="0" max="100" /></label><label>GOAL MODE<select value={goalMode} onChange={(event) => setGoalMode(event.target.value)}><option value="manual">MANUAL</option><option value="image_line">IMAGE LINE</option><option value="external_camera">EXTERNAL CAMERA</option></select></label><button className="primary" onClick={save}>APPLY NEXT ROUND</button></div></div>; }

createRoot(document.getElementById("root")!).render(<React.StrictMode><App /></React.StrictMode>);
