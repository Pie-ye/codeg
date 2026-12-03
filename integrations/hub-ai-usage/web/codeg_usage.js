(() => {
  const selector = 'div.h-8.shrink-0.border-t.justify-between';
  const fields = [
    ['Codex 5h', 'codex_5h_used_percent', 'codex_5h_reset_display'],
    ['Codex 週', 'codex_weekly_used_percent', 'codex_reset_display'],
    ['Grok', 'grok_weekly_used_percent', 'grok_reset_display'],
    ['DS', 'deepseek_cny', 'deepseek_status'],
    ['AG', 'antigravity_5h_used_percent', 'antigravity_5h_reset_display'],
  ];
  const chip = document.createElement('button');
  const details = document.createElement('span');
  const label = document.createElement('span');
  chip.type = 'button';
  chip.setAttribute('aria-label', 'AI usage');
  chip.setAttribute('aria-expanded', 'false');
  chip.style.cssText = 'position:absolute;left:50%;transform:translateX(-50%);font:inherit;color:inherit;white-space:nowrap;cursor:pointer';
  details.id = 'codeg-usage-details';
  details.popover = 'auto';
  details.style.cssText = 'position:fixed;inset:auto;margin:0;box-sizing:border-box;width:max-content;max-width:calc(100vw - 16px);max-height:50vh;overflow:auto;font:inherit;text-align:left;padding:6px 10px;background:Canvas;color:CanvasText;border:1px solid;border-radius:5px;white-space:pre-wrap;overflow-wrap:anywhere';
  chip.setAttribute('aria-controls', details.id);
  chip.append(label);
  document.body.append(details);
  function positionDetails() {
    const r = chip.getBoundingClientRect();
    const width = details.getBoundingClientRect().width;
    details.style.left = Math.max(8, Math.min(innerWidth - width - 8, r.left + (r.width - width) / 2)) + 'px';
    details.style.bottom = (innerHeight - r.top + 4) + 'px';
  }
  function expand(open) {
    if (open) {
      details.showPopover();
      positionDetails();
    } else details.hidePopover();
    chip.setAttribute('aria-expanded', String(open));
  }
  details.addEventListener('toggle', () => chip.setAttribute('aria-expanded', String(details.matches(':popover-open'))));
  chip.popoverTargetElement = details;
  chip.onclick = event => {
    event.preventDefault();
    expand(!details.matches(':popover-open'));
  };
  chip.onkeydown = e => { if (e.key === 'Escape') expand(false); };
  let bar, summary = 'AI usage', generation = 0;
  function layout() {
    if (!bar) return;
    const rect = bar.getBoundingClientRect(), mid = rect.left + rect.width / 2;
    let room = rect.width / 2;
    for (const sibling of bar.children) {
      if (sibling === chip) continue;
      const r = sibling.getBoundingClientRect();
      if (r.width) room = Math.min(room, Math.max(r.left - mid, mid - r.right));
    }
    chip.hidden = false;
    label.textContent = summary;
    if (chip.offsetWidth + 12 > room * 2) label.textContent = 'AI usage';
    chip.hidden = chip.offsetWidth + 12 > room * 2;
    if (chip.hidden) expand(false);
    else if (details.matches(':popover-open')) positionDetails();
  }
  async function refresh() {
    const n = ++generation, token = localStorage.getItem('codeg_token');
    if (!bar) return;
    try {
      if (!token) throw Error();
      const r = await fetch('/_codeg/usage', {headers: {Authorization: `Bearer ${token}`}, cache:'no-store',redirect:'error'});
      if (!r.ok) throw Error();
      const data = await r.json();
      if (n !== generation || token !== localStorage.getItem('codeg_token')) return;
      const rows = fields.map(([name, value, detail]) => {
        const v = data[value];
        return [name, Number.isFinite(v) ? (name === 'DS' ? v.toFixed(2)+'元' : Number(v.toFixed(1))+'%') : '—', data[detail] || '—'];
      });
      summary = rows.map(r => r.slice(0,2).join(' ')).join(' · ');
      details.textContent = rows.map(r => r.join('  ')).join('\n');
    } catch {
      if (n !== generation) return;
      summary = 'AI usage —'; details.textContent = '目前無法取得用量';
    }
    layout();
  }
  const size = new ResizeObserver(layout);
  function mount() {
    if (bar?.isConnected && chip.parentElement === bar) return;
    const next = document.querySelector(selector);
    if (!next && !bar) return;
    size.disconnect(); bar = next; generation++; expand(false);
    summary = 'AI usage'; details.textContent = '讀取中…';
    if (!bar) return;
    if (getComputedStyle(bar).position === 'static') bar.style.position = 'relative';
    bar.append(chip); size.observe(bar);
    for (const child of bar.children) if (child !== chip) size.observe(child);
    layout(); refresh();
  }
  new MutationObserver(mount).observe(document.body, {childList:true, subtree:true});
  mount(); setInterval(refresh, 60000);
  addEventListener('storage', e => { if (!e.key || e.key === 'codeg_token') refresh(); });
})();
