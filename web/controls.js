// The bar at the bottom, the small map, the tools and the keys. They only set settings; main.js does the rest.
import { make } from './shell.js';
import { get } from './state.js';
import { PRESETS, decode, encode, history, paths, season } from './session.js';
import { daylight } from './sun.js';

const SPEEDS = [[1, 'Real time'], [24, 'Day in 1 h'], [72, 'Day in 20 min'], [1440, 'Day in 1 min']], CAMERAS = [['orbit', 'Above'], ['top', 'Top'], ['walk', 'Walk'], ['robot', "Robot's eye"], ['chase', 'Follow']];
const WEATHERS = [['clear', 'Clear'], ['overcast', 'Overcast'], ['rain', 'Rain'], ['fog', 'Fog'], ['snowfall', 'Snowfall'], ['changing', 'Changing']];
export const time = h => { const m = Math.round(h * 60) % 1440; return `${String(m / 60 | 0).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`; };
const KEYS = [['Space', 'stop or start the clock'], ['1 2 3 4', 'speed of the clock'], ['[ ]', 'an hour back or on'], ['C', 'next camera'], ['T', 'from the top'], ['R', 'view from above again'], ['W A S D, arrows', 'walk; drag to look'], ['B', 'place an obstacle'], ['X', 'take away'], ['Esc', 'put the tool down'], ['P', 'save a picture'], ['H', 'hide all controls'], ['Ctrl or Cmd Z', 'undo; with Shift, redo'], ['?', 'this list'], ['F', 'follow the robot; then W A S D or arrows drive it'], ['Later', 'N person, V car']];

export function controls({ ui, state, apply, act, photo, view, map, robot }) {
  const past = history(), fresh = []; let speed = state.clockSpeed || 72, tool = null, held = null;
  // A change by the visitor: kept for undo
  function commit(asked, held) {
    const changes = view.also(asked), before = held ?? Object.fromEntries(Object.keys(changes).map(k => [k, get(state, k)])); past.push(before, changes); apply(changes);
  }
  const button = (text, title, onclick, more = {}) => { const b = make('button', { textContent: text, title, onclick, ...more }); return b; };
  const pick = (name, options, now, set) => { const s = make('select', { title: name }, ...options.map(([value, textContent]) => make('option', { value, textContent }))); s.setAttribute('aria-label', name); s.onchange = () => { set(s.value); s.blur(); }; fresh.push(() => { s.value = now(); }); return s; };
  const row = (name, options, now, set) => { const d = make('div', { className: 'row' }); d.setAttribute('role', 'group'); d.setAttribute('aria-label', name); for (const [v, text] of options) d.append(button(text, name, () => set(v))); fresh.push(() => options.forEach(([v], k) => d.children[k].setAttribute('aria-pressed', String(v === now())))); return d; };

  // Time
  const play = button('', '', () => run()), clock = make('b', { id: 'clock' }), scrub = make('input', { type: 'range', min: 0, max: 23.99, step: 1 / 60, id: 'scrub' }); scrub.setAttribute('aria-label', 'Time of day');
  const run = () => { if (state.clockSpeed) speed = state.clockSpeed; apply({ clockSpeed: state.clockSpeed ? 0 : speed }); };
  const gesture = (input, key, live) => { // while dragging only what is cheap; one step for undo when it is let go
    input.oninput = () => { held ??= { [key]: get(state, key) }; live(+input.value); }; input.onchange = () => { commit({ [key]: +input.value }, held ?? undefined); held = null; input.blur(); };
  };
  gesture(scrub, 'hour', v => apply({ hour: v }));
  fresh.push(() => { play.textContent = state.clockSpeed ? 'Pause' : 'Play'; play.title = state.clockSpeed ? 'Stop the clock (Space)' : 'Start the clock (Space)'; });
  let day = ''; function tick() { clock.textContent = time(state.hour); if (document.activeElement !== scrub || !held) scrub.value = state.hour; if (day !== state.date) { day = state.date; const { rise, set } = daylight(day), at = h => `${(h / 24 * 100).toFixed(1)}%`; scrub.style.setProperty('--sky', `linear-gradient(90deg, #1b2440 ${at(rise - .8)}, #e9a66b ${at(rise)}, #8fc1ea ${at(rise + 1.5)}, #8fc1ea ${at(set - 1.5)}, #e9a66b ${at(set)}, #1b2440 ${at(set + .8)})`); scrub.title = `Sunrise ${time(rise)}, sunset ${time(set)}`; } }

  // Snow: the number follows the finger, the block when it is let go
  const depth = make('input', { type: 'range', min: 0, max: .1, step: .005 }), deep = make('b'), cm = v => `${(v * 100).toFixed(1)} cm`, alike = make('small'), snow = make('label', { id: 'snow', title: 'Snow depth' }, 'Snow ', deep, depth, alike); depth.setAttribute('aria-label', 'Snow depth');
  gesture(depth, 'snowDepth', v => { deep.textContent = cm(v); }); fresh.push(() => { snow.hidden = state.season !== 'winter'; depth.value = state.snowDepth; deep.textContent = cm(state.snowDepth); const most = ui.shallow?.() ?? 0; alike.textContent = state.snowDepth && state.snowDepth <= most + 1e-9 ? `same reach up to ${cm(most)}` : ''; });

  // Places
  const tools = { start: button('Start', 'Click the ground to set where the delivery starts', () => take('start')), goal: button('Goal', 'Click the ground to set where it goes', () => take('goal')), obstacle: button('Obstacle', 'Click the ground to put a box of half a metre (B)', () => take('obstacle')), erase: button('Erase', 'Click a mark to take it away (X)', () => take('erase')) };
  function take(name) { tool = tool === name ? null : name; for (const [k, b] of Object.entries(tools)) b.setAttribute('aria-pressed', String(k === tool)); document.body.classList.toggle('placing', !!tool); view.ghost(null); act(tool); }
  function place(p) { // true if a tool took the click
    if (!tool) return false; const { start, goal, obstacles } = state.placed;
    if (tool === 'start' || tool === 'goal') { const at = `placed.${tool}`; take(tool); commit({ [at]: p }); } else if (tool === 'obstacle') { if (obstacles.length < 50) commit({ 'placed.obstacles': [...obstacles, p] }); }
    else { const all = [['placed.start', start], ['placed.goal', goal], ...obstacles.map((o, k) => [k, o])].filter(q => q[1]).map(([k, q]) => [k, Math.hypot(q[0] - p[0], q[1] - p[1])]).sort((a, b) => a[1] - b[1])[0]; if (all?.[1] < 1.5) commit(typeof all[0] === 'number' ? { 'placed.obstacles': obstacles.filter((_, k) => k !== all[0]) } : { [all[0]]: null }); }
    return true;
  }

  const undo = button('Undo', 'Undo (Ctrl or Cmd Z)', () => { const c = past.undo(); if (c) apply(c); }), redo = button('Redo', 'Redo (Shift and Ctrl or Cmd Z)', () => { const c = past.redo(); if (c) apply(c); }), reset = button('Reset', 'All settings as at the start; undo brings them back', () => { const all = {}; for (const [k, v] of Object.entries(decode(encode(state)).changes)) all[k] = get(view.first, k); commit(all); });
  fresh.push(() => { undo.disabled = !past.can.undo; redo.disabled = !past.can.redo; });

  // On a phone the second line is one of three groups
  const TABS = [['weather', 'Weather'], ['view', 'View'], ['places', 'Delivery'], ['robot', 'Robot']], on = (tab, e) => { e.dataset.tab = tab; return e; }, tabs = make('div', { id: 'tabs', className: 'row' }, ...TABS.map(([k, text]) => button(text, `Show: ${text}`, () => open(k))));
  function open(k) { bar.dataset.open = k; TABS.forEach(([name], i) => tabs.children[i].setAttribute('aria-pressed', String(name === k))); }
  const bar = make('div', { id: 'bar' }, make('div', { className: 'line time' }, play, clock, scrub, pick('Speed of the clock', SPEEDS, () => String(state.clockSpeed || speed), v => { speed = +v; apply({ clockSpeed: speed }); })),
    tabs, make('div', { className: 'line' }, on('weather', row('Season', [['summer', 'Summer'], ['winter', 'Winter']], () => state.season, v => commit(season(v)))), on('weather', pick('Weather', WEATHERS, () => state.changingWeather ? 'changing' : state.weather, v => commit(v === 'changing' ? { changingWeather: true } : { weather: v, changingWeather: false }))), on('weather', snow),
      on('view', row('Camera', CAMERAS, () => state.camera, v => apply({ camera: v }))), on('places', make('div', { className: 'row' }, ...Object.values(tools))), on('robot', robot), on('places', make('div', { className: 'row' }, undo, redo, reset))));
  open('weather');

  // Top: scenes, link, picture, keys
  const help = make('div', { id: 'keys', hidden: true }, make('b', { textContent: 'Keys' }), make('table', {}, ...KEYS.map(([k, t]) => make('tr', {}, make('th', { textContent: k }), make('td', { textContent: t }))))), ask = () => { help.hidden = !help.hidden; };
  const scene = make('select', { title: 'Ready-made scenes', id: 'scenes' }, make('option', { value: '', textContent: 'Scenes' }), ...Object.keys(PRESETS).map(textContent => make('option', { textContent }))); scene.setAttribute('aria-label', 'Ready-made scenes'); scene.onchange = () => { if (scene.value) commit(PRESETS[scene.value]); scene.value = ''; scene.blur(); };
  const share = button('Share', 'Copy a link to this scene', async () => { history_(); try { await navigator.clipboard.writeText(location.href); share.textContent = 'Link copied'; } catch { share.textContent = 'Link is in the address bar'; } setTimeout(() => { share.textContent = 'Share'; }, 2000); });
  const history_ = () => window.history.replaceState(null, '', '#' + encode(state, view.now())); // the address holds the scene
  const top = make('div', { id: 'top' }, scene, share, button('Photo', 'Save a picture (P)', photo), button('?', 'Keys', ask), button('Advanced', 'All other settings', () => ui.open(ui.aside.hidden)));

  // Small map, seen from above, north up
  const small = make('canvas', { id: 'map', width: 160, height: 160, title: 'Click to go there' }); small.setAttribute('aria-label', 'Map of the block'); const pen = small.getContext('2d'), ground = map.picture;
  small.onclick = e => { const b = small.getBoundingClientRect(); view.jump(map.left + (e.clientX - b.left) / b.width * map.wide, map.back + (e.clientY - b.top) / b.height * map.wide); };
  function chart() {
    const to = ([x, z]) => [(x - map.left) / map.wide * 160, (z - map.back) / map.wide * 160], dot = (p, c, r = 4) => { pen.fillStyle = c; pen.beginPath(); pen.arc(...to(p), r, 0, 7); pen.fill(); pen.strokeStyle = '#fff'; pen.stroke(); };
    pen.putImageData(ground, 0, 0); for (const o of state.placed.obstacles) dot(o, '#555', 2.5); if (state.placed.start) dot(state.placed.start, '#1fa35b'); if (state.placed.goal) dot(state.placed.goal, '#1f6bff');
    const { at, turn } = view.where(), [x, y] = to(at); pen.fillStyle = '#ff2d6f'; pen.beginPath(); pen.moveTo(x, y); for (const a of [-.4, .4]) pen.lineTo(x - Math.sin(turn + a) * 16, y - Math.cos(turn + a) * 16); pen.fill();
  }

  // One list for keys; nothing happens while someone types or moves a slider with the keyboard
  const next = by => { commit({ hour: ((state.hour + by) % 24 + 24) % 24 }); }, actions = { Space: run, KeyC: () => apply({ camera: CAMERAS[(CAMERAS.findIndex(c => c[0] === state.camera) + 1) % CAMERAS.length][0] }), KeyT: () => apply({ camera: 'top' }), KeyF: () => apply({ camera: 'chase' }), KeyR: () => view.reset(), KeyP: photo, KeyH: () => document.body.classList.toggle('bare'), KeyB: () => take('obstacle'), KeyX: () => take('erase'), Escape: () => { help.hidden = true; if (tool) take(tool); }, BracketLeft: () => next(-1), BracketRight: () => next(1), Slash: ask, ...Object.fromEntries(SPEEDS.map(([v], k) => [`Digit${k + 1}`, () => { speed = v; apply({ clockSpeed: v }); }])) };
  addEventListener('keydown', e => {
    if (/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)) return; const mod = e.ctrlKey || e.metaKey;
    if (mod && e.code === 'KeyZ') { e.preventDefault(); (e.shiftKey ? redo : undo).click(); return; } if (mod || e.altKey || e.repeat && !e.code.startsWith('Bracket')) return;
    const f = e.key === '?' ? ask : e.code === 'Slash' ? null : actions[e.code]; if (!f || e.code === 'Space' && e.target.tagName === 'BUTTON') return; e.preventDefault(); f();
  });

  ui.main.append(bar, top, small, help); new ResizeObserver(() => ui.main.style.setProperty('--bar', `${bar.offsetHeight}px`)).observe(bar); // what stands on it moves with it
  ui.main.addEventListener('click', e => { if (e.detail && e.target.tagName === 'BUTTON') e.target.blur(); }); // after the mouse, Space is the clock again
  addEventListener('hashchange', e => { // a link pasted into an open page: one step for undo
    const { changes, refused, now } = decode(new URL(e.newURL).hash), all = {}; for (const k of paths(view.first)) { const v = changes[k] ?? get(view.first, k); if (JSON.stringify(v) !== JSON.stringify(get(state, k))) all[k] = v; }
    view.arrive(all, now, refused, () => { if (Object.keys(all).length) commit(all); });
  });
  let soon = 0; const sync = () => { for (const f of fresh) f(); tick(); clearTimeout(soon); soon = setTimeout(history_, 400); };
  return { commit, sync, tick, chart, place, get tool() { return tool; } };
}
