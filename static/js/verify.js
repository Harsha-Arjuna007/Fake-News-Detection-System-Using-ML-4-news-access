/* Interactive AI News Verification client (works on both Homepage and /verify page) */
(function () {
  function esc(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  // ---------------- Soft Female Voice Reader (Web Speech API) ----------------
  const FEMALE_VOICE_HINTS = [
    "neerja", "heera", "swara", "shruti", "kavya", "veena", "zoya", "aria",
    "jenny", "zira", "samantha", "karen", "victoria", "moira", "tessa",
    "female", "woman", "susan", "hazel", "libby", "sonia", "natasha",
    "ananya", "pallavi", "aditi", "raveena", "kajal", "google हिन्दी",
    "google తెలుగు", "google uk english female", "google us english",
  ];

  function pickSoftFemaleVoice(langCode) {
    if (!("speechSynthesis" in window)) return null;
    const voices = window.speechSynthesis.getVoices() || [];
    if (!voices.length) return null;

    const target = (langCode || "en").toLowerCase();
    const langPrefixes =
      target === "hi"
        ? ["hi-in", "hi"]
        : target === "te"
        ? ["te-in", "te"]
        : ["en-in", "en-gb", "en-us", "en"];

    const byLang = [];
    for (const pref of langPrefixes) {
      voices.forEach((v) => {
        if ((v.lang || "").toLowerCase().startsWith(pref) && !byLang.includes(v)) {
          byLang.push(v);
        }
      });
    }

    const pool = byLang.length ? byLang : voices;
    for (const hint of FEMALE_VOICE_HINTS) {
      const hit = pool.find((v) => (v.name || "").toLowerCase().includes(hint));
      if (hit) return hit;
    }
    return pool[0] || null;
  }

  let activeSpeechTimer = null;
  let activeHighlightContainer = null;
  let activeAudioEl = null;
  let activeAudioUrl = null;
  let speechRunId = 0;

  function detectTextScript(text) {
    const s = String(text || "");
    const dev = (s.match(/[\u0900-\u097F]/g) || []).length;
    const tel = (s.match(/[\u0C00-\u0C7F]/g) || []).length;
    if (tel > 3 && tel >= dev) return "te";
    if (dev > 3 && dev > tel) return "hi";
    return "en";
  }

  function clearWordHighlights(container) {
    const target = container || activeHighlightContainer;
    if (target) {
      target.querySelectorAll(".tts-word.tts-active").forEach((el) => el.classList.remove("tts-active"));
    }
    if (activeSpeechTimer) {
      clearInterval(activeSpeechTimer);
      activeSpeechTimer = null;
    }
    activeHighlightContainer = null;
  }

  function stopSpeech() {
    speechRunId += 1;
    if ("speechSynthesis" in window) {
      window.speechSynthesis.cancel();
    }
    if (activeAudioEl) {
      try {
        activeAudioEl.pause();
        activeAudioEl.currentTime = 0;
        activeAudioEl.src = "";
      } catch (_) {}
      activeAudioEl = null;
    }
    if (activeAudioUrl) {
      URL.revokeObjectURL(activeAudioUrl);
      activeAudioUrl = null;
    }
    clearWordHighlights();
  }

  function splitIntoSentencesForAudio(text, maxChars) {
    const clean = String(text || "").replace(/\s+/g, " ").trim();
    if (!clean) return [];
    const limit = maxChars || 160;
    const sents = clean.split(/(?<=[.!?।॥])\s+/).filter(Boolean);
    const out = [];
    let cur = "";
    for (const s of sents) {
      if (s.length > limit) {
        if (cur) { out.push(cur); cur = ""; }
        const words = s.split(" ");
        let part = "";
        for (const w of words) {
          const cand = part ? part + " " + w : w;
          if (cand.length <= limit) part = cand;
          else { if (part) out.push(part); part = w; }
        }
        if (part) out.push(part);
      } else {
        const cand = cur ? cur + " " + s : s;
        if (cand.length <= limit) cur = cand;
        else { if (cur) out.push(cur); cur = s; }
      }
    }
    if (cur) out.push(cur);
    return out;
  }

  async function speakViaServerAudio(cleanText, langCode, statusEl, targetContainer, wordSpans, runId) {
    if (statusEl) {
      statusEl.textContent = "Preparing soft female voice audio...";
      statusEl.classList.remove("hidden");
    }

    // Play sentence-by-sentence chunks so yellow highlight stays tightly synced with real audio!
    const chunks = splitIntoSentencesForAudio(cleanText, 160);
    if (!chunks.length) return;

    let wordCursor = 0;

    for (let i = 0; i < chunks.length; i += 1) {
      if (runId !== speechRunId) return;
      const chunkText = chunks[i];
      const chunkWords = chunkText.split(/\s+/).filter(Boolean);
      const startWordIdx = wordCursor;
      const endWordIdx = Math.min(wordSpans.length, startWordIdx + chunkWords.length);
      wordCursor = endWordIdx;

      let resp;
      try {
        resp = await fetch("/api/tts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ text: chunkText, lang: langCode }),
        });
      } catch (_) {
        if (statusEl) statusEl.textContent = "Could not load voice audio. Check your internet connection.";
        clearWordHighlights(targetContainer);
        return;
      }

      if (runId !== speechRunId) return;
      if (!resp.ok) {
        if (statusEl) statusEl.textContent = "Voice audio is temporarily unavailable for this language.";
        clearWordHighlights(targetContainer);
        return;
      }

      const blob = await resp.blob();
      if (runId !== speechRunId) return;
      if (activeAudioUrl) URL.revokeObjectURL(activeAudioUrl);
      activeAudioUrl = URL.createObjectURL(blob);

      const audio = new Audio(activeAudioUrl);
      audio.playbackRate = 0.90; // Calm, clear, normal-speed narration
      activeAudioEl = audio;

      if (wordSpans[startWordIdx]) {
        highlightSpan(targetContainer, wordSpans[startWordIdx]);
      }

      if (statusEl) {
        statusEl.textContent = "Reading aloud (yellow highlight follows each word)...";
        statusEl.classList.remove("hidden");
      }

      await new Promise((resolve) => {
        const updateHighlight = () => {
          if (runId !== speechRunId || !audio.duration || isNaN(audio.duration)) return;
          const count = Math.max(1, endWordIdx - startWordIdx);
          const ratio = Math.max(0, Math.min(0.999, audio.currentTime / audio.duration));
          const localIdx = Math.floor(ratio * count);
          const spanIdx = Math.min(wordSpans.length - 1, startWordIdx + localIdx);
          if (wordSpans[spanIdx]) {
            highlightSpan(targetContainer, wordSpans[spanIdx]);
          }
        };
        audio.ontimeupdate = updateHighlight;
        audio.onended = () => resolve();
        audio.onerror = () => resolve();
        audio.play().catch(() => {
          if (statusEl) statusEl.textContent = "Browser blocked audio playback. Click Read Aloud again.";
          resolve();
        });
      });
    }

    if (runId === speechRunId) {
      clearWordHighlights(targetContainer);
      if (statusEl) statusEl.textContent = "Finished reading.";
    }
  }

  function buildHighlightedTextHtml(text, startOffset) {
    // Splits text into words and preserves exact whitespace/newlines, storing character offsets
    const raw = String(text || "");
    const base = startOffset || 0;
    const regex = /\S+|\s+/g;
    let html = "";
    let match;
    while ((match = regex.exec(raw)) !== null) {
      const token = match[0];
      if (/^\s+$/.test(token)) {
        html += token;
      } else {
        const s = base + match.index;
        html += `<span class="tts-word" data-start="${s}" data-end="${s + token.length}">${esc(token)}</span>`;
      }
    }
    return html;
  }

  function prepareHighlightTargets(targetContainer, rawText) {
    // If highlighting a <ul> bullet list, wrap words INSIDE each <li> so bullets stay intact
    // and return the exact flat text string matching every word span's character offsets!
    if (!targetContainer) {
      return { cleanText: String(rawText || "").trim(), wordSpans: [] };
    }
    if (targetContainer.tagName === "UL") {
      const items = Array.from(targetContainer.querySelectorAll("li"));
      if (items.length) {
        let offset = 0;
        const parts = [];
        const allSpans = [];
        items.forEach((li, idx) => {
          const itemText = (li.textContent || "").trim();
          li.innerHTML = buildHighlightedTextHtml(itemText, offset);
          parts.push(itemText);
          offset += itemText.length + (idx < items.length - 1 ? 1 : 0); // +1 for joining space
          Array.from(li.querySelectorAll(".tts-word")).forEach((sp) => allSpans.push(sp));
        });
        return { cleanText: parts.join(" "), wordSpans: allSpans };
      }
    }
    const clean = String(rawText || "").trim();
    targetContainer.innerHTML = buildHighlightedTextHtml(clean, 0);
    return {
      cleanText: clean,
      wordSpans: Array.from(targetContainer.querySelectorAll(".tts-word")),
    };
  }

  function highlightSpan(container, spanEl) {
    if (!container || !spanEl) return;
    container.querySelectorAll(".tts-word.tts-active").forEach((el) => el.classList.remove("tts-active"));
    spanEl.classList.add("tts-active");
    // Gently scroll active word into view inside scrollable Submitted News Text box
    const box = container;
    if (box.scrollHeight > box.clientHeight) {
      const top = spanEl.offsetTop - box.offsetTop;
      if (top < box.scrollTop + 20 || top > box.scrollTop + box.clientHeight - 40) {
        box.scrollTo({ top: Math.max(0, top - 60), behavior: "smooth" });
      }
    }
  }

  function speakText(text, langCode, statusEl, targetContainer) {
    const clean = String(text || "").trim();
    if (!clean) return;

    stopSpeech();
    const myRunId = speechRunId;

    // Detect real script directly so Hindi/Telugu ALWAYS play real Hindi/Telugu audio!
    const actualLang = detectTextScript(clean) !== "en" ? detectTextScript(clean) : (langCode || "en");

    // Prepare yellow word-by-word spans inside the container being read (supports div, p, AND ul/li!)
    const prep = prepareHighlightTargets(targetContainer, clean);
    const speakStr = prep.cleanText || clean;
    const wordSpans = prep.wordSpans;
    if (targetContainer) {
      activeHighlightContainer = targetContainer;
    }

    // For Hindi & Telugu (or when browser has no native female voice), ALWAYS use real MP3 audio (/api/tts)
    // because Windows laptops do not ship built-in Hindi/Telugu speech synthesis voices by default!
    const voice = actualLang === "en" && ("speechSynthesis" in window) ? pickSoftFemaleVoice("en") : null;
    if (actualLang === "hi" || actualLang === "te" || !voice) {
      speakViaServerAudio(speakStr, actualLang, statusEl, targetContainer, wordSpans, myRunId);
      return;
    }

    // Native English soft female voice with exact word-boundary tracking
    const utter = new SpeechSynthesisUtterance(speakStr);
    utter.voice = voice;
    utter.lang = voice.lang;
    utter.rate = 0.88;
    utter.pitch = 1.04;
    utter.volume = 1.0;

    let sawBoundary = false;
    let fallbackIdx = 0;

    if (wordSpans.length) {
      highlightSpan(targetContainer, wordSpans[0]);
    }

    utter.onboundary = (event) => {
      if (myRunId !== speechRunId || !wordSpans.length || !targetContainer) return;
      if (event.name && event.name !== "word") return;
      sawBoundary = true;
      if (activeSpeechTimer) {
        clearInterval(activeSpeechTimer);
        activeSpeechTimer = null;
      }
      const pos = event.charIndex || 0;
      let matchSpan = wordSpans.find((s) => pos >= Number(s.dataset.start) && pos < Number(s.dataset.end));
      if (!matchSpan) {
        matchSpan = wordSpans.find((s) => Number(s.dataset.start) >= pos) || wordSpans[wordSpans.length - 1];
      }
      highlightSpan(targetContainer, matchSpan);
    };

    if (wordSpans.length) {
      activeSpeechTimer = setInterval(() => {
        if (myRunId !== speechRunId || sawBoundary || !window.speechSynthesis.speaking || window.speechSynthesis.paused) return;
        fallbackIdx += 1;
        if (fallbackIdx < wordSpans.length) {
          highlightSpan(targetContainer, wordSpans[fallbackIdx]);
        } else if (activeSpeechTimer) {
          clearInterval(activeSpeechTimer);
          activeSpeechTimer = null;
        }
      }, 410);
    }

    if (statusEl) {
      statusEl.textContent = "Reading aloud (yellow highlight follows each word)...";
      statusEl.classList.remove("hidden");
    }
    utter.onend = () => {
      if (myRunId !== speechRunId) return;
      clearWordHighlights(targetContainer);
      if (statusEl) statusEl.textContent = "Finished reading.";
    };
    utter.onerror = () => {
      if (myRunId !== speechRunId) return;
      clearWordHighlights(targetContainer);
      speakViaServerAudio(speakStr, actualLang, statusEl, targetContainer, wordSpans, myRunId);
    };
    window.speechSynthesis.speak(utter);
  }

  if ("speechSynthesis" in window) {
    // Pre-warm available browser voices early
    window.speechSynthesis.getVoices();
    window.speechSynthesis.onvoiceschanged = () => window.speechSynthesis.getVoices();
    window.addEventListener("beforeunload", stopSpeech);
  }

  function initVerifier(root) {
    if (!root) return;

    const tabs = root.querySelectorAll("[data-verify-tab]");
    const textPane = root.querySelector("[data-pane='text']");
    const urlPane = root.querySelector("[data-pane='url']");
    const form = root.querySelector("[data-verify-form]");
    const titleInput = root.querySelector("[name='title']");
    const textInput = root.querySelector("[name='text']");
    const urlInput = root.querySelector("[name='url']");
    const langSelect = root.querySelector("[name='language']");
    const submitBtn = root.querySelector("[data-submit-btn]");
    const clearBtn = root.querySelector("[data-clear-btn]");
    const errorBox = root.querySelector("[data-error-box]");
    const resultHost = root.querySelector("[data-result-host]");

    let activeMode = "text";

    function switchTab(mode) {
      activeMode = mode === "url" ? "url" : "text";
      tabs.forEach((t) => {
        t.classList.toggle("active", t.getAttribute("data-verify-tab") === activeMode);
      });
      if (textPane) textPane.classList.toggle("hidden", activeMode !== "text");
      if (urlPane) urlPane.classList.toggle("hidden", activeMode !== "url");
      hideError();
    }

    tabs.forEach((t) => {
      t.addEventListener("click", () => switchTab(t.getAttribute("data-verify-tab")));
    });

    // If URL prefilled, automatically switch to URL tab
    if (urlInput && urlInput.value.trim()) {
      switchTab("url");
    }

    function showError(msg) {
      if (!errorBox) return;
      errorBox.textContent = msg;
      errorBox.classList.remove("hidden");
    }

    function hideError() {
      if (!errorBox) return;
      errorBox.textContent = "";
      errorBox.classList.add("hidden");
    }

    if (clearBtn) {
      clearBtn.addEventListener("click", () => {
        stopSpeech();
        if (titleInput) titleInput.value = "";
        if (textInput) textInput.value = "";
        if (urlInput) urlInput.value = "";
        if (resultHost) resultHost.innerHTML = "";
        hideError();
      });
    }

    function renderResult(data) {
      if (!resultHost) return;
      const isReal = data.verdict === "REAL";
      const verdictDisplay = isReal ? "REAL NEWS" : "FAKE NEWS";
      const cls = isReal ? "is-real" : "is-fake";
      const meterCls = isReal ? "real" : "fake";
      const borderlineNote = data.is_borderline
        ? " Borderline article — please cross-check using the independent fact-checking sources below."
        : "";

      const pointsHtml = (data.key_points || []).length
        ? `<ul class="bullet-list" data-points-list-box>${data.key_points.map((p) => `<li>${esc(p)}</li>`).join("")}</ul>`
        : `<p>No standalone points extracted.</p>`;

      const claimsHtml = (data.suspicious_claims || []).length
        ? data.suspicious_claims.map((c) => `
            <div class="claim-item ${esc(c.severity)}">
              <div class="claim-quote">"${esc(c.sentence)}"</div>
              <div class="claim-reason"><strong>Flag (${esc(c.severity)}):</strong> ${esc(c.reason)}</div>
            </div>
          `).join("")
        : `<p>No high-risk sensational, hoax-forwarding, or unattributed extreme claims were flagged by the rule engine. Continue verifying key facts using primary sources below.</p>`;

      const signalsHtml = (data.signals || []).map((s) => `
        <li class="signal-item">
          <span class="signal-tag ${esc(s.type)}">${esc(s.type)}</span>
          <span>${esc(s.label)}</span>
        </li>
      `).join("");

      const rawSummary = data.summary || "";
      const rawPoints = Array.isArray(data.key_points) ? data.key_points : [];
      const rawOriginal = data.original_text || "";
      let activeSummaryText = rawSummary;
      let activeSummaryLang = data.language || "en";
      let activePointsText = rawPoints.join(". ");
      let activePointsLang = data.language || "en";

      resultHost.innerHTML = `
        <div class="verify-result-wrap">
          <div class="verdict-banner ${cls}">
            <div class="verdict-badge-lg">${verdictDisplay}</div>
            <div>
              <div class="verdict-mode">${esc(data.analysis_mode)}</div>
              <h3 class="verdict-title">${esc(data.title)}</h3>
              <p class="verdict-sub">
                ${data.word_count} words • Language: <strong>${esc((data.language || "en").toUpperCase())}</strong>
                ${data.auto_translated ? ` (auto-converted from ${esc((data.detected_language || "").toUpperCase())})` : ""}
                ${data.source_url ? ` • Source: <a href="${esc(data.source_url)}" target="_blank" rel="noopener noreferrer" style="text-decoration:underline;">${esc(data.domain_info.domain || data.source_url)}</a>` : ""}
                ${borderlineNote}
              </p>
              ${data.ml_note ? `<div style="font-size:0.78rem;color:#475569;margin-top:4px;">${esc(data.ml_note)}</div>` : ""}
              ${data.translation_note ? `<div style="font-size:0.78rem;color:#b45309;margin-top:4px;font-weight:600;">${esc(data.translation_note)}</div>` : ""}
            </div>
          </div>

          ${rawOriginal ? `
          <div class="result-card" style="margin-bottom:16px;">
            <h4 style="flex-wrap:wrap;gap:10px;">
              <span>Submitted News Text</span>
              <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                <button type="button" class="btn btn-outline btn-sm" data-read-original>Read Aloud</button>
                <button type="button" class="btn btn-outline btn-sm" data-pause-speech>Pause / Resume</button>
                <button type="button" class="btn btn-outline btn-sm" data-stop-speech>Stop</button>
              </span>
            </h4>
            <div data-original-text-box style="white-space:pre-line;font-size:0.9rem;color:#334155;line-height:1.68;max-height:300px;overflow-y:auto;background:#ffffff;border:1px solid #e2e8f0;border-radius:6px;padding:12px 14px;">${esc(rawOriginal)}</div>
            <div data-speech-status class="hidden" style="margin-top:6px;font-size:0.78rem;color:#5b46c4;font-weight:600;"></div>
          </div>
          ` : ""}

          <div class="result-grid">
            <div class="result-card">
              <h4 style="flex-wrap:wrap;gap:8px;">
                <span>Complete Short Summary</span>
                <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="btn btn-outline btn-sm" data-read-summary>Read Aloud</button>
                  <button type="button" class="btn btn-outline btn-sm" data-pause-speech>Pause / Resume</button>
                  <button type="button" class="btn btn-outline btn-sm" data-stop-speech>Stop</button>
                </span>
              </h4>
              <p data-summary-text-box>${esc(rawSummary)}</p>
              <div style="margin-top:14px;padding-top:12px;border-top:1px solid #e2e8f0;">
                <div style="font-size:0.78rem;font-weight:700;color:#0c1e35;margin-bottom:8px;">English, Hindi &amp; Telugu Translations</div>
                <div class="translate-bar">
                  <button type="button" class="btn btn-outline btn-sm" data-translate-summary="en">English</button>
                  <button type="button" class="btn btn-outline btn-sm" data-translate-summary="hi">हिन्दी (Hindi)</button>
                  <button type="button" class="btn btn-outline btn-sm" data-translate-summary="te">తెలుగు (Telugu)</button>
                </div>
                <div class="translate-output hidden" data-translate-summary-output></div>
              </div>
            </div>

            <div class="result-card">
              <h4 style="flex-wrap:wrap;gap:8px;">
                <span>Important News Points</span>
                ${rawPoints.length ? `
                <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                  <button type="button" class="btn btn-outline btn-sm" data-read-points>Read Aloud</button>
                  <button type="button" class="btn btn-outline btn-sm" data-pause-speech>Pause / Resume</button>
                  <button type="button" class="btn btn-outline btn-sm" data-stop-speech>Stop</button>
                </span>
                ` : ""}
              </h4>
              ${pointsHtml}
              ${rawPoints.length ? `
              <div style="margin-top:14px;padding-top:12px;border-top:1px solid #e2e8f0;">
                <div style="font-size:0.78rem;font-weight:700;color:#0c1e35;margin-bottom:8px;">English, Hindi &amp; Telugu Translations</div>
                <div class="translate-bar">
                  <button type="button" class="btn btn-outline btn-sm" data-translate-points="en">English</button>
                  <button type="button" class="btn btn-outline btn-sm" data-translate-points="hi">हिन्दी (Hindi)</button>
                  <button type="button" class="btn btn-outline btn-sm" data-translate-points="te">తెలుగు (Telugu)</button>
                </div>
                <div class="translate-output hidden" data-translate-points-output></div>
              </div>
              ` : ""}
            </div>
          </div>

          <div class="result-grid">
            <div class="result-card">
              <h4>Suspicious Claims (${(data.suspicious_claims || []).length})</h4>
              ${claimsHtml}
            </div>

            <div class="result-card">
              <h4>Fact-Checking Evidence &amp; Signals</h4>
              <ul class="signal-list">${signalsHtml}</ul>
            </div>
          </div>

          <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;margin-top:14px;">
            <span style="font-size:0.77rem;color:#64748b;">
              Automated verification supports editorial review and does not replace independent human fact-checking.
              ${data.log_id ? `Logged as report #${esc(data.log_id)}.` : ""}
            </span>
            <button type="button" class="btn btn-outline btn-sm" onclick="window.print()">Print Report</button>
          </div>
        </div>
      `;

      // Shared Pause/Resume and Stop handlers for ALL toolbars on the report
      function bindPauseAndStop(scopeEl) {
        if (!scopeEl) return;
        scopeEl.querySelectorAll("[data-pause-speech]").forEach((btn) => {
          btn.addEventListener("click", () => {
            if (activeAudioEl) {
              if (activeAudioEl.paused) {
                activeAudioEl.play().catch(() => {});
                if (speechStatus) speechStatus.textContent = "Reading aloud (yellow highlight follows each word)...";
              } else {
                activeAudioEl.pause();
                if (speechStatus) speechStatus.textContent = "Paused.";
              }
              return;
            }
            if (!("speechSynthesis" in window)) return;
            if (window.speechSynthesis.paused) {
              window.speechSynthesis.resume();
              if (speechStatus) speechStatus.textContent = "Reading aloud (yellow highlight follows each word)...";
            } else if (window.speechSynthesis.speaking) {
              window.speechSynthesis.pause();
              if (speechStatus) speechStatus.textContent = "Paused.";
            }
          });
        });
        scopeEl.querySelectorAll("[data-stop-speech]").forEach((btn) => {
          btn.addEventListener("click", () => {
            stopSpeech();
            if (speechStatus) speechStatus.textContent = "Stopped.";
          });
        });
      }

      // Wire soft female voice reader controls with exact yellow word highlighting
      const speechStatus = resultHost.querySelector("[data-speech-status]");
      const origTextBox = resultHost.querySelector("[data-original-text-box]");
      const sumTextBox = resultHost.querySelector("[data-summary-text-box]");
      const readOrigBtn = resultHost.querySelector("[data-read-original]");
      const readSumBtn = resultHost.querySelector("[data-read-summary]");
      const readPtsBtn = resultHost.querySelector("[data-read-points]");

      if (readOrigBtn) {
        readOrigBtn.addEventListener("click", () => speakText(rawOriginal, data.language || "en", speechStatus, origTextBox));
      }
      if (readSumBtn) {
        readSumBtn.addEventListener("click", () => speakText(rawSummary, data.language || "en", speechStatus, sumTextBox));
      }
      const ptsListBox = resultHost.querySelector("[data-points-list-box]");
      if (readPtsBtn) {
        readPtsBtn.addEventListener("click", () => speakText(rawPoints.join(" "), data.language || "en", speechStatus, ptsListBox));
      }
      bindPauseAndStop(resultHost);

      const LANG_LABELS = { en: "English", hi: "Hindi", te: "Telugu" };

      // Wire translation buttons for Complete Short Summary
      const trSumOut = resultHost.querySelector("[data-translate-summary-output]");
      resultHost.querySelectorAll("[data-translate-summary]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const target = btn.getAttribute("data-translate-summary");
          if (!trSumOut) return;
          stopSpeech();
          trSumOut.classList.remove("hidden");
          trSumOut.textContent = "Translating summary...";
          try {
            const resp = await fetch("/api/translate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                text: rawSummary,
                source_lang: "auto",
                target_lang: target,
              }),
            });
            const tr = await resp.json();
            if (tr.ok) {
              const translatedStr = tr.translated_text;
              activeSummaryText = translatedStr;
              activeSummaryLang = target;
              trSumOut.innerHTML = `
                <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid #e2e8f0;">
                  <strong style="font-size:0.78rem;color:#0c1e35;">${esc(LANG_LABELS[target] || target.toUpperCase())} Summary</strong>
                  <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <button type="button" class="btn btn-outline btn-sm" data-read-tr-summary>Read Aloud</button>
                    <button type="button" class="btn btn-outline btn-sm" data-pause-speech>Pause / Resume</button>
                    <button type="button" class="btn btn-outline btn-sm" data-stop-speech>Stop</button>
                  </span>
                </div>
                <div data-translated-summary-box>${esc(translatedStr)}</div>
                <div style="font-size:0.73rem;color:#64748b;margin-top:4px;">Provider: ${esc(tr.provider)}</div>
              `;
              const trBox = trSumOut.querySelector("[data-translated-summary-box]");
              const trReadBtn = trSumOut.querySelector("[data-read-tr-summary]");
              if (trReadBtn) {
                trReadBtn.addEventListener("click", () => speakText(translatedStr, target, speechStatus, trBox));
              }
              bindPauseAndStop(trSumOut);
            } else {
              trSumOut.textContent = tr.error || "Live translation is temporarily unavailable.";
            }
          } catch (_) {
            trSumOut.textContent = "Translation request failed. Please check your internet connection and try again.";
          }
        });
      });

      // Wire translation buttons for Important News Points (1 single API request joined by newlines!)
      const trPtsOut = resultHost.querySelector("[data-translate-points-output]");
      resultHost.querySelectorAll("[data-translate-points]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const target = btn.getAttribute("data-translate-points");
          if (!trPtsOut || !rawPoints.length) return;
          stopSpeech();
          trPtsOut.classList.remove("hidden");
          trPtsOut.textContent = "Translating important news points...";
          try {
            const joined = rawPoints.join("\n");
            const resp = await fetch("/api/translate", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                text: joined,
                source_lang: "auto",
                target_lang: target,
              }),
            });
            const tr = await resp.json();
            if (tr && tr.ok) {
              const lines = String(tr.translated_text || "").split(/\n+/).map((s) => s.trim()).filter(Boolean);
              const ptsSpeechText = lines.join(". ");
              activePointsText = ptsSpeechText;
              activePointsLang = target;
              const items = lines.map((line) => `<li>${esc(line)}</li>`).join("");
              trPtsOut.innerHTML = `
                <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:6px;margin-bottom:8px;padding-bottom:6px;border-bottom:1px solid #e2e8f0;">
                  <strong style="font-size:0.78rem;color:#0c1e35;">${esc(LANG_LABELS[target] || target.toUpperCase())} Points</strong>
                  <span style="display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap;">
                    <button type="button" class="btn btn-outline btn-sm" data-read-tr-points>Read Aloud</button>
                    <button type="button" class="btn btn-outline btn-sm" data-pause-speech>Pause / Resume</button>
                    <button type="button" class="btn btn-outline btn-sm" data-stop-speech>Stop</button>
                  </span>
                </div>
                <ul class="bullet-list" data-translated-points-box>${items}</ul>
                <div style="font-size:0.73rem;color:#64748b;margin-top:4px;">Provider: ${esc(tr.provider)}</div>
              `;
              const trPtsListBox = trPtsOut.querySelector("[data-translated-points-box]");
              const trReadBtn = trPtsOut.querySelector("[data-read-tr-points]");
              if (trReadBtn) {
                trReadBtn.addEventListener("click", () => speakText(lines.join(" "), target, speechStatus, trPtsListBox));
              }
              bindPauseAndStop(trPtsOut);
            } else {
              trPtsOut.textContent = (tr && tr.error) || "Live translation is temporarily unavailable.";
            }
          } catch (_) {
            trPtsOut.textContent = "Translation request failed. Please check your internet connection and try again.";
          }
        });
      });

      resultHost.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    if (form) {
      form.addEventListener("submit", async (e) => {
        e.preventDefault();
        hideError();

        const payload = {
          mode: activeMode,
          title: titleInput ? titleInput.value.trim() : "",
          text: textInput ? textInput.value.trim() : "",
          url: urlInput ? urlInput.value.trim() : "",
          language: langSelect ? langSelect.value : "en",
        };

        if (activeMode === "url" && !payload.url) {
          showError("Please enter a valid public news article URL.");
          return;
        }
        if (activeMode === "text" && payload.text.length < 20 && payload.title.length < 20) {
          showError("Please paste at least 20 characters of news article text.");
          return;
        }

        const origHtml = submitBtn.innerHTML;
        submitBtn.disabled = true;
        submitBtn.innerHTML = `<span class="spinner"></span> Analyzing...`;

        try {
          const resp = await fetch("/api/verify", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload),
          });
          const data = await resp.json();
          if (!resp.ok || !data.ok) {
            showError(data.error || "Verification could not be completed.");
            return;
          }
          renderResult(data);
        } catch (_) {
          showError("Could not reach the verification server. Please ensure the Flask app is running.");
        } finally {
          submitBtn.disabled = false;
          submitBtn.innerHTML = origHtml;
        }
      });
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-verifier-widget]").forEach(initVerifier);
  });
})();
