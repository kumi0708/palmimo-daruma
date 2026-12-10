const $ = (id) => document.getElementById(id);
const bars = [...document.querySelectorAll('#bars span')];
let socket;

function render(state) {
  $('state-label').textContent = state.state;
  $('mode-badge').textContent = state.mode.toUpperCase();
  $('message').textContent = state.message;
  $('expression').textContent = (state.robot?.expression || 'idle').toUpperCase();
  $('direction').textContent = (state.robot?.body_direction || 'front').toUpperCase();
  $('neck').textContent = `${(state.robot?.neck_pitch || 0).toFixed(2)} / ${(state.robot?.neck_yaw || 0).toFixed(2)}`;
  const remaining = Math.max(0, Math.round(state.remaining_seconds || 0));
  $('timer').textContent = `${String(Math.floor(remaining / 60)).padStart(2, '0')}:${String(remaining % 60).padStart(2, '0')}`;
  $('camera-message').textContent = state.state === 'ERROR' ? state.message : `${state.players?.length || 0} tracked player(s)`;
  const players = state.players || [];
  $('players').innerHTML = players.length ? players.map((player) => {
    const status = player.status || 'UNKNOWN';
    return `<div class="player-row"><span class="player-id">${player.id.replace('PLAYER_', 'P')}</span><span class="player-status ${status.toLowerCase()}">${status}</span><span class="score">${(player.motion_score || 0).toFixed(3)}</span></div>`;
  }).join('') : '<p class="muted">プレイヤー未登録</p>';
  const scores = players.map((player) => Math.min(1, player.motion_score || 0));
  bars.forEach((bar, index) => { bar.style.height = `${8 + Math.round((scores[index % Math.max(scores.length, 1)] || 0) * 85)}%`; });
  $('robot-face').dataset.expression = state.robot?.expression || 'idle';
}

async function action(name) {
  if (name === 'settings') {
    const threshold = window.prompt('動作検出閾値 (0.001 - 1.0)', '0.03');
    if (threshold === null) return;
    await fetch('/api/settings', { method: 'PATCH', headers: {'content-type': 'application/json'}, body: JSON.stringify({motion_threshold: Number(threshold)}) });
    return;
  }
  await fetch(`/api/${name}`, {method: 'POST'});
}

document.querySelectorAll('[data-action]').forEach((button) => button.addEventListener('click', () => action(button.dataset.action)));

function connect() {
  socket = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`);
  socket.onopen = () => $('connection').textContent = 'WS CONNECTED';
  socket.onmessage = (event) => render(JSON.parse(event.data));
  socket.onclose = () => { $('connection').textContent = 'WS RETRYING'; setTimeout(connect, 1500); };
}
connect();
