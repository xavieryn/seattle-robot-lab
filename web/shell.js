// The panel: buttons, sliders, legends. Adapted from Elm Street Lab, common/shell.js,
// MIT, Copyright (c) 2026 John Pignato. See NOTICE.
import { get, put } from './state.js';
export const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
export const VIRIDIS = [[68, 1, 84], [59, 82, 139], [33, 145, 140], [94, 201, 98], [253, 231, 37]];
export const blend = (ramp, t) => { t = Math.max(0, Math.min(.9999, t)) * (ramp.length - 1); const i = t | 0; return ramp[i].map((a, k) => (a + (ramp[i + 1][k] - a) * (t - i)) / 255); };
const css = ramp => `linear-gradient(90deg, ${ramp.map(q => `rgb(${q})`)})`;

// state is the one object that holds every setting; change(key) is called after each change.
export function shell({ title, lead, state, change }) {
  const canvas = make('canvas'), aside = make('aside', { hidden: true }), card = make('div', { id: 'card' }), main = make('main', {}, canvas, card, aside);
  document.body.append(main); canvas.setAttribute('aria-label', 'One block of Queen Anne in 3D');
  const say = make('output'), trip = make('p', { id: 'trip', hidden: true }), note = make('p', { id: 'note', hidden: true }), legend = make('div', { className: 'legend' }), settings = make('div'), more = make('div'); say.setAttribute('aria-live', 'polite');
  const fold = make('button', { id: 'fold', textContent: 'Close', onclick: () => open(false) }), open = on => { aside.hidden = !on; };
  const less = make('button', { id: 'less', textContent: 'Hide', onclick() { less.textContent = card.classList.toggle('less') ? 'Show' : 'Hide'; } });
  card.append(less, make('h1', { textContent: title }), make('p', { textContent: lead }), say, trip, note, legend); aside.append(fold, make('h2', { textContent: 'Advanced' }), settings, more);
  const shows = {};
  const setting = (text, coming) => { const s = make('div', { className: 'setting' + (coming ? ' coming' : '') }, make('span', {}, text, ...(coming ? [make('em', { textContent: 'coming' })] : []))); settings.append(s); return s; };
  return {
    canvas, main, card, aside, say, trip, note, more, open,
    // Puts many values in place, then tells once which ones changed
    apply(changes) { for (const k in changes) put(state, k, changes[k]); this.show(); change(Object.keys(changes)); },
    show() { for (const k in shows) shows[k](); },
    commit: null, // set by the page: a change by the visitor, kept for undo
    // Buttons in a row, one pressed at a time. The text names the setting.
    choose(key, text, options, { coming = false } = {}) {
      const box = setting(text, coming), row = make('div', { className: 'row' }); row.setAttribute('role', 'group'); row.setAttribute('aria-label', text);
      const show = () => { for (const b of row.children) b.setAttribute('aria-pressed', b.dataset.v === String(get(state, key))); };
      shows[key] = show; const set = v => this.commit({ [key]: v });
      for (const [v, name] of options) { const b = make('button', { textContent: name, disabled: coming, onclick: () => set(v) }); b.dataset.v = v; row.append(b); }
      show(); box.append(row); return box;
    },
    slide(key, text, { min = 0, max = 1, step = .01, show = v => v }, { coming = false } = {}) {
      const box = setting(text, coming), b = make('b', { textContent: show(get(state, key)) }), i = make('input', { type: 'range', min, max, step, value: get(state, key), disabled: coming });
      i.setAttribute('aria-label', text); shows[key] = () => { i.value = get(state, key); b.textContent = show(get(state, key)); };
      i.oninput = () => { b.textContent = show(+i.value); }; i.onchange = () => this.commit({ [key]: +i.value }); // the block follows when it is let go
      box.firstChild.append(b); box.append(i); return box;
    },
    bar(ramp, left, right, note = '') { const k = make('div', { className: 'key' }); k.style.background = css(ramp); legend.replaceChildren(k, make('div', { className: 'ends' }, make('span', { textContent: left }), make('span', { textContent: right })), make('small', { textContent: note })); },
    dots(list, note = '') { const d = make('div', { className: 'dots' }); for (const [color, text] of list) { const i = make('i'); i.style.background = color; d.append(make('span', {}, i, text)); } legend.replaceChildren(d, make('small', { textContent: note })); },
    list(title, items, open) { const d = make('details', { open }, make('summary', { textContent: title }), make('ul', {}, ...items)); more.append(d); return d; },
  };
}
