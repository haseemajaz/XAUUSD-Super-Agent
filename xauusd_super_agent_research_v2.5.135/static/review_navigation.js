/* Presentation-only review shortcuts. No automatic scrolling, requests or data writes. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', () => {
    const detail = document.getElementById('btcard');
    const banner = document.getElementById('feed-banner');
    const signalStatus = document.getElementById('signal-review-selection');
    const historyStatus = document.getElementById('history-review-selection');
    const activeStatus = document.getElementById('active-review-selection');
    const historyTab = document.getElementById('overview-tab-alerts');
    const targets = {
      detail: document.getElementById('signal-detail-heading'),
      signals: document.getElementById('signal-list-heading'),
      history: document.getElementById('session-history-heading')
    };
    if (!detail || !banner || !signalStatus || !historyStatus || !Object.values(targets).every(Boolean)) return;

    const links = [...document.querySelectorAll('[data-review-target]')];
    const same = (a, b) => ['name', 'timeframe', 'timestamp', 'signal', 'entry', 'sl', 'tp'].every(key => a[key] === b[key]);
    const write = (node, value) => { if (node.textContent !== value) node.textContent = value; };
    function selection() {
      const state = typeof G === 'object' ? G : null;
      const fresh = window.XauLiveSafety?.isFresh(state?.state) === true;
      const selected = fresh && state?.sel && Array.isArray(state.signals) && state.signals.some(s => same(s, state.sel)) ? state.sel : null;
      return {fresh, selected};
    }
    function update() {
      const {fresh, selected} = selection();
      const message = selected
        ? 'Selected: ' + selected.name + ' · ' + selected.timeframe + ' · ' + selected.signal
        : fresh ? 'No research signal selected. Choose a current signal to review its detail.'
          : 'Selected detail unavailable. Waiting for verified research data.';
      write(signalStatus, message);
      if (activeStatus) write(activeStatus, message);
      write(historyStatus, selected ? message : fresh
        ? 'No research signal selected. Only current history entries can open details.' : message);
      for (const link of links) {
        if (link.dataset.reviewTarget === 'detail') link.hidden = !selected;
        if (link.dataset.reviewTarget === 'history') link.hidden = !historyTab || typeof window.switchTab !== 'function';
      }
    }
    function reveal(kind) {
      const target = targets[kind];
      if (!target) return false;
      if (kind === 'history') {
        if (!historyTab || typeof window.switchTab !== 'function') return false;
        // Native tab activation owns panel visibility and accessibility state.
        historyTab.click();
      }
      if (target.closest('[hidden]')) return false;
      target.focus({preventScroll: true});
      target.scrollIntoView({block: 'start', inline: 'nearest', behavior: 'instant'});
      return true;
    }
    // Explicit fragment navigation also works when a link opens in another tab.
    function followFragment() {
      const kind = Object.keys(targets).find(key => '#' + targets[key].id === window.location.hash);
      if (kind) reveal(kind);
    }
    window.addEventListener('hashchange', followFragment);
    window.addEventListener('load', followFragment, {once: true});
    for (const link of links) link.addEventListener('click', event => {
      // Keep modified clicks and browser link behavior intact.
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const kind = link.dataset.reviewTarget, target = targets[kind];
      if (!target) return;
      if (kind === 'detail' && !selection().selected) { event.preventDefault(); update(); return; }
      if (reveal(kind)) event.preventDefault();
    });
    new MutationObserver(update).observe(detail, {subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['class', 'data-detail-state']});
    new MutationObserver(update).observe(banner, {attributes: true, attributeFilter: ['data-state']});
    update();
  });
})();
