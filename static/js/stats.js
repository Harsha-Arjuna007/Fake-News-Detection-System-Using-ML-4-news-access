/* Real Statistics page charts (strictly backed by SQLite logs & genuine models/metrics.json) */
(function () {
  document.addEventListener("DOMContentLoaded", () => {
    if (typeof Chart === "undefined") return;

    const payloadEl = document.getElementById("portalStatsJson");
    if (!payloadEl) return;

    let payload = null;
    try {
      payload = JSON.parse(payloadEl.textContent || "null");
    } catch (_) {
      return;
    }
    if (!payload) return;

    // 1. REAL NEWS vs FAKE NEWS doughnut chart
    const verdictCanvas = document.getElementById("verdictChart");
    if (verdictCanvas && (payload.real > 0 || payload.fake > 0)) {
      new Chart(verdictCanvas, {
        type: "doughnut",
        data: {
          labels: ["REAL NEWS", "FAKE NEWS"],
          datasets: [
            {
              data: [payload.real, payload.fake],
              backgroundColor: ["#15803d", "#b91c1c"],
              borderWidth: 2,
              borderColor: "#ffffff",
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: {
            legend: { position: "bottom" },
          },
        },
      });
    }

    // 2. Checks by Language bar chart
    const langCanvas = document.getElementById("languageChart");
    if (langCanvas && (payload.lang.en + payload.lang.hi + payload.lang.te > 0)) {
      new Chart(langCanvas, {
        type: "bar",
        data: {
          labels: ["English", "हिन्दी (Hindi)", "తెలుగు (Telugu)"],
          datasets: [
            {
              label: "Verified Articles",
              data: [payload.lang.en, payload.lang.hi, payload.lang.te],
              backgroundColor: ["#1a56db", "#5b46c4", "#0e7490"],
              borderRadius: 5,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: "#e2e8f0" } },
            x: { grid: { display: false } },
          },
          plugins: { legend: { display: false } },
        },
      });
    }
  });
})();
