(() => {
  "use strict";

  const I18N = window.SOLRESOL_I18N;
  const DEFAULT_LANGUAGE = I18N.defaultLanguage;
  const LANGUAGE_STORAGE_KEY = "solresol.language";

  const DURATION_FRACTIONS = {
    "=": "1",
    "-": "1/2",
    ".": "1/4",
    ",": "1/8",
    "'": "1/16",
  };

  // RGB triplets, so CSS can use rgb(var(--note-rgb)) and rgba(var(--note-rgb), a).
  const NOTE_COLORS = {
    do: "124, 232, 255",
    re: "112, 241, 189",
    mi: "183, 240, 126",
    fa: "255, 211, 107",
    sol: "255, 173, 122",
    la: "255, 143, 217",
    si: "182, 155, 255",
  };

  const DEFAULT_TEMPO = 120;
  const TOAST_DURATION = 3400;

  const dom = {};
  const state = {
    language: DEFAULT_LANGUAGE,
    formatters: null,
    meta: null,
    sequence: [],
    tempo: DEFAULT_TEMPO,
    chordMode: "none",
    isPlaying: false,
    playback: null,
    preview: null,
    audioContext: null,
    tokenElements: [],
    activeIndex: -1,
    exporting: false,
    uploading: false,
    status: { key: "status.loading", params: {} },
    uploadStatus: null,
    toast: null,
    importInfo: null,
  };

  let toastTimer = 0;

  document.addEventListener("DOMContentLoaded", () => {
    bindDom();
    init();
  });

  // ------------------------------------------------------------------------
  // Boot
  // ------------------------------------------------------------------------

  function bindDom() {
    dom.noteCount = document.getElementById("noteCount");
    dom.noteUnit = document.getElementById("noteUnit");
    dom.restCount = document.getElementById("restCount");
    dom.restUnit = document.getElementById("restUnit");
    dom.durationLabel = document.getElementById("durationLabel");
    dom.playBtn = document.getElementById("playBtn");
    dom.stopBtn = document.getElementById("stopBtn");
    dom.demoBtn = document.getElementById("demoBtn");
    dom.clearBtn = document.getElementById("clearBtn");
    dom.exportBtn = document.getElementById("exportBtn");
    dom.sequenceView = document.getElementById("sequenceView");
    dom.emptySequence = document.getElementById("emptySequence");
    dom.tokenList = document.getElementById("tokenList");
    dom.progressFill = document.getElementById("progressFill");
    dom.nowPlaying = document.getElementById("nowPlaying");
    dom.progressPercent = document.getElementById("progressPercent");
    dom.tempoSlider = document.getElementById("tempoSlider");
    dom.tempoValue = document.getElementById("tempoValue");
    dom.chordSelect = document.getElementById("chordSelect");
    dom.pad = document.getElementById("pad");
    dom.restBtn = document.getElementById("restBtn");
    dom.dropZone = document.getElementById("dropZone");
    dom.fileInput = document.getElementById("fileInput");
    dom.uploadStatus = document.getElementById("uploadStatus");
    dom.importMeta = document.getElementById("importMeta");
    dom.commandsPanel = document.getElementById("commandsPanel");
    dom.commandList = document.getElementById("commandList");
    dom.commandCount = document.getElementById("commandCount");
    dom.languageSelect = document.getElementById("languageSelect");
    dom.toast = document.getElementById("toast");
  }

  // ------------------------------------------------------------------------
  // Localization
  // ------------------------------------------------------------------------

  function currentPack() {
    return I18N.translations[state.language] ||
      I18N.translations[DEFAULT_LANGUAGE];
  }

  function t(key, params = {}) {
    const pack = currentPack();
    let text = pack.strings[key];
    if (text === undefined) {
      const fallback = I18N.translations[DEFAULT_LANGUAGE].strings[key];
      text = fallback !== undefined ? fallback : key;
    }
    return String(text).replace(/\{(\w+)\}/g, (match, name) => {
      if (
        !Object.prototype.hasOwnProperty.call(params, name) ||
        params[name] === undefined
      ) {
        return match;
      }
      return String(params[name]);
    });
  }

  function loadLanguagePreference() {
    let language = null;
    try {
      language = window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
    } catch (error) {
      language = null;
    }
    if (language && I18N.translations[language]) {
      return language;
    }
    return DEFAULT_LANGUAGE;
  }

  function saveLanguagePreference(language) {
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, language);
    } catch (error) {
      // Local storage can be unavailable in private browsing; not fatal.
    }
  }

  function updateFormatters() {
    const locale = currentPack().locale || "en-US";
    state.formatters = {
      one: new Intl.NumberFormat(locale, {
        minimumFractionDigits: 1,
        maximumFractionDigits: 1,
      }),
      two: new Intl.NumberFormat(locale, {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }),
      integer: new Intl.NumberFormat(locale, {
        maximumFractionDigits: 0,
      }),
    };
  }

  function applyStaticTranslations() {
    for (const element of document.querySelectorAll("[data-i18n]")) {
      const key = element.getAttribute("data-i18n");
      if (key) {
        element.textContent = t(key);
      }
    }
    for (const element of document.querySelectorAll("[data-i18n-aria-label]")) {
      const key = element.getAttribute("data-i18n-aria-label");
      if (key) {
        element.setAttribute("aria-label", t(key));
      }
    }
    for (const element of document.querySelectorAll("[data-i18n-title]")) {
      const key = element.getAttribute("data-i18n-title");
      if (key) {
        element.setAttribute("title", t(key));
      }
    }

    document.title = t("meta.title");
    const description = document.querySelector('meta[name="description"]');
    if (description) {
      description.setAttribute("content", t("meta.description"));
    }
  }

  function applyLanguageChrome() {
    updateFormatters();
    dom.languageSelect.value = state.language;
    document.documentElement.lang = state.language;
    applyStaticTranslations();
  }

  function renderNowPlaying() {
    dom.nowPlaying.textContent = t(state.status.key, state.status.params);
  }

  function setNowPlaying(key, params = {}) {
    state.status = { key, params };
    renderNowPlaying();
  }

  async function changeLanguage(language) {
    if (!I18N.translations[language] || language === state.language) {
      return;
    }

    const wasPlaying = state.isPlaying;
    state.language = language;
    saveLanguagePreference(language);
    stopPlayback();
    stopPreview();
    applyLanguageChrome();

    if (wasPlaying) {
      setProgress(0);
      setNowPlaying("status.ready");
    }

    if (!state.meta) {
      renderNowPlaying();
      return;
    }

    populateChordSelect();
    buildPad();
    renderSequence();
    if (state.importInfo) {
      renderImportMeta(
        state.importInfo.fileName,
        state.importInfo.payload,
      );
    }
    renderNowPlaying();
    renderUploadStatus();
    renderToast();
    updateSequenceStats();
  }

  function handleLanguageChange() {
    changeLanguage(dom.languageSelect.value);
  }

  async function init() {
    document.body.dataset.ready = "false";
    state.language = loadLanguagePreference();
    applyLanguageChrome();
    updateSequenceStats();
    renderNowPlaying();

    try {
      const meta = await fetchJson("/api/metadata");
      state.meta = meta;
      configureControls();
      buildPad();
      bindEvents();
      loadDemo({ silent: true });
      document.body.dataset.ready = "true";
    } catch (error) {
      console.error(error);
      dom.pad.replaceChildren();
      dom.pad.append(
        make(
          "span",
          "pad-loading",
          t("pad.loadError"),
        ),
      );
      setNowPlaying("status.serverUnavailable");
      document.body.dataset.ready = "error";
      showToast(
        "toast.interfaceLoadFailed",
        "error",
        { message: error.message },
        6000,
      );
    }
  }

  function configureControls() {
    const tempoRange = Array.isArray(state.meta.tempoRange)
      ? state.meta.tempoRange
      : [20, 400];
    const minTempo = Number(tempoRange[0]) || 20;
    const maxTempo = Number(tempoRange[1]) || 400;
    const defaultTempo = Number(state.meta.defaultTempoBpm) || DEFAULT_TEMPO;

    dom.tempoSlider.min = String(minTempo);
    dom.tempoSlider.max = String(maxTempo);
    state.tempo = clamp(Math.round(defaultTempo), minTempo, maxTempo);
    dom.tempoSlider.value = String(state.tempo);
    dom.tempoValue.textContent = String(state.tempo);

    state.chordMode = state.meta.chordModes.includes("none")
      ? "none"
      : state.meta.chordModes[0] || "none";
    populateChordSelect();
  }

  function populateChordSelect() {
    dom.chordSelect.replaceChildren();
    for (const mode of state.meta.chordModes) {
      const option = document.createElement("option");
      option.value = mode;
      option.textContent = chordLabel(mode);
      dom.chordSelect.append(option);
    }
    dom.chordSelect.value = state.chordMode;
  }

  function bindEvents() {
    dom.playBtn.addEventListener("click", startPlayback);
    dom.stopBtn.addEventListener("click", () => stopPlayback({ manual: true }));
    dom.demoBtn.addEventListener("click", () => loadDemo());
    dom.clearBtn.addEventListener("click", clearSequence);
    dom.exportBtn.addEventListener("click", exportMidi);
    dom.restBtn.addEventListener("click", addRest);

    dom.tempoSlider.addEventListener("input", handleTempoInput);
    dom.chordSelect.addEventListener("change", handleChordChange);
    dom.languageSelect.addEventListener("change", handleLanguageChange);

    dom.dropZone.addEventListener("click", (event) => {
      // The hidden input lives inside the drop zone. Ignore the synthetic
      // click that bubbles back from input.click(), otherwise it would
      // recursively open the file picker.
      if (event.target === dom.fileInput) {
        return;
      }
      dom.fileInput.click();
    });
    dom.dropZone.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        dom.fileInput.click();
      }
    });
    dom.fileInput.addEventListener("change", () => {
      const file = dom.fileInput.files && dom.fileInput.files[0];
      if (file) {
        handleFile(file);
      }
    });

    for (const eventName of ["dragenter", "dragover"]) {
      dom.dropZone.addEventListener(eventName, (event) => {
        event.preventDefault();
        dom.dropZone.classList.add("is-dragover");
      });
    }

    dom.dropZone.addEventListener("dragleave", (event) => {
      if (!dom.dropZone.contains(event.relatedTarget)) {
        dom.dropZone.classList.remove("is-dragover");
      }
    });

    dom.dropZone.addEventListener("drop", (event) => {
      event.preventDefault();
      dom.dropZone.classList.remove("is-dragover");
      const file = event.dataTransfer && event.dataTransfer.files[0];
      if (file) {
        handleFile(file);
      }
    });

    // Dropping a file outside the zone must not navigate away from the app.
    for (const eventName of ["dragover", "drop"]) {
      window.addEventListener(eventName, (event) => {
        if (!hasFiles(event)) {
          return;
        }
        event.preventDefault();
        if (eventName === "drop" && !dom.dropZone.contains(event.target)) {
          showToast("toast.dropHint", "info");
        }
      });
    }
  }

  function hasFiles(event) {
    return Boolean(
      event.dataTransfer &&
      Array.from(event.dataTransfer.types || []).includes("Files"),
    );
  }

  function make(tagName, className, text) {
    const element = document.createElement(tagName);
    if (className) {
      element.className = className;
    }
    if (text !== undefined) {
      element.textContent = text;
    }
    return element;
  }

  function clamp(value, minimum, maximum) {
    return Math.min(maximum, Math.max(minimum, value));
  }

  function copyToken(token) {
    return { ...token };
  }

  function getNoteRgb(note) {
    return NOTE_COLORS[note] || "124, 232, 255";
  }

  function pluralWord(count, key) {
    const forms = currentPack().plurals[key];
    if (!Array.isArray(forms) || forms.length === 0) {
      return "";
    }

    if (state.language === "ru") {
      const mod10 = count % 10;
      const mod100 = count % 100;
      if (mod10 === 1 && mod100 !== 11) {
        return forms[0];
      }
      if (
        mod10 >= 2 &&
        mod10 <= 4 &&
        (mod100 < 10 || mod100 >= 20)
      ) {
        return forms[1] || forms[0];
      }
      return forms[2] || forms[0];
    }

    if (state.language === "en" || state.language === "de") {
      return count === 1 ? forms[0] : (forms[1] || forms[0]);
    }

    return forms[0];
  }

  function formatBeats(beats) {
    const value = Number(beats);
    if (!Number.isFinite(value)) {
      return "—";
    }
    return state.formatters
      ? state.formatters.one.format(value)
      : value.toFixed(1);
  }

  function formatSeconds(seconds) {
    const value = Number(seconds);
    if (!Number.isFinite(value)) {
      return "—";
    }
    return state.formatters
      ? state.formatters.two.format(value)
      : value.toFixed(2);
  }

  function formatInteger(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) {
      return "—";
    }
    return state.formatters
      ? state.formatters.integer.format(number)
      : String(Math.round(number));
  }

  function chordLabel(mode) {
    return currentPack().chords[mode] || mode || "—";
  }

  function durationLabelFor(marker) {
    return currentPack().durations[marker] || marker;
  }

  async function fetchJson(url, options = {}) {
    const response = await fetch(url, options);
    let payload = null;
    try {
      payload = await response.json();
    } catch (error) {
      payload = null;
    }
    if (!response.ok) {
      throw new Error(
        (payload && payload.error) || ("HTTP " + response.status),
      );
    }
    return payload;
  }

  async function responseError(response) {
    try {
      const payload = await response.json();
      if (payload && payload.error) {
        return payload.error;
      }
    } catch (error) {
      // fall through to the generic HTTP message
    }
    return "HTTP " + response.status;
  }

  // ------------------------------------------------------------------------
  // Symbol pad
  // ------------------------------------------------------------------------

  function buildPad() {
    const meta = state.meta;
    dom.pad.replaceChildren();

    const corner = make("div", "pad-corner");
    corner.setAttribute("aria-hidden", "true");
    dom.pad.append(corner);

    for (const duration of meta.durations) {
      const header = make("div", "pad-col");
      header.title = `${duration.marker} — ${durationLabelFor(duration.marker)}`;
      header.append(
        make("span", "pad-col-symbol", duration.marker),
        make(
          "span",
          "pad-col-frac",
          DURATION_FRACTIONS[duration.marker] || String(duration.beats),
        ),
      );
      dom.pad.append(header);
    }

    const byKey = new Map(
      meta.lexicon.map((token) => [`${token.note}${token.dur}`, token]),
    );

    for (const note of meta.notes) {
      const rgb = getNoteRgb(note.name);
      const rowHead = make("div", "pad-rowhead");
      rowHead.style.setProperty("--note-rgb", rgb);
      rowHead.append(
        make("span", "pad-row-note", note.name),
        make("span", "pad-row-midi", String(note.midi)),
      );
      dom.pad.append(rowHead);

      for (const duration of meta.durations) {
        const token = byKey.get(`${note.name}${duration.marker}`);
        if (!token) {
          console.error(
            "Missing lexicon entry",
            note.name + duration.marker,
          );
          continue;
        }

        const button = make("button", "symbol-btn");
        button.type = "button";
        button.dataset.token = token.raw;
        button.dataset.note = token.note;
        button.dataset.duration = token.dur;
        button.style.setProperty("--note-rgb", rgb);
        const label = `${token.raw} — ${token.meaning} · ${durationLabelFor(token.dur)}`;
        button.title = label;
        button.setAttribute("aria-label", label);
        button.append(
          make("span", "sym", token.raw),
          make("span", "word", token.meaning),
        );
        button.addEventListener("click", () => addTokenFromPad(token));
        dom.pad.append(button);
      }
    }
  }

  // ------------------------------------------------------------------------
  // Sequence rendering
  // ------------------------------------------------------------------------

  function renderSequence() {
    const fragment = document.createDocumentFragment();
    state.activeIndex = -1;

    state.sequence.forEach((token, index) => {
      const chip = make(
        "div",
        "token-chip" + (token.isRest ? " is-rest" : ""),
      );
      chip.dataset.index = String(index);
      chip.setAttribute("role", "listitem");

      if (!token.isRest) {
        chip.style.setProperty("--note-rgb", getNoteRgb(token.note));
        chip.title = `${token.raw} — ${token.meaning}`;
      } else {
        chip.title = t("rest.title", { beats: formatBeats(token.beats) });
      }

      const body = make("div", "token-body");
      const symbol = make("span", "token-symbol");
      const meaning = make("span", "token-meaning");

      if (token.isRest) {
        symbol.textContent = "·";
        meaning.textContent = t("rest.chip");
      } else {
        symbol.textContent = token.raw;
        meaning.textContent = token.meaning;
      }
      body.append(symbol, meaning);

      const remove = make("button", "token-remove", "×");
      remove.type = "button";
      const itemLabel = token.isRest
        ? `${t("rest.chip")} ${formatBeats(token.beats)}`
        : `${token.raw} ${token.meaning}`;
      remove.setAttribute("aria-label", t("remove.item", { item: itemLabel }));
      remove.addEventListener("click", () => removeTokenAt(index));

      chip.append(body, remove);
      fragment.append(chip);
    });

    dom.tokenList.replaceChildren(fragment);
    state.tokenElements = Array.from(dom.tokenList.children);
    const isEmpty = state.sequence.length === 0;
    dom.emptySequence.hidden = !isEmpty;
    dom.tokenList.hidden = isEmpty;

    updateSequenceStats();
  }

  function updateSequenceStats() {
    const notes = state.sequence.filter((token) => !token.isRest);
    const rests = state.sequence.filter((token) => token.isRest);
    const totalBeats = state.sequence.reduce(
      (sum, token) => sum + (Number(token.beats) || 0),
      0,
    );
    const seconds = totalBeats * 60 / state.tempo;

    dom.noteCount.textContent = formatInteger(notes.length);
    dom.noteUnit.textContent = pluralWord(notes.length, "notes");
    dom.restCount.textContent = formatInteger(rests.length);
    dom.restUnit.textContent = pluralWord(rests.length, "rests");
    dom.durationLabel.textContent = state.formatters
      ? state.formatters.one.format(seconds)
      : seconds.toFixed(1);

    updateTransport();
  }

  function updateTransport() {
    const hasNotes = state.sequence.some((token) => !token.isRest);
    dom.playBtn.disabled = state.isPlaying || !hasNotes;
    dom.stopBtn.disabled = !state.isPlaying;
    dom.exportBtn.disabled = !hasNotes || state.exporting;
    dom.clearBtn.disabled = state.sequence.length === 0;
    document.body.dataset.playing = state.isPlaying ? "true" : "false";
  }

  function setProgress(progress) {
    const value = clamp(Number(progress) || 0, 0, 1);
    dom.progressFill.style.transform = `scaleX(${value})`;
    dom.progressPercent.textContent = `${Math.round(value * 100)}%`;
  }

  function scrollSequenceToEnd() {
    dom.sequenceView.scrollTop = dom.sequenceView.scrollHeight;
  }

  function setActiveToken(index) {
    if (index === state.activeIndex) {
      return;
    }
    const previous = state.tokenElements[state.activeIndex];
    if (previous) {
      previous.classList.remove("is-playing");
    }
    const next = state.tokenElements[index];
    if (next) {
      next.classList.add("is-playing");
      const view = dom.sequenceView;
      const top = next.offsetTop;
      const bottom = top + next.offsetHeight;
      if (top < view.scrollTop) {
        view.scrollTop = Math.max(0, top - 8);
      } else if (bottom > view.scrollTop + view.clientHeight) {
        view.scrollTop = bottom - view.clientHeight + 8;
      }
    }
    state.activeIndex = index;
  }

  function renderToast() {
    if (!state.toast) {
      return;
    }
    dom.toast.textContent = t(state.toast.key, state.toast.params);
    dom.toast.dataset.kind = state.toast.kind;
  }

  function showToast(
    key,
    kind = "info",
    params = {},
    duration = TOAST_DURATION,
  ) {
    window.clearTimeout(toastTimer);
    state.toast = { key, kind, params, visible: true };
    renderToast();
    dom.toast.classList.add("is-visible");
    toastTimer = window.setTimeout(() => {
      if (state.toast) {
        state.toast.visible = false;
      }
      dom.toast.classList.remove("is-visible");
    }, duration);
  }

  function renderUploadStatus() {
    const status = state.uploadStatus;
    if (!status) {
      dom.uploadStatus.hidden = true;
      dom.uploadStatus.className = "upload-status";
      dom.uploadStatus.textContent = "";
      return;
    }
    dom.uploadStatus.hidden = false;
    dom.uploadStatus.className = "upload-status is-" + status.kind;
    dom.uploadStatus.textContent = t(status.key, status.params);
  }

  function showUploadStatus(key, kind, params = {}) {
    state.uploadStatus = { key, kind, params };
    renderUploadStatus();
  }

  function hideUploadStatus() {
    state.uploadStatus = null;
    renderUploadStatus();
  }

  // ------------------------------------------------------------------------
  // Editing
  // ------------------------------------------------------------------------

  function addTokenFromPad(token) {
    if (!state.meta) {
      return;
    }
    stopPlayback();
    state.sequence.push(copyToken(token));
    renderSequence();
    setProgress(0);
    setNowPlaying("status.bufferChanged");
    scrollSequenceToEnd();
    previewToken(token);
  }

  function addRest() {
    if (!state.meta) {
      return;
    }
    stopPlayback();
    stopPreview();
    state.sequence.push({
      isRest: true,
      raw: "·",
      meaning: "PAUSE",
      durName: "rest",
      beats: Number(state.meta.restBeats) || 1.0,
    });
    renderSequence();
    setProgress(0);
    setNowPlaying("status.bufferChanged");
    scrollSequenceToEnd();
  }

  function removeTokenAt(index) {
    if (index < 0 || index >= state.sequence.length) {
      return;
    }
    stopPlayback();
    stopPreview();
    state.sequence.splice(index, 1);
    renderSequence();
    setProgress(0);
    setNowPlaying("status.bufferChanged");
  }

  function loadDemo(options = {}) {
    if (!state.meta) {
      return;
    }
    stopPlayback();
    stopPreview();
    state.sequence = state.meta.demo.tokens.map(copyToken);
    setTempo(Number(state.meta.defaultTempoBpm) || DEFAULT_TEMPO);
    setChordMode("none");
    resetImportDisplay();
    dom.sequenceView.scrollTop = 0;
    renderSequence();
    setProgress(0);
    setNowPlaying("status.demoLoaded");
    if (!options.silent) {
      showToast("toast.demoLoaded", "success");
    }
  }

  function clearSequence() {
    stopPlayback();
    stopPreview();
    state.sequence = [];
    renderSequence();
    setProgress(0);
    setNowPlaying("status.bufferCleared");
  }

  function resetImportDisplay() {
    hideUploadStatus();
    state.importInfo = null;
    dom.importMeta.hidden = true;
    dom.importMeta.replaceChildren();
    dom.commandsPanel.hidden = true;
    dom.commandList.replaceChildren();
    dom.commandCount.textContent = "0";
    dom.fileInput.value = "";
    dom.dropZone.classList.remove("is-dragover");
  }

  function setTempo(value) {
    const tempoRange = Array.isArray(state.meta.tempoRange)
      ? state.meta.tempoRange
      : [20, 400];
    state.tempo = clamp(
      Math.round(Number(value) || DEFAULT_TEMPO),
      Number(tempoRange[0]) || 20,
      Number(tempoRange[1]) || 400,
    );
    dom.tempoSlider.value = String(state.tempo);
    dom.tempoValue.textContent = String(state.tempo);
  }

  function setChordMode(mode) {
    state.chordMode = state.meta.chordModes.includes(mode) ? mode : "none";
    dom.chordSelect.value = state.chordMode;
  }

  function handleTempoInput() {
    const value = Number(dom.tempoSlider.value);
    if (state.isPlaying) {
      stopPlayback();
    }
    state.tempo = value;
    dom.tempoValue.textContent = String(value);
    updateSequenceStats();
    setProgress(0);
    setNowPlaying("status.tempoChanged");
  }

  function handleChordChange() {
    if (state.isPlaying) {
      stopPlayback();
    }
    state.chordMode = dom.chordSelect.value;
    setProgress(0);
    setNowPlaying("status.chordChanged", {
      chord: chordLabel(state.chordMode),
    });
  }

  // ------------------------------------------------------------------------
  // Audio playback
  // ------------------------------------------------------------------------

  function ensureAudio() {
    if (!state.audioContext || state.audioContext.state === "closed") {
      const AudioContextClass =
        window.AudioContext || window.webkitAudioContext;
      if (!AudioContextClass) {
        throw new Error(t("error.webAudioUnsupported"));
      }
      state.audioContext = new AudioContextClass();
    }
    if (state.audioContext.state === "suspended") {
      state.audioContext.resume().catch(() => {});
    }
    return state.audioContext;
  }

  function getChordOffsets() {
    if (!state.meta || !state.meta.chordOffsets) {
      return [0];
    }
    const offsets = state.meta.chordOffsets[state.chordMode];
    return Array.isArray(offsets) && offsets.length ? offsets : [0];
  }

  function createVoice(ctx, destination, midiNote, startTime, duration) {
    if (!Number.isFinite(duration) || duration <= 0.005) {
      return [];
    }

    const frequency = 440 * Math.pow(2, (midiNote - 69) / 12);
    const end = startTime + duration;
    const attack = Math.min(0.02, duration * 0.2);
    const release = Math.min(0.09, duration * 0.35);
    const releaseStart = Math.max(startTime + attack, end - release);
    const decayEnd = Math.min(releaseStart, startTime + attack + 0.12);

    const envelope = ctx.createGain();
    envelope.connect(destination);
    const gain = envelope.gain;
    gain.setValueAtTime(0.0001, startTime);
    gain.linearRampToValueAtTime(0.38, startTime + attack);
    gain.exponentialRampToValueAtTime(0.22, decayEnd);
    if (releaseStart > decayEnd + 0.002) {
      gain.setValueAtTime(0.22, releaseStart);
    }
    gain.exponentialRampToValueAtTime(0.0001, end + 0.005);

    const specs = [
      { type: "triangle", frequency, level: 0.52 },
      { type: "sine", frequency: frequency * 2, level: 0.14 },
      { type: "sine", frequency: frequency * 0.5, level: 0.07 },
    ];

    const sources = [];
    for (const spec of specs) {
      const oscillator = ctx.createOscillator();
      const voiceGain = ctx.createGain();
      oscillator.type = spec.type;
      oscillator.frequency.setValueAtTime(spec.frequency, startTime);
      voiceGain.gain.setValueAtTime(spec.level, startTime);
      oscillator.connect(voiceGain);
      voiceGain.connect(envelope);
      oscillator.start(startTime);
      oscillator.stop(end + 0.03);
      sources.push(oscillator);
    }
    return sources;
  }

  function previewToken(token) {
    if (!token || token.isRest || !Number.isFinite(token.midi)) {
      return;
    }

    stopPreview();
    try {
      const ctx = ensureAudio();
      const offsets = getChordOffsets();
      const master = ctx.createGain();
      master.gain.value = 0.58 / Math.sqrt(Math.max(1, offsets.length));
      master.connect(ctx.destination);

      const duration = Math.max(0.06, token.beats * 60 / state.tempo);
      const startTime = ctx.currentTime + 0.035;
      const sources = [];
      for (const offset of offsets) {
        const pitch = token.midi + offset;
        if (pitch <= 127) {
          sources.push(...createVoice(ctx, master, pitch, startTime, duration));
        }
      }

      const timeoutId = window.setTimeout(() => {
        if (state.preview && state.preview.master === master) {
          state.preview = null;
          try {
            master.disconnect();
          } catch (error) {
            // already disconnected
          }
        }
      }, (duration + 0.25) * 1000);

      state.preview = { master, sources, timeoutId };
    } catch (error) {
      showToast(
        "toast.audioPreviewFailed",
        "error",
        { message: error.message },
      );
    }
  }

  function stopPreview() {
    const preview = state.preview;
    if (!preview) {
      return;
    }
    state.preview = null;
    window.clearTimeout(preview.timeoutId);
    try {
      const ctx = state.audioContext;
      if (ctx) {
        const now = ctx.currentTime;
        preview.master.gain.cancelScheduledValues(now);
        preview.master.gain.setValueAtTime(preview.master.gain.value, now);
        preview.master.gain.linearRampToValueAtTime(0, now + 0.05);
        for (const source of preview.sources) {
          try {
            source.stop(now + 0.07);
          } catch (error) {
            // the source may have already ended
          }
        }
        window.setTimeout(() => {
          try {
            preview.master.disconnect();
          } catch (error) {
            // already disconnected
          }
        }, 170);
      }
    } catch (error) {
      // audio cleanup is best-effort
    }
  }

  function startPlayback() {
    if (state.isPlaying || !state.meta) {
      return;
    }
    if (!state.sequence.some((token) => !token.isRest)) {
      showToast("toast.addNote", "info");
      return;
    }

    stopPreview();

    let ctx;
    try {
      ctx = ensureAudio();
    } catch (error) {
      showToast(
        "toast.audioPlayFailed",
        "error",
        { message: error.message },
      );
      return;
    }

    const offsets = getChordOffsets();
    const secondsPerBeat = 60 / state.tempo;
    const startTime = ctx.currentTime + 0.08;
    const master = ctx.createGain();
    master.gain.value = 0.6 / Math.sqrt(Math.max(1, offsets.length));
    master.connect(ctx.destination);

    const sources = [];
    const ranges = [];
    let cursor = 0;

    try {
      for (const token of state.sequence) {
        const duration = Number(token.beats) * secondsPerBeat;
        ranges.push({ start: cursor, end: cursor + duration });

        if (!token.isRest && Number.isFinite(token.midi)) {
          for (const offset of offsets) {
            const pitch = token.midi + offset;
            if (pitch <= 127) {
              sources.push(
                ...createVoice(
                  ctx,
                  master,
                  pitch,
                  startTime + cursor,
                  duration,
                ),
              );
            }
          }
        }
        cursor += duration;
      }
    } catch (error) {
      for (const source of sources) {
        try {
          source.stop();
        } catch (stopError) {
          // ignore cleanup failure
        }
      }
      try {
        master.disconnect();
      } catch (disconnectError) {
        // ignore cleanup failure
      }
      showToast(
        "toast.audioPlayFailed",
        "error",
        { message: error.message },
      );
      return;
    }

    if (cursor <= 0) {
      try {
        master.disconnect();
      } catch (error) {
        // nothing to disconnect
      }
      return;
    }

    const playback = {
      master,
      sources,
      ranges,
      audioStart: startTime,
      totalSeconds: cursor,
      rafId: 0,
    };
    state.playback = playback;
    state.isPlaying = true;
    state.activeIndex = -1;
    updateTransport();
    setProgress(0);
    setNowPlaying("status.playing");

    if (ctx.state === "suspended") {
      ctx.resume().catch(() => {
        if (state.playback === playback) {
          stopPlayback({ manual: true });
          showToast("toast.audioBlocked", "error");
        }
      });
    }

    const tick = () => {
      if (state.playback !== playback) {
        return;
      }

      const elapsed = ctx.currentTime - playback.audioStart;
      const progress = clamp(elapsed / playback.totalSeconds, 0, 1);
      setProgress(progress);

      let active = -1;
      if (elapsed >= 0 && elapsed < playback.totalSeconds) {
        for (let index = 0; index < playback.ranges.length; index += 1) {
          const range = playback.ranges[index];
          if (elapsed >= range.start && elapsed < range.end) {
            active = index;
            break;
          }
        }
      }
      setActiveToken(active);

      if (elapsed >= playback.totalSeconds) {
        finishPlayback(playback);
        return;
      }
      playback.rafId = window.requestAnimationFrame(tick);
    };

    playback.rafId = window.requestAnimationFrame(tick);
  }

  function finishPlayback(playback) {
    if (state.playback !== playback) {
      return;
    }

    window.cancelAnimationFrame(playback.rafId);
    state.playback = null;
    state.isPlaying = false;
    setActiveToken(-1);
    setProgress(1);
    updateTransport();
    setNowPlaying("status.transmissionComplete");

    window.setTimeout(() => {
      try {
        playback.master.disconnect();
      } catch (error) {
        // already disconnected
      }
    }, 300);

    window.setTimeout(() => {
      if (
        !state.isPlaying &&
        state.status.key === "status.transmissionComplete"
      ) {
        setProgress(0);
        setNowPlaying("status.ready");
      }
    }, 1800);
  }

  function stopPlayback(options = {}) {
    const playback = state.playback;
    if (!playback) {
      return;
    }

    window.cancelAnimationFrame(playback.rafId);
    state.playback = null;
    state.isPlaying = false;
    setActiveToken(-1);
    updateTransport();

    try {
      const ctx = state.audioContext;
      if (ctx) {
        const now = ctx.currentTime;
        playback.master.gain.cancelScheduledValues(now);
        playback.master.gain.setValueAtTime(playback.master.gain.value, now);
        playback.master.gain.linearRampToValueAtTime(0, now + 0.06);
        for (const source of playback.sources) {
          try {
            source.stop(now + 0.08);
          } catch (error) {
            // the source may have already ended
          }
        }
        window.setTimeout(() => {
          try {
            playback.master.disconnect();
          } catch (error) {
            // already disconnected
          }
        }, 220);
      }
    } catch (error) {
      // audio cleanup is best-effort
    }

    if (options.manual) {
      setProgress(0);
      setNowPlaying("status.stopped");
    }
  }

  // ------------------------------------------------------------------------
  // Export
  // ------------------------------------------------------------------------

  async function exportMidi() {
    if (state.exporting) {
      return;
    }
    if (!state.sequence.some((token) => !token.isRest)) {
      showToast("toast.addNoteExport", "info");
      return;
    }

    state.exporting = true;
    updateTransport();

    try {
      const tokens = state.sequence.map((token) => (
        token.isRest
          ? { isRest: true, beats: token.beats }
          : { note: token.note, dur: token.dur }
      ));

      const response = await fetch("/api/export-midi", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          tokens,
          tempoBpm: state.tempo,
          chordMode: state.chordMode,
        }),
      });

      if (!response.ok) {
        throw new Error(await responseError(response));
      }

      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "solresol_sequence.mid";
      link.style.display = "none";
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1500);
      showToast("toast.exportReady", "success");
    } catch (error) {
      showToast(
        "toast.exportFailed",
        "error",
        { message: error.message },
      );
    } finally {
      state.exporting = false;
      updateTransport();
    }
  }

  // ------------------------------------------------------------------------
  // Import
  // ------------------------------------------------------------------------

  async function handleFile(file) {
    if (state.uploading) {
      return;
    }

    const name = file.name || "signal.mid";
    const lowerName = name.toLowerCase();
    if (!lowerName.endsWith(".mid") && !lowerName.endsWith(".midi")) {
      showUploadStatus("upload.extension", "error");
      showToast("toast.chooseMidi", "error");
      dom.fileInput.value = "";
      return;
    }

    const maxBytes = Number(state.meta.maxUploadBytes) || 5 * 1024 * 1024;
    if (file.size === 0) {
      showUploadStatus("upload.empty", "error");
      showToast("toast.fileEmpty", "error");
      dom.fileInput.value = "";
      return;
    }
    if (file.size > maxBytes) {
      const megabytes = Math.round(maxBytes / (1024 * 1024));
      showUploadStatus(
        "upload.tooLarge",
        "error",
        { megabytes },
      );
      showToast(
        "toast.fileTooLarge",
        "error",
        { megabytes },
      );
      dom.fileInput.value = "";
      return;
    }

    state.uploading = true;
    stopPlayback();
    stopPreview();
    state.importInfo = null;
    dom.importMeta.hidden = true;
    dom.importMeta.replaceChildren();
    dom.commandsPanel.hidden = true;
    dom.commandList.replaceChildren();
    dom.commandCount.textContent = "0";
    showUploadStatus(
      "upload.parsing",
      "loading",
      { filename: name },
    );

    try {
      const bytes = await file.arrayBuffer();
      const response = await fetch("/api/decode-midi", {
        method: "POST",
        headers: { "Content-Type": "application/octet-stream" },
        body: bytes,
      });

      if (!response.ok) {
        throw new Error(await responseError(response));
      }

      const payload = await response.json();
      if (!payload || !Array.isArray(payload.tokens)) {
        throw new Error(t("upload.unexpected"));
      }
      applyImportedMidi(name, payload);
    } catch (error) {
      showUploadStatus(
        "upload.error",
        "error",
        { message: error.message },
      );
      showToast(
        "toast.importFailed",
        "error",
        { message: error.message },
        5200,
      );
    } finally {
      state.uploading = false;
      dom.fileInput.value = "";
    }
  }

  function applyImportedMidi(fileName, payload) {
    const info = payload.info || {};
    const tempoRange = Array.isArray(state.meta.tempoRange)
      ? state.meta.tempoRange
      : [20, 400];
    const importedTempo = Number(info.tempoBpm);
    const effectiveTempo = Number.isFinite(importedTempo) && importedTempo > 0
      ? importedTempo
      : DEFAULT_TEMPO;
    const roundedTempo = Math.round(effectiveTempo);
    const clampedTempo = clamp(
      roundedTempo,
      Number(tempoRange[0]) || 20,
      Number(tempoRange[1]) || 400,
    );

    let warningKey = null;
    if (clampedTempo !== roundedTempo) {
      warningKey = "toast.tempoClamped";
    }

    const allowedModes = new Set(state.meta.chordModes);
    let importedChord = payload.chordMode || "none";
    if (!allowedModes.has(importedChord)) {
      warningKey = importedChord === "mixed"
        ? "toast.mixedChords"
        : "toast.unknownChord";
      importedChord = "none";
    }

    state.sequence = payload.tokens.map(copyToken);
    setTempo(clampedTempo);
    setChordMode(importedChord);
    dom.sequenceView.scrollTop = 0;
    state.importInfo = { fileName, payload };
    renderSequence();
    renderImportMeta(fileName, payload);
    renderCommands(payload.commands);
    setProgress(0);
    setNowPlaying("status.fileLoaded");
    showUploadStatus("upload.success", "success");

    if (warningKey) {
      showToast(warningKey, "info", {}, 6000);
    }
  }

  function addMetaItem(container, label, value, wide = false) {
    const item = make("div", "meta-item" + (wide ? " is-wide" : ""));
    item.append(
      make("span", "", label),
      make("strong", "", value),
    );
    container.append(item);
  }

  function renderImportMeta(fileName, payload) {
    const info = payload.info || {};
    const grid = make("div", "meta-grid");

    addMetaItem(grid, t("meta.file"), fileName, true);
    addMetaItem(
      grid,
      t("meta.format"),
      t("meta.formatValue", {
        format: info.format ?? "?",
        tracks: info.trackCount ?? "?",
        ppqn: info.ppqn ?? "?",
      }),
    );

    let tempoText = t("meta.tempoDefault");
    if (Number.isFinite(Number(info.tempoBpm)) && Number(info.tempoBpm) > 0) {
      tempoText = t("meta.tempoValue", {
        bpm: Math.round(Number(info.tempoBpm)),
      });
    }
    addMetaItem(grid, t("meta.tempo"), tempoText);
    addMetaItem(
      grid,
      t("meta.duration"),
      `${formatSeconds(info.durationSeconds)} ${t("unit.seconds")}`,
    );
    addMetaItem(
      grid,
      t("meta.notesRests"),
      `${formatInteger(info.noteCount ?? 0)} / ${formatInteger(info.restCount ?? 0)}`,
    );
    addMetaItem(grid, t("meta.chord"), chordLabel(payload.chordMode));

    dom.importMeta.replaceChildren(grid);
    dom.importMeta.hidden = false;
  }

  function renderCommands(commands) {
    if (!Array.isArray(commands) || commands.length === 0) {
      dom.commandsPanel.hidden = true;
      dom.commandList.replaceChildren();
      dom.commandCount.textContent = "0";
      return;
    }

    const fragment = document.createDocumentFragment();
    commands.forEach((command, index) => {
      const item = make("li", "command-item");
      const number = make(
        "span",
        "command-number",
        String(index + 1).padStart(2, "0"),
      );
      const content = make("div", "command-content");
      const tokenString = command.tokenString || "";
      const english = command.english ||
        (Array.isArray(command.words) ? command.words.join(" ") : "");
      content.append(
        make("span", "command-tokens", tokenString),
        make("span", "command-english", english),
      );
      item.append(number, content);
      fragment.append(item);
    });

    dom.commandList.replaceChildren(fragment);
    dom.commandCount.textContent = String(commands.length);
    dom.commandsPanel.hidden = false;
  }
})();
