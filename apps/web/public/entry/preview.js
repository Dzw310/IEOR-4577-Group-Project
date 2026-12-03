/* Shared, public product illustration. No account reads or network requests. */
(() => {
  "use strict";
  const holdings = [
    { symbol: "AAPL", name: "Apple", weight: 30, target: 25, color: "#70ead4" },
    { symbol: "MSFT", name: "Microsoft", weight: 25, target: 25, color: "#7fafe8" },
    { symbol: "NVDA", name: "NVIDIA", weight: 15, target: 15, color: "#b4a2de" },
    { symbol: "SPY", name: "S&P 500", weight: 15, target: 20, color: "#dfb982" },
    { symbol: "BTC", name: "Bitcoin", weight: 8, target: 10, color: "#d69cb6" },
    { symbol: "USD", name: "Cash", weight: 7, target: 5, color: "#637e8d" },
  ];
  const chart = () => {
    const grids = [0, 10, 20, 30].map((value) => {
      const y = 142 - value * 3.6;
      return `<line x1="35" x2="568" y1="${y}" y2="${y}" stroke="currentColor"/><text x="24" y="${y + 3}" text-anchor="end">${value}%</text>`;
    }).join("");
    const bars = holdings.map((holding, index) => {
      const x = 61 + index * 87;
      return `<g><rect x="${x}" y="${142 - holding.weight * 3.6}" width="23" height="${holding.weight * 3.6}" rx="3" fill="${holding.color}"/><rect x="${x + 28}" y="${142 - holding.target * 3.6}" width="10" height="${holding.target * 3.6}" rx="2" fill="${holding.color}" fill-opacity="0.17" stroke="${holding.color}" stroke-opacity="0.5"/><text class="pp-chart-weight" x="${x + 11.5}" y="${132 - holding.weight * 3.6}" text-anchor="middle">${holding.weight}%</text><text x="${x + 19}" y="166" text-anchor="middle">${holding.symbol}</text></g>`;
    }).join("");
    return `<svg class="pp-chart" viewBox="0 0 590 178" role="img" aria-label="Illustrative actual and target portfolio weights: Apple 30 and 25 percent, Microsoft 25 and 25, NVIDIA 15 and 15, S&P 500 15 and 20, Bitcoin 8 and 10, cash 7 and 5."><g class="pp-chart-grid">${grids}</g>${bars}</svg>`;
  };
  const markup = () => `
    <div class="portfolio-preview rd-surface rd-beam" data-spotlight>
      <header class="pp-toolbar">
        <span class="pp-mark"><span class="rd-neon-logo" data-neon-logo aria-hidden="true"></span><span>PORTFOLIO</span></span>
        <span class="pp-example">Portfolio workspace</span>
        <span class="pp-window" aria-hidden="true"><i></i><i></i><i></i></span>
      </header>
      <div class="pp-workspace">
        <div class="pp-heading"><h2>At a glance<span>.</span></h2><span class="pp-view-number">01 — OVERVIEW</span></div>
        <div class="pp-view-tabs" aria-label="Illustrative portfolio states"><span class="is-active">Actual</span><span>Target</span><span>Proposal</span></div>
        <div class="pp-metrics">
          <div><span>HOLDINGS</span><strong>06<span> assets</span></strong></div>
          <div><span>EQUITIES</span><strong>85<span>%</span></strong></div>
          <div><span>CASH WEIGHT</span><strong>7<span>%</span></strong></div>
        </div>
        <section class="pp-allocation" aria-label="Example allocation chart">
          <div class="pp-section-heading"><h3>Allocation overview</h3><div class="pp-legend"><span><i></i>Actual</span><span><i></i>Target</span></div></div>
          ${chart()}
        </section>
        <div class="pp-details">
          <section class="pp-holdings"><div class="pp-section-heading"><h3>Holdings</h3><span>WEIGHT</span></div>
            <div class="pp-holding-list">${holdings.slice(0, 4).map((holding) => `<div class="pp-holding"><i style="--holding-color:${holding.color}"></i><strong>${holding.symbol}</strong><span>${holding.name}</span><b>${holding.weight}<small>%</small></b></div>`).join("")}</div>
          </section>
          <section class="pp-mix"><div class="pp-section-heading"><h3>Asset mix</h3><span>100%</span></div><div class="pp-mix-body"><div class="pp-donut" role="img" aria-label="Illustrative portfolio: equities 85 percent, cryptocurrency 8 percent, cash 7 percent."><span>03<small>GROUPS</small></span></div><div class="pp-mix-key"><span><i style="background:#70ead4"></i>Equities<b>85%</b></span><span><i style="background:#d69cb6"></i>Crypto<b>8%</b></span><span><i style="background:#637e8d"></i>Cash<b>7%</b></span></div></div></section>
        </div>
      </div>
      <footer class="pp-footer"><span><i></i>ALLOCATION WEIGHTS</span><span>RISK DESK</span></footer>
    </div>`;
  function initialize(root) {
    const hosts = root.matches?.("[data-portfolio-preview]") ? [root] : [];
    hosts.push(...root.querySelectorAll("[data-portfolio-preview]"));
    for (const host of hosts) {
      if (host.dataset.previewReady) continue;
      host.dataset.previewReady = "true";
      host.innerHTML = markup();
    }
  }
  function start() {
    initialize(document);
    // React mounts and replaces entry shells without a full page navigation.
    // The preview owns no listeners, timers, requests, or per-host resources.
    new MutationObserver((mutations) => {
      for (const mutation of mutations) {
        for (const node of mutation.addedNodes) {
          if (node.nodeType === Node.ELEMENT_NODE) initialize(node);
        }
      }
    }).observe(document.body, { childList: true, subtree: true });
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start, { once: true });
  else start();
})();
