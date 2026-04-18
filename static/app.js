/* Client-side utilities for the Hidden Job Portal dashboard */

// Auto-refresh job count badge every 30 seconds
(function autoRefreshCount() {
  setInterval(async () => {
    try {
      const params = new URLSearchParams(window.location.search);
      const resp = await fetch(`/api/jobs?${params.toString()}`);
      const data = await resp.json();
      const el = document.querySelector('[data-total]');
      if (el) el.textContent = `${data.total} jobs found`;
    } catch (_) { /* silent */ }
  }, 30000);
})();
