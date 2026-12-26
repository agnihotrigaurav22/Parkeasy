/* Draws a car park from above and drives cars in and out of it. */
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
if (!calm) document.documentElement.classList.add('motion');

const PAINT = ['#f1f3f2', '#b9c0c4', '#c23a2e', '#2f5d8a', '#4b5258', '#d9a521', '#4f7a5a', '#e4e0d6', '#7c2f3b'];

function carSvg(colour) {
  return `<svg viewBox="0 0 44 88" aria-hidden="true">
    <rect x="1" y="17" width="4" height="13" rx="2" fill="#111"/><rect x="39" y="17" width="4" height="13" rx="2" fill="#111"/>
    <rect x="1" y="60" width="4" height="13" rx="2" fill="#111"/><rect x="39" y="60" width="4" height="13" rx="2" fill="#111"/>
    <path d="M4 16Q5 3 22 2Q39 3 40 16V76Q39 86 22 86Q5 86 4 76Z" fill="${colour}"/>
    <path d="M8 30Q22 22 36 30L33 40H11Z" fill="#1c2329"/><path d="M11 68H33L35 75Q22 80 9 75Z" fill="#1c2329"/>
    <path d="M7 34L10 43V64L7 70Z M37 34L34 43V64L37 70Z" fill="#1c2329"/>
    <rect x="12" y="42" width="20" height="24" rx="4" fill="#fff" opacity=".16"/>
    <path d="M7 11Q9 6 14 5L13 9Q10 10 8 13Z M37 11Q35 6 30 5L31 9Q34 10 36 13Z" fill="#fff6c9"/>
    <rect x="7" y="81" width="8" height="3" rx="1" fill="#e3483b"/><rect x="29" y="81" width="8" height="3" rx="1" fill="#e3483b"/></svg>`;
}

class Lot {
  /** bays: [{id, number, taken, mine, driver, since}]; onPick makes free bays clickable. */
  constructor(root, bays, { onPick, tip } = {}) {
    Object.assign(this, { root, bays, onPick, tip });
    this.draw();
    let width = root.clientWidth;
    new ResizeObserver(() => {
      if (Math.abs(root.clientWidth - width) < 40) return;
      width = root.clientWidth; this.draw();
    }).observe(root);
  }

  draw() {
    const picked = this.picked, room = this.root.clientWidth - 40;
    const size = parseFloat(getComputedStyle(this.root).getPropertyValue('--bay')) || 58;
    const cols = Math.max(4, Math.min(Math.floor(room / size), Math.max(6, Math.ceil(this.bays.length / 2))));
    this.root.innerHTML = '';
    this.cells = new Map();
    for (let i = 0; i < this.bays.length; i += cols * 2) {
      const block = document.createElement('div'), lane = document.createElement('div');
      block.className = 'block'; lane.className = 'lane';
      block.style.setProperty('--cols', cols);
      const up = this.row(this.bays.slice(i, i + cols), 'up'), down = this.row(this.bays.slice(i + cols, i + cols * 2), 'down');
      block.append(up, lane); if (down.children.length) block.append(down);
      this.root.append(block);
    }
    if (picked) this.pick(picked);
  }

  row(bays, side) {
    const row = document.createElement('div');
    row.className = `row ${side}`;
    for (const bay of bays) {
      const free = !bay.taken, el = document.createElement(this.onPick && free ? 'button' : 'div');
      el.className = `bay${bay.mine ? ' mine' : ''}`;
      if (el.tagName === 'BUTTON') { el.type = 'button'; el.setAttribute('aria-label', `Bay ${bay.number}, free`); el.onclick = () => { this.pick(bay.number); this.onPick(bay, this); }; }
      el.innerHTML = `<i>${bay.number}</i>`;
      if (bay.taken) el.append(this.car(bay));
      if (this.tip && bay.taken) this.hover(el, bay);
      this.cells.set(bay.number, el); row.append(el);
    }
    return row;
  }

  car(bay) {
    const car = document.createElement('div');
    car.className = 'car';
    car.innerHTML = carSvg(bay.mine ? '#0a4bd1' : PAINT[(bay.number * 7 + (bay.shade || 0)) % PAINT.length]);
    return car;
  }

  hover(el, bay) {
    el.tabIndex = 0;
    const show = () => {
      this.hideTip();
      const t = this.bubble = document.createElement('div'), a = el.getBoundingClientRect(), b = this.root.getBoundingClientRect();
      t.className = 'tip'; t.textContent = this.tip(bay); this.root.append(t);
      const half = t.offsetWidth / 2 + 6, x = a.left - b.left + a.width / 2;
      t.style.left = `${Math.max(half, Math.min(b.width - half, x))}px`; t.style.top = `${Math.max(48, a.top - b.top + 14)}px`;
    };
    el.onpointerenter = el.onfocus = show; el.onpointerleave = el.onblur = () => this.hideTip();
  }
  hideTip() { this.bubble?.remove(); this.bubble = null; }

  pick(number) {
    this.picked = number;
    this.cells.forEach((el, n) => el.classList.toggle('picked', n === number));
  }

  /* Down the lane, then a turn into the bay. Reversed to leave. */
  path(el) {
    const lane = el.closest('.block').querySelector('.lane').getBoundingClientRect(), bay = el.getBoundingClientRect();
    const down = el.parentElement.classList.contains('down'), flip = down ? -1 : 1;
    const x = (bay.left + bay.width / 2 - lane.left + bay.height), y = (lane.top + lane.height / 2 - bay.top - bay.height / 2);
    const at = (dx, dy, turn) => `translate(${dx * flip}px, ${dy * flip}px) rotate(${turn}deg)`;
    const east = down ? -90 : 90;
    return [
      { transform: at(-x, y, east), offset: 0 },
      { transform: at(-bay.width * .9, y, east), offset: .62, easing: 'cubic-bezier(.4,0,.6,1)' },
      { transform: at(-bay.width * .12, y * .72, east * .45), offset: .78 },
      { transform: at(0, y * .4, 0), offset: .88, easing: 'ease-out' },
      { transform: at(0, 0, 0), offset: 1 },
    ];
  }

  async arrive(number, mine = false) {
    const bay = this.bays.find(b => b.number === number), el = this.cells.get(number);
    if (!el || bay.taken) return;
    Object.assign(bay, { taken: true, mine });
    el.classList.remove('picked'); el.classList.toggle('mine', mine); if (this.picked === number) this.picked = null;
    const car = this.car(bay); el.append(car);
    if (el.tagName === 'BUTTON') el.disabled = true;
    if (!calm) await car.animate(this.path(el), { duration: 1500, easing: 'ease-out' }).finished;
  }

  async leave(number) {
    const bay = this.bays.find(b => b.number === number), el = this.cells.get(number), car = el?.querySelector('.car');
    if (!car) return;
    el.classList.remove('mine');
    if (!calm) await car.animate(this.path(el), { duration: 1400, direction: 'reverse', easing: 'ease-in', fill: 'forwards' }).finished;
    car.remove(); Object.assign(bay, { taken: false, mine: false, shade: (bay.shade || 0) + 1 });
    if (el.tagName === 'BUTTON') el.disabled = false;
    else if (this.onPick) this.draw();
  }
}

/* Times are stored in UTC and shown in the reader's own time zone. */
document.querySelectorAll('time[datetime]').forEach(t => {
  const d = new Date(t.dateTime);
  if (!isNaN(d)) t.textContent = d.toLocaleString('en-IN', { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' });
});
document.querySelectorAll('form[data-ask]').forEach(f => f.addEventListener('submit', e => { if (!confirm(f.dataset.ask)) e.preventDefault(); }));
