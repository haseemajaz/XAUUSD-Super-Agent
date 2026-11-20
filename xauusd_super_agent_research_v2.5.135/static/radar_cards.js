/* Radar card presentation only. No research calculations, requests, timers or storage. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', () => {
    const list = document.getElementById('radar-list'), banner = document.getElementById('feed-banner');
    if (!list || !banner) return;
    const expanded = new Map();
    let focusedId = null;
    const fresh = () => typeof G === 'object' && window.XauLiveSafety?.isFresh(G?.state) === true;
    const field = (label, value) => {
      const cell = document.createElement('div'), dt = document.createElement('dt'), dd = document.createElement('dd');
      dt.textContent = label; dd.textContent = value; cell.append(dt, dd); return cell;
    };
    document.addEventListener('focusin', event => {
      const summary = event.target.closest?.('.radar-context-details > summary');
      focusedId = summary?.dataset.contextId || null;
    });
    document.addEventListener('pointerdown', event => {
      if (!event.target.closest?.('.radar-context-details > summary')) focusedId = null;
    }, true);
    window.addEventListener('blur', () => { focusedId = null; });
    function update() {
      const cards = [...list.querySelectorAll('.radar-card')], counts = new Map();
      for (const card of cards) {
        const id = card.dataset.radarId;
        if (id) counts.set(id, (counts.get(id) || 0) + 1);
      }
      const valid = new Set([...counts].filter(([, count]) => count === 1).map(([id]) => id));
      if (!fresh()) { expanded.clear(); focusedId = null; }
      for (const id of expanded.keys()) if (!valid.has(id)) expanded.delete(id);
      if (focusedId && !valid.has(focusedId)) focusedId = null;
      let restore = null;
      for (const card of cards) {
        if (card.dataset.radarCardEnhanced) continue;
        const grid = card.querySelector('.radar-grid'), title = card.querySelector('.radar-thesis'), rank = card.querySelector('.radar-score'), context = card.querySelector('.radar-context');
        const values = grid ? [...grid.querySelectorAll('.radar-v')].map(node => node.textContent) : [];
        if (!grid || !title || !rank || !context || values.length !== 6) continue;
        const heading = document.createElement('h4'); heading.className = 'radar-thesis'; heading.textContent = title.textContent;
        title.replaceWith(heading); card.querySelector('.radar-top').prepend(heading);
        const rawRank = rank.textContent, parts = rawRank.split(' · ');
        rank.textContent = parts.length === 2 ? 'Grade ' + parts[0] + ' · Score ' + parts[1] : 'Research ranking: ' + rawRank;
        const caveat = document.createElement('p'); caveat.className = 'radar-ranking-note'; caveat.textContent = 'Research rankings, not win probabilities or trade approval.'; card.querySelector('.radar-top').after(caveat);
        const levels = document.createElement('dl'); levels.className = 'radar-card-levels';
        const combined = values[3], separator = combined.indexOf(' · ');
        const rows = [ ['Entry zone · USD', values[1]], ['Trigger · USD', values[0]], ['Invalidation · USD', values[2]] ];
        if (separator >= 0) rows.push(['Target · USD', combined.slice(0, separator)], ['Risk / reward', combined.slice(separator + 3)]);
        else rows.push(['Target · USD / risk–reward', combined]);
        rows.push(['Distance · ATR', values[4].replace(/ ATR$/, '')], ['ETA estimate · candles', values[5].replace(/ candles$/, '')]);
        rows.forEach(([label, value]) => levels.append(field(label, value)));
        if (rows.some(([, value], index) => index > 0 && value.length > 20)) card.dataset.radarWide = 'true';
        grid.replaceWith(levels);
        const chips = [...context.querySelectorAll('.radar-chip')].map(node => node.textContent);
        if (chips.length === 8) {
          const details = document.createElement('details'), summary = document.createElement('summary'), dl = document.createElement('dl');
          details.className = 'radar-context-details'; summary.textContent = 'Research context · 8 fields'; dl.className = 'radar-context-fields';
          const labels = ['Timeframe / direction', 'Zone strength / touches', 'EMA 100', 'Tick volume', 'Breakout context', 'Multi-timeframe context', 'Session context', 'ATR regime / percentile'];
          const prefixes = [null, /^Level /, /^EMA100 /, /^Tick vol /, /^Breakout /, /^MTF /, null, /^ATR /];
          chips.forEach((value, i) => dl.append(field(labels[i], prefixes[i] ? value.replace(prefixes[i], '') : value)));
          const id = card.dataset.radarId, persistent = !!id && valid.has(id);
          if (persistent) summary.dataset.contextId = id;
          details.open = persistent && expanded.get(id) === true;
          details.append(summary, dl); context.replaceWith(details);
          details.addEventListener('toggle', () => {
            if (persistent && details.isConnected && fresh()) expanded.set(id, details.open);
          });
          if (persistent && focusedId === id) restore = summary;
        }
        card.dataset.radarCardEnhanced = 'true';
      }
      // Restore only a replaced, previously focused summary; never take focus from another control.
      if (restore && document.activeElement === document.body) restore.focus({preventScroll: true});
    }
    new MutationObserver(update).observe(list, {childList: true, subtree: true});
    new MutationObserver(update).observe(banner, {attributes: true, attributeFilter: ['data-state']});
    update();
  });
})();
