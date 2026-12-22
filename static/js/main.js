/* General navigation, ticker controls, search drawer, live IST clock, and feed refresh */
document.addEventListener("DOMContentLoaded", () => {
  // Mobile menu toggle
  const menuBtn = document.getElementById("mobileMenuBtn");
  const navLinks = document.getElementById("primaryNavLinks");
  if (menuBtn && navLinks) {
    menuBtn.addEventListener("click", () => {
      navLinks.classList.toggle("open");
    });
  }

  // Search drawer toggle
  const searchToggle = document.getElementById("searchToggleBtn");
  const searchDrawer = document.getElementById("searchDrawer");
  const searchInput = document.getElementById("searchDrawerInput");
  if (searchToggle && searchDrawer) {
    searchToggle.addEventListener("click", () => {
      searchDrawer.classList.toggle("open");
      if (searchDrawer.classList.contains("open") && searchInput) {
        searchInput.focus();
      }
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && searchDrawer.classList.contains("open")) {
        searchDrawer.classList.remove("open");
      }
    });
  }

  // Breaking news ticker pause/play
  const tickerBar = document.getElementById("tickerBar");
  const tickerToggle = document.getElementById("tickerPauseBtn");
  if (tickerBar && tickerToggle) {
    tickerToggle.addEventListener("click", () => {
      const paused = tickerBar.classList.toggle("paused");
      const lang = document.documentElement.getAttribute("data-lang") || "en";
      const dict = (window.PORTAL_I18N && window.PORTAL_I18N.DICT[lang]) || {};
      tickerToggle.textContent = paused ? (dict.ticker_resume || "Resume") : (dict.ticker_pause || "Pause");
    });
  }

  // Live IST clock updater
  const clockEl = document.getElementById("liveIstClock");
  if (clockEl) {
    const updateClock = () => {
      try {
        const now = new Date();
        const formatted = new Intl.DateTimeFormat("en-IN", {
          timeZone: "Asia/Kolkata",
          hour: "2-digit",
          minute: "2-digit",
          hour12: true,
        }).format(now);
        clockEl.textContent = formatted.toUpperCase() + " IST";
      } catch (_) {
        /* keep server time */
      }
    };
    updateClock();
    setInterval(updateClock, 30000);
  }

  // Manual live RSS refresh buttons on homepage/category pages
  document.querySelectorAll("[data-refresh-feeds]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const lang = btn.getAttribute("data-lang") || document.documentElement.getAttribute("data-lang") || "en";
      const original = btn.textContent;
      btn.disabled = true;
      btn.textContent = "Refreshing live feeds...";
      try {
        const resp = await fetch("/api/news/refresh", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ language: lang }),
        });
        const data = await resp.json();
        if (data.ok) {
          window.location.reload();
        } else {
          btn.textContent = "Refresh failed";
        }
      } catch (_) {
        btn.textContent = "Offline — cannot refresh";
      } finally {
        setTimeout(() => {
          btn.disabled = false;
          btn.textContent = original;
        }, 1800);
      }
    });
  });

  // Clear verification history button (used on /verify and /admin)
  document.querySelectorAll("[data-clear-history]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      if (!confirm("Clear all verification history logs? This cannot be undone.")) return;
      btn.disabled = true;
      const orig = btn.textContent;
      btn.textContent = "Clearing...";
      try {
        const resp = await fetch("/api/verify/clear-history", { method: "POST" });
        const data = await resp.json();
        if (data.ok) {
          window.location.reload();
        } else {
          btn.textContent = orig;
          btn.disabled = false;
        }
      } catch (_) {
        btn.textContent = orig;
        btn.disabled = false;
      }
    });
  });

  // Safe image fallback if an external RSS news photo fails to load
  document.querySelectorAll("img[data-fallback]").forEach((img) => {
    img.addEventListener("error", function handleErr() {
      this.removeEventListener("error", handleErr);
      const fb = this.getAttribute("data-fallback");
      if (fb && this.src !== fb) {
        this.src = fb;
      }
    });
  });
});
