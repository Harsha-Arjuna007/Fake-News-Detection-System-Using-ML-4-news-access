/* Admin Dashboard & Project Model Comparison charts, feed controls, log management, NLP inspector */
(function () {
  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderMetricsChart(canvasId, metricsData) {
    const canvas = document.getElementById(canvasId);
    if (!canvas || !metricsData || !Array.isArray(metricsData.models) || typeof Chart === "undefined") {
      return;
    }
    const labels = metricsData.models.map((m) => m.name);
    new Chart(canvas, {
      type: "bar",
      data: {
        labels,
        datasets: [
          {
            label: "Accuracy (%)",
            data: metricsData.models.map((m) => m.accuracy),
            backgroundColor: "#1a56db",
            borderRadius: 4,
          },
          {
            label: "Precision (%)",
            data: metricsData.models.map((m) => m.precision),
            backgroundColor: "#0e7490",
            borderRadius: 4,
          },
          {
            label: "Recall (%)",
            data: metricsData.models.map((m) => m.recall),
            backgroundColor: "#0c1e35",
            borderRadius: 4,
          },
          {
            label: "F1 Score (%)",
            data: metricsData.models.map((m) => m.f1_score),
            backgroundColor: "#5b46c4",
            borderRadius: 4,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: {
            beginAtZero: true,
            max: 100,
            ticks: { callback: (v) => v + "%" },
            grid: { color: "#e2e8f0" },
          },
          x: {
            grid: { display: false },
          },
        },
        plugins: {
          legend: { position: "top" },
        },
      },
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    // Initialize any model comparison chart populated with real server metrics
    const metricsScript = document.getElementById("realMetricsJson");
    if (metricsScript) {
      try {
        const parsed = JSON.parse(metricsScript.textContent || "null");
        if (parsed && parsed.models) {
          renderMetricsChart("modelComparisonChart", parsed);
        }
      } catch (_) {
        /* ignore invalid JSON */
      }
    }

    // Admin tabs
    const adminTabs = document.querySelectorAll("[data-admin-tab]");
    const tabPanes = document.querySelectorAll("[data-tab-pane]");
    adminTabs.forEach((tab) => {
      tab.addEventListener("click", () => {
        const target = tab.getAttribute("data-admin-tab");
        adminTabs.forEach((t) => t.classList.toggle("active", t === tab));
        tabPanes.forEach((p) => p.classList.toggle("active", p.getAttribute("data-tab-pane") === target));
      });
    });

    // Delete log row
    document.querySelectorAll("[data-delete-log]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-delete-log");
        if (!confirm(`Delete verification log #${id}?`)) return;
        const resp = await fetch(`/api/admin/logs/${id}`, { method: "DELETE" });
        const data = await resp.json();
        if (data.ok) {
          const row = btn.closest("tr");
          if (row) row.remove();
        }
      });
    });

    // Refresh single feed or ALL feeds
    document.querySelectorAll("[data-admin-refresh-feed]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const feedId = btn.getAttribute("data-admin-refresh-feed");
        const orig = btn.textContent;
        btn.disabled = true;
        btn.textContent = "Fetching...";
        try {
          const resp = await fetch("/api/admin/feed/refresh", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ feed_id: feedId }),
          });
          const data = await resp.json();
          if (data.ok) {
            window.location.reload();
          } else {
            btn.textContent = "Failed";
          }
        } catch (_) {
          btn.textContent = "Error";
        } finally {
          setTimeout(() => {
            btn.disabled = false;
            btn.textContent = orig;
          }, 1400);
        }
      });
    });

    // Toggle feed enabled/disabled
    document.querySelectorAll("[data-toggle-feed]").forEach((chk) => {
      chk.addEventListener("change", async () => {
        const feedId = chk.getAttribute("data-toggle-feed");
        await fetch("/api/admin/feed/toggle", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ feed_id: feedId, enabled: chk.checked }),
        });
      });
    });

    // Reload trained ML model from disk
    const reloadBtn = document.getElementById("reloadModelBtn");
    const reloadMsg = document.getElementById("reloadModelMsg");
    if (reloadBtn) {
      reloadBtn.addEventListener("click", async () => {
        reloadBtn.disabled = true;
        const resp = await fetch("/api/admin/reload-model", { method: "POST" });
        const data = await resp.json();
        if (reloadMsg) {
          reloadMsg.textContent = data.model_loaded
            ? `Model loaded: ${data.model_meta.model_name || "Classifier"}`
            : "No trained model found at models/best_model.joblib yet.";
        }
        reloadBtn.disabled = false;
      });
    }

    // Change admin password
    const pwForm = document.getElementById("changePasswordForm");
    const pwStatus = document.getElementById("changePasswordMsg");
    if (pwForm) {
      pwForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const cur = pwForm.querySelector("[name='current_password']").value;
        const nxt = pwForm.querySelector("[name='new_password']").value;
        const resp = await fetch("/api/admin/change-password", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ current_password: cur, new_password: nxt }),
        });
        const data = await resp.json();
        if (pwStatus) {
          pwStatus.textContent = data.message || (data.ok ? "Updated." : "Failed.");
          pwStatus.style.color = data.ok ? "#15803d" : "#b91c1c";
        }
        if (data.ok) pwForm.reset();
      });
    }

    // Filter verification logs table client-side
    const logSearch = document.getElementById("logSearchInput");
    const logVerdict = document.getElementById("logVerdictFilter");
    function filterLogs() {
      const q = (logSearch ? logSearch.value : "").toLowerCase().trim();
      const v = logVerdict ? logVerdict.value : "";
      document.querySelectorAll("#verificationLogsTable tbody tr").forEach((tr) => {
        const txt = tr.textContent.toLowerCase();
        const rowV = tr.getAttribute("data-verdict") || "";
        const matchQ = !q || txt.includes(q);
        const matchV = !v || rowV === v;
        tr.style.display = matchQ && matchV ? "" : "none";
      });
    }
    if (logSearch) logSearch.addEventListener("input", filterLogs);
    if (logVerdict) logVerdict.addEventListener("change", filterLogs);

    // Interactive NLP preprocessing inspector (Admin Dashboard & /project page)
    const nlpForm = document.getElementById("nlpInspectorForm");
    const nlpOut = document.getElementById("nlpInspectorResult");
    if (nlpForm && nlpOut) {
      const sampleTextArea = nlpForm.querySelector("[name='sample_text']");
      const sampleLangSelect = nlpForm.querySelector("[name='sample_lang']");
      const DEFAULT_SAMPLES = {
        en: "According to the Reserve Bank of India (RBI), digital payment volumes recorded steady growth across urban and semi-urban centres during the fiscal year. More details: https://rbi.org.in",
        hi: "भारतीय रिजर्व बैंक (RBI) के अनुसार, चालू वित्त वर्ष के दौरान शहरी और ग्रामीण क्षेत्रों में डिजिटल भुगतान में लगातार वृद्धि दर्ज की गई है। अधिक जानकारी: https://rbi.org.in",
        te: "భారతీయ రిజర్వ్ బ్యాంక్ (RBI) ప్రకారం, ఈ ఆర్థిక సంవత్సరంలో పట్టణ మరియు గ్రామీణ ప్రాంతాలలో డిజిటల్ చెల్లింపులు నిరంతర వృద్ధిని నమోదు చేశాయి. మరిన్ని వివరాలు: https://rbi.org.in",
      };
      const defaultValues = new Set(Object.values(DEFAULT_SAMPLES).map((s) => s.trim()));

      async function runNlpInspection() {
        const text = sampleTextArea ? sampleTextArea.value.trim() : "";
        const lang = sampleLangSelect ? sampleLangSelect.value : "auto";
        if (!text) return;
        nlpOut.innerHTML = "<p style='color:#64748b;'>Running NLP preprocessing pipeline...</p>";
        try {
          const resp = await fetch("/api/preprocess", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ text, language: lang }),
          });
          const data = await resp.json();
          if (!data.ok) {
            nlpOut.innerHTML = `<p style="color:#b91c1c;">${esc(data.error)}</p>`;
            return;
          }
          const stepsHtml = data.steps.map((s) => `
            <div class="nlp-step-item">
              <div class="nlp-step-stage">${esc(s.stage)} ${s.removed_count !== undefined ? `(${s.removed_count} stopwords removed)` : ""}</div>
              <div class="nlp-step-out">${esc(s.output || "(empty)")}</div>
            </div>
          `).join("");
          const tokensHtml = (data.top_terms || []).map((t) =>
            `<span class="token-chip">${esc(t.term)} (${t.count})</span>`
          ).join("");
          nlpOut.innerHTML = `
            <div style="font-size:0.82rem;color:#475569;margin-bottom:10px;">
              Detected Language: <strong>${esc(data.detected_language.toUpperCase())}</strong> •
              Original Words: <strong>${data.word_count_original}</strong> •
              Tokens After Filtering: <strong>${data.word_count_final}</strong>
            </div>
            ${stepsHtml}
            <div style="margin-top:8px;">
              <strong style="font-size:0.82rem;color:#0c1e35;">Top Extracted Terms:</strong>
              <div style="margin-top:4px;">${tokensHtml || "<span style='color:#64748b;'>None</span>"}</div>
            </div>
          `;
        } catch (_) {
          nlpOut.innerHTML = "<p style='color:#b91c1c;'>Could not reach preprocessing API.</p>";
        }
      }

      if (sampleLangSelect && sampleTextArea) {
        sampleLangSelect.addEventListener("change", () => {
          const chosen = sampleLangSelect.value;
          const curVal = sampleTextArea.value.trim();
          // If the box still contains one of our built-in samples (or is empty), swap to matching language sample
          if (chosen in DEFAULT_SAMPLES && (!curVal || defaultValues.has(curVal))) {
            sampleTextArea.value = DEFAULT_SAMPLES[chosen];
          }
          runNlpInspection();
        });
      }

      nlpForm.addEventListener("submit", (e) => {
        e.preventDefault();
        runNlpInspection();
      });
    }
  });
})();
