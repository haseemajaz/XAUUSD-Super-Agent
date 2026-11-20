/* Overview Radar presentation only. Native filtering and export remain authoritative. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', () => {
    const panel = document.getElementById('tab-radar');
    const list = document.getElementById('radar-list');
    const banner = document.getElementById('feed-banner');
    const counts = document.getElementById('radar-counts');
    const summary = document.getElementById('overview-radar-summary');
    const clear = document.getElementById('overview-radar-clear');
    const csv = panel?.querySelector('.radar-export');
    if (!panel || !list || !banner || !counts || !summary || !clear || !csv) return;
    const exportHref = csv.getAttribute('href');
    const buttons = [...panel.querySelectorAll('[data-radar-filter]')];
    const all = buttons.find(button => button.dataset.radarFilter === 'ALL');
    if (!all) return;
    const labels = {ALL: 'All scenarios', ACTIONABLE: 'Triggered', RELEASE: 'Release candidates'};
    const write = (node, value) => { if (node.textContent !== value) node.textContent = value; };
    function update() {
      const state = typeof G === 'object' ? G : null;
      const fresh = window.XauLiveSafety?.isFresh(state?.state) === true;
      const filter = state?.radarFilter || 'ALL';
      const available = fresh && state?.state?.opportunities_available !== false && Array.isArray(state?.opportunities) && state.opportunities.every(item => item !== null && typeof item === 'object' && !Array.isArray(item));
      const total = available ? state.opportunities.length : 0;
      const shown = list.querySelectorAll('.radar-card').length;
      for (const button of buttons) {
        const selected = button.dataset.radarFilter === filter;
        const pressed = String(selected);
        if (button.getAttribute('aria-pressed') !== pressed) button.setAttribute('aria-pressed', pressed);
        const marker = button.querySelector('.overview-radar-filter-state');
        if (marker) { write(marker, selected ? 'Selected' : 'Select'); marker.hidden = false; }
      }
      clear.hidden = filter === 'ALL';
      counts.hidden = !available;
      csv.setAttribute('aria-disabled', String(!available));
      if (available) { if (exportHref) csv.setAttribute('href', exportHref); csv.removeAttribute('tabindex'); }
      else { csv.removeAttribute('href'); csv.setAttribute('tabindex', '-1'); }
      write(csv, available ? 'Export full snapshot CSV' : 'Export unavailable');
      write(counts, counts.textContent.replace('release-ready', 'research release candidates'));
      write(summary, available ? shown + ' of ' + total + (total === 1 ? ' scenario displayed · ' : ' scenarios displayed · ') + (labels[filter] || 'Current filter')
        : 'Radar data unavailable. Counts unavailable, not a confirmed zero.');
      summary.hidden = false;
      const empty = list.querySelector('.radar-empty');
      if (empty) {
        const mode = !available ? 'unavailable' : total > 0 ? 'filtered' : 'empty';
        if (empty.dataset.overviewRadarState !== mode) {
          const title = document.createElement('strong'), copy = document.createElement('p');
          title.textContent = mode === 'unavailable' ? 'Waiting for verified research data'
            : mode === 'filtered' ? 'No scenarios match this Radar filter' : 'No scenarios in this scanner cycle';
          copy.textContent = mode === 'unavailable' ? 'Scenarios appear after a complete, verified scanner snapshot. Missing data is not a no-scenario result.'
            : mode === 'filtered' ? 'Other scenarios are in the current snapshot. Incomplete scenarios are excluded from this filter. Choose All scenarios or clear the Radar filter to review them.'
              : 'The latest verified snapshot contains no Radar scenarios. No qualified scenario is a valid research outcome.';
          empty.replaceChildren(title, copy);
          empty.dataset.overviewRadarState = mode;
        }
      }
    }
    csv.addEventListener('click', event => {
      const state = typeof G === 'object' ? G : null;
      if (window.XauLiveSafety?.isFresh(state?.state) !== true || state?.state?.opportunities_available === false || !Array.isArray(state?.opportunities) || !state.opportunities.every(item => item !== null && typeof item === 'object' && !Array.isArray(item))) { event.preventDefault(); update(); }
    });
    clear.addEventListener('click', () => { all.click(); update(); all.focus({preventScroll: true}); });
    new MutationObserver(update).observe(list, {childList: true, subtree: true});
    new MutationObserver(update).observe(panel.querySelector('.overview-radar-filter-group'), {subtree: true, attributes: true, attributeFilter: ['class']});
    new MutationObserver(update).observe(banner, {attributes: true, attributeFilter: ['data-state']});
    update();
  });
})();
