import { get, put } from './state.js';
// The panel: buttons, sliders, legends. Adapted from Elm Street Lab, common/shell.js,
// MIT, Copyright (c) 2026 John Pignato. See NOTICE.
export const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
export const VIRIDIS = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]];
export const blend = (ramp, t) => { t = Math.max(0, Math.min(.9999, t)) * (ramp.length - 1); const i = t | 0; return ramp[i].map((a, k) => (a + (ramp[i + 1][k] - a) * (t - i)) / 255); };
const css = ramp => `linear-gradient(90deg, ${ramp.map(q => `rgb(${q})`)})`;

// state is the one object that holds every setting; change(key) is called after each change.
export function shell({ title, lead, state, change }) {
  const canvas = make('canvas'), aside = make('aside'), main = make('main', {}, canvas, aside);
  document.body.append(main); canvas.setAttribute('aria-label', 'One block of Queen Anne in 3D');
  const say = make('output'), legend = make('div', { className: 'legend' }), settings = make('div'), more = make('div'); say.setAttribute('aria-live', 'polite');
  const fold = make('button', { id: 'fold', textContent: 'Less', onclick() { fold.textContent = aside.classList.toggle('small') ? 'More' : 'Less'; } });
  aside.append(fold, make('h1', { textContent: title }), make('p', { textContent: lead }), say, legend, settings, more);
  const setters = {};
  const setting = (text, coming) => { const s = make('div', { className: 'setting' + (coming ? ' coming' : '') }, make('span', {}, text, ...(coming ? [make('em', { textContent: 'coming' })] : []))); settings.append(s); return s; };
  return {
    canvas, main, aside, say, more, fold,
    set(key, value) { if (setters[key]) setters[key](value); else { put(state, key, value); change(key); } },
    // Buttons in a row, one pressed at a time. The text names the setting.
    choose(key, text, options, { coming = false } = {}) {
      const box = setting(text, coming), row = make('div', { className: 'row' }); row.setAttribute('role', 'group'); row.setAttribute('aria-label', text);
      const show = () => { for (const b of row.children) b.setAttribute('aria-pressed', b.dataset.v === String(get(state, key))); };
      setters[key] = v => { put(state, key, v); show(); change(key); };
      for (const [v, name] of options) { const b = make('button', { textContent: name, disabled: coming, onclick: () => setters[key](v) }); b.dataset.v = v; row.append(b); }
      show(); box.append(row); return box;
    },
    slide(key, text, { min = 0, max = 1, step = .01, show = v => v }, { coming = false } = {}) {
      const box = setting(text, coming), b = make('b', { textContent: show(get(state, key)) }), i = make('input', { type: 'range', min, max, step, value: get(state, key), disabled: coming });
      i.setAttribute('aria-label', text); setters[key] = v => { i.value = v; put(state, key, +v); b.textContent = show(+v); change(key); };
      i.oninput = () => setters[key](i.value); box.firstChild.append(b); box.append(i); return box;
    },
    bar(ramp, left, right, note = '') { const k = make('div', { className: 'key' }); k.style.background = css(ramp); legend.replaceChildren(k, make('div', { className: 'ends' }, make('span', { textContent: left }), make('span', { textContent: right })), make('small', { textContent: note })); },
    dots(list, note = '') { const d = make('div', { className: 'dots' }); for (const [color, text] of list) { const i = make('i'); i.style.background = color; d.append(make('span', {}, i, text)); } legend.replaceChildren(d, make('small', { textContent: note })); },
    list(title, items, open) { const d = make('details', { open }, make('summary', { textContent: title }), make('ul', {}, ...items)); more.append(d); return d; },
  };
}
