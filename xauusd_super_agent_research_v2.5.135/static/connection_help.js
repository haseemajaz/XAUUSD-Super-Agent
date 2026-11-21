/* v2.5.126: explicit, local connection help. Never requests data or changes settings. */
(function () {
  'use strict';
  document.addEventListener('DOMContentLoaded', () => {
    const dialog = document.getElementById('diag-panel');
    const opener = document.getElementById('connectionHelpOpen');
    const status = document.getElementById('feed-status');
    const detail = document.getElementById('feed-detail');
    const message = document.getElementById('diag-msg');
    const note = document.getElementById('diag-retry');
    if (!dialog || !opener || !status || !detail || !message || !note) return;
    function refresh() {
      const stateText = status.textContent.trim() || 'Feed unavailable';
      const detailText = detail.textContent.trim();
      const text = stateText + (detailText ? ' — ' + detailText : '');
      if (message.textContent !== text) message.textContent = text;
      const verified = document.getElementById('feed-banner')?.dataset.state === 'verified';
      const extra = verified
        ? 'The dashboard reports that its feed checks passed. This does not authenticate the source or approve a setup.'
        : 'Data is not currently verified. Keep the launcher console open for the actual error and retry status.';
      if (note.textContent !== extra) note.textContent = extra;
    }
    opener.addEventListener('click', () => {
      refresh();
      if (!dialog.open) dialog.showModal();
      // Native dialogs own inert background, Escape, focus containment and return focus.
      // Keep the heading and top Close action visible on small screens.
      dialog.scrollTop = 0;
    });
    dialog.addEventListener('close', () => {
      // Native focus return is normally sufficient; guard removal of the original opener.
      if (opener.isConnected && document.activeElement === document.body) {
        opener.focus({preventScroll: true});
      }
    });
    const observer = new MutationObserver(() => { if (dialog.open) refresh(); });
    observer.observe(document.getElementById('feed-banner'), {
      subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ['data-state']
    });
    window.XauConnectionHelp = Object.freeze({refresh});
    refresh();
  });
})();
