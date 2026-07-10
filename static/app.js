/* =============================================================
   OPTION SCANNER â€" Frontend Application
   Pure vanilla JS  •  No frameworks
   ============================================================= */

(function () {
  'use strict';

  // â"€â"€ State â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  const state = {
    results: [],
    filteredResults: [],
    calendarResults: [],
    filteredCalendarResults: [],
    activeTab: 'singles',
    watchlist: [],
    settings: {
      refresh_interval: 60,
      min_dte: 0,
      max_dte: 60,
      min_score: 0,
      max_premium: null,
      option_type: 'all',
      use_dynamic_watchlist: false,
      dynamic_watchlist_plate: 'US.LIST20763',
      dynamic_watchlist_limit: 12,
    },
    sort: { key: 'score', dir: 'desc' },
    countdown: 0,
    countdownTimer: null,
    refreshTimer: null,
    connected: false,
    marketOpen: false,
    lastScan: null,
    scanning: false,
    expandedRows: new Set(),
    showGapFills: false,
    showPrediction: false,
    lastLoadedCandles: null,
    youtubeResults: [],
    filteredYoutubeResults: [],
    youtubeVideoTitle: "",
    youtubeVideoUrl: "",
    youtubeTickers: [],
    _lastSinglesHash: '',
    _lastCalendarHash: '',
    _lastTopPicksHash: '',
    _lastCalTopPicksHash: '',
    _initialLoadDone: false,
    _tvWidgetTicker: null,
  };

  // â"€â"€ DOM Cache â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  const $ = (sel) => document.querySelector(sel);
  const $$ = (sel) => document.querySelectorAll(sel);

  const dom = {
    statusDot:        $('#statusDot'),
    statusText:       $('#statusText'),
    marketBadge:      $('#marketBadge'),
    countdownValue:   $('#countdownValue'),
    scanNowBtn:       $('#scanNowBtn'),
    topPicksGrid:     $('#topPicksGrid'),
    topPicksCount:    $('#topPicksCount'),
    watchlistBar:     $('#watchlistBar'),
    watchlistAddBtn:  $('#watchlistAddBtn'),
    watchlistInputWrap: $('#watchlistInputWrap'),
    watchlistInput:   $('#watchlistInput'),
    watchlistConfirmBtn: $('#watchlistConfirmBtn'),
    watchlistModeToggle: $('#watchlistModeToggle'),
    dynamicWatchlistConfig: $('#dynamicWatchlistConfig'),
    dynamicWatchlistSector: $('#dynamicWatchlistSector'),
    dynamicWatchlistLimit:  $('#dynamicWatchlistLimit'),
    typeToggle:       $('#typeToggle'),
    filterMinDTE:     $('#filterMinDTE'),
    filterMaxDTE:     $('#filterMaxDTE'),
    filterMinScore:   $('#filterMinScore'),
    minScoreValue:    $('#minScoreValue'),
    filterMaxPremium: $('#filterMaxPremium'),
    filterRefreshInterval: $('#filterRefreshInterval'),
    resultsTable:     $('#resultsTable'),
    resultsBody:      $('#resultsBody'),
    resultsCount:     $('#resultsCount'),
    lastScanInfo:     $('#lastScanInfo'),
    emptyState:       $('#emptyState'),
    tableWrap:        $('#tableWrap'),
    calendarTopPicksGrid: $('#calendarTopPicksGrid'),
    calendarSection:  $('#calendarSection'),
    calendarTable:    $('#calendarTable'),
    calendarBody:     $('#calendarBody'),
    calendarCount:    $('#calendarCount'),
    toastContainer:   $('#toastContainer'),
    marketScannerSection: $('#marketScannerSection'),
    scannerSectorSelect:  $('#scannerSectorSelect'),
    scannerSortSelect:    $('#scannerSortSelect'),
    runMarketScanBtn:     $('#runMarketScanBtn'),
    marketScannerBody:    $('#marketScannerBody'),
    chartDrawer:          $('#chartDrawer'),
    chartTicker:          $('#chartTicker'),
    chartCloseBtn:        $('#chartCloseBtn'),
    timeframeSelector:    $('#timeframeSelector'),
    candleChart:          $('#candleChart'),
    volumeChart:          $('#volumeChart'),
    toggleGapFillsBtn:    $('#toggleGapFillsBtn'),
    togglePredictionBtn:   $('#togglePredictionBtn'),
    youtubeSection:       $('#youtubeSection'),
    faqSection:           $('#faqSection'),
    youtubeTable:         $('#youtubeTable'),
    youtubeBody:          $('#youtubeBody'),
    youtubeCount:         $('#youtubeCount'),
    youtubeVideoTitle:    $('#youtubeVideoTitle'),
    youtubeVideoLink:     $('#youtubeVideoLink'),
    youtubeTickersFound:  $('#youtubeTickersFound'),
  };

  // â"€â"€ Utilities â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function fmt(n, d = 2) {
    if (n == null || isNaN(n)) return 'â€"';
    return Number(n).toFixed(d);
  }
  function fmtInt(n) {
    if (n == null || isNaN(n)) return 'â€"';
    return Number(n).toLocaleString();
  }
  function fmtPct(n) {
    if (n == null || isNaN(n)) return 'â€"';
    return (n * 100).toFixed(1) + '%';
  }
  function fmtPctRaw(n) {
    if (n == null || isNaN(n)) return 'â€"';
    return n.toFixed(0) + '%';
  }
  function gradeClass(grade) {
    if (!grade) return 'grade-f';
    const g = grade.replace('+', '').replace('-', '').toUpperCase();
    if (g === 'A') return 'grade-a';
    if (g === 'B') return 'grade-b';
    if (g === 'C') return 'grade-c';
    if (g === 'D') return 'grade-d';
    return 'grade-f';
  }
  function timeAgo(ts) {
    if (!ts) return 'â€"';
    const d = new Date(ts);
    const diff = Math.floor((Date.now() - d.getTime()) / 1000);
    if (diff < 5) return 'just now';
    if (diff < 60) return diff + 's ago';
    if (diff < 3600) return Math.floor(diff / 60) + 'm ago';
    if (diff < 86400) return Math.floor(diff / 3600) + 'h ago';
    return d.toLocaleDateString();
  }

  // Fast data fingerprint â€" avoids serializing entire DOM to compare innerHTML
  function dataFingerprint(arr, keys) {
    if (!arr || arr.length === 0) return '0';
    let h = arr.length;
    for (let i = 0; i < arr.length; i++) {
      const r = arr[i];
      for (let k = 0; k < keys.length; k++) {
        const v = r[keys[k]];
        if (typeof v === 'number') h = (h * 31 + (v * 1000 | 0)) | 0;
        else if (typeof v === 'string') {
          for (let c = 0; c < v.length; c++) h = (h * 31 + v.charCodeAt(c)) | 0;
        }
      }
    }
    return String(h);
  }

  // â"€â"€ Toast Notifications â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function toast(msg, type = 'info') {
    const el = document.createElement('div');
    el.className = `toast ${type}`;
    const icons = {
      success: 'âœ"',
      error: '✕',
      info: 'ℹ',
    };
    el.innerHTML = `<span>${icons[type] || 'ℹ'}</span> <span>${msg}</span>`;
    dom.toastContainer.appendChild(el);
    setTimeout(() => {
      el.style.opacity = '0';
      el.style.transform = 'translateY(10px)';
      el.style.transition = '0.3s ease';
      setTimeout(() => el.remove(), 350);
    }, 3500);
  }

  // â"€â"€ LocalStorage Persistence â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function loadPrefs() {
    try {
      const saved = JSON.parse(localStorage.getItem('optionscanner_prefs'));
      if (saved) {
        if (saved.sort) state.sort = saved.sort;
        if (saved.settings) Object.assign(state.settings, saved.settings);
      }
    } catch (_) {}
  }
  function savePrefs() {
    try {
      localStorage.setItem('optionscanner_prefs', JSON.stringify({
        sort: state.sort,
        settings: state.settings,
      }));
    } catch (_) {}
  }

  // â"€â"€ API Layer â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  async function api(path, opts = {}) {
    try {
      const res = await fetch(path, {
        headers: { 'Content-Type': 'application/json' },
        ...opts,
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    } catch (err) {
      console.error(`API ${path}:`, err);
      return null;
    }
  }

  const SCAN_PROGRESS_ROW = (colspan) => `<tr><td colspan="${colspan}" style="text-align: center; color: var(--text-muted); padding: 30px;"><span style="display:inline-block; animation: status-pulse 1.5s infinite; width:8px; height:8px; background:var(--cyan); border-radius:50%; margin-right:8px;"></span> Background scan in progress...</td></tr>`;

  async function fetchScanResults() {
    const data = await api('/api/scan');
    if (data) {
      state.results = data.results || [];
      state.lastScan = data.last_scan || null;
      updateConnectionStatus(
        data.connection_status === 'connected' || data.status === 'ok'
      );
      // First scan still running server-side: show progress and poll
      if (data.scan_in_progress && state.results.length === 0) {
        if (dom.resultsBody) dom.resultsBody.innerHTML = SCAN_PROGRESS_ROW(18);
        setTimeout(() => {
          fetchScanResults().then(() => applyFiltersAndRender());
        }, 2000);
      }
    } else {
      updateConnectionStatus(false);
    }
    return data;
  }

  async function fetchCalendarResults() {
    const data = await api('/api/scan/calendars');
    if (data) {
      state.calendarResults = data.results || [];
      if (data.scan_in_progress && state.calendarResults.length === 0) {
        if (dom.calendarBody) dom.calendarBody.innerHTML = SCAN_PROGRESS_ROW(14);
        setTimeout(() => {
          fetchCalendarResults().then(() => applyFiltersAndRender());
        }, 2000);
      }
    }
    return data;
  }

  async function fetchWatchlist() {
    const data = await api('/api/watchlist');
    if (data && data.tickers) {
      state.watchlist = data.tickers;
      renderWatchlist();
    }
  }

  async function addToWatchlist(ticker) {
    const data = await api('/api/watchlist', {
      method: 'POST',
      body: JSON.stringify({ action: 'add', ticker: ticker.toUpperCase() }),
    });
    if (data) {
      await fetchWatchlist();
      toast(`${ticker.toUpperCase()} added to watchlist`, 'success');
    }
  }

  async function removeFromWatchlist(ticker) {
    const data = await api('/api/watchlist', {
      method: 'POST',
      body: JSON.stringify({ action: 'remove', ticker }),
    });
    if (data) {
      await fetchWatchlist();
      toast(`${ticker} removed`, 'info');
    }
  }

  async function fetchSettings() {
    const data = await api('/api/settings');
    if (data) {
      Object.assign(state.settings, data);
      syncFiltersToUI();
    }
  }

  async function saveSettings() {
    await api('/api/settings', {
      method: 'POST',
      body: JSON.stringify(state.settings),
    });
    savePrefs();
  }

  async function fetchStatus() {
    const data = await api('/api/status');
    if (data) {
      updateConnectionStatus(data.opend_connected);
      state.marketOpen = data.market_open;
      state.marketRegime = data.market_regime || null;
      state.lastScan = data.last_scan || state.lastScan;
      renderMarketBadge();
    }
  }

  async function triggerScan() {
    if (state.scanning) return;
    state.scanning = true;
    dom.scanNowBtn.classList.add('scanning');
    dom.scanNowBtn.disabled = true;
    toast('Scanning…', 'info');

    if (state.activeTab === 'youtube_picks') {
      await fetchYoutubeResults();
    } else {
      const p1 = fetchScanResults();
      const p2 = fetchCalendarResults();
      await Promise.all([p1, p2]);
      await fetchWatchlist();
      applyFiltersAndRender();
    }
    
    state.scanning = false;
    dom.scanNowBtn.classList.remove('scanning');
    dom.scanNowBtn.disabled = false;

    toast('Scan complete', 'success');
    resetCountdown();
  }
  // â"€â"€ Connection & Market Status â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function updateConnectionStatus(connected) {
    // Debounce transient failures: a busy server (mid-scan) can drop or slow a
    // single request. Only show Disconnected after 3 consecutive failures.
    if (connected) {
      state._connFails = 0;
    } else {
      state._connFails = (state._connFails || 0) + 1;
      if (state._connFails < 3 && state.connected) return;
    }
    state.connected = connected;
    dom.statusDot.className = `status-dot ${connected ? 'connected' : 'disconnected'}`;
    dom.statusText.textContent = connected ? 'Connected' : 'Disconnected';
  }
  function renderMarketBadge() {
    // Regime suffix: bull/bear from SPY vs its 200-day SMA (server-computed)
    const regime = state.marketRegime === 'bullish' ? ' · 🐂 Bull'
                 : state.marketRegime === 'bearish' ? ' · 🐻 Bear'
                 : '';
    if (state.marketOpen) {
      dom.marketBadge.className = 'market-badge open';
      dom.marketBadge.textContent = 'Market Open' + regime;
    } else {
      dom.marketBadge.className = 'market-badge closed';
      dom.marketBadge.textContent = 'Market Closed' + regime;
    }
    dom.marketBadge.title = state.marketRegime
      ? `Regime: SPY is ${state.marketRegime === 'bullish' ? 'above' : 'below'} its 200-day average. Counter-regime options are penalized -10; aligned get +5.`
      : '';
  }

  // â"€â"€ Countdown Timer â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function resetCountdown() {
    state.countdown = state.settings.refresh_interval || 60;
    dom.countdownValue.textContent = state.countdown;
  }
  function tickCountdown() {
    state.countdown = Math.max(0, state.countdown - 1);
    dom.countdownValue.textContent = state.countdown;
    if (state.countdown <= 0) {
      const refreshFn = state.activeTab === 'youtube_picks' ? fetchYoutubeResults : () => Promise.all([fetchScanResults(), fetchCalendarResults()]);
      refreshFn().then(() => {
        if (state.activeTab !== 'youtube_picks') {
          fetchWatchlist().then(() => {
            applyFiltersAndRender();
            fetchStatus();
            resetCountdown();
          });
        } else {
          fetchStatus();
          resetCountdown();
        }
      });
    }
  }
  function startCountdown() {
    clearInterval(state.countdownTimer);
    resetCountdown();
    state.countdownTimer = setInterval(tickCountdown, 1000);
  }

  // â"€â"€ Filters â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function syncFiltersToUI() {
    const s = state.settings;
    dom.filterMinDTE.value = s.min_dte;
    dom.filterMaxDTE.value = s.max_dte;
    dom.filterMinScore.value = s.min_score;
    dom.minScoreValue.textContent = s.min_score;
    dom.filterMaxPremium.value = s.max_premium ?? '';
    dom.filterRefreshInterval.value = s.refresh_interval;

    // Watchlist controls sync
    const isDyn = !!s.use_dynamic_watchlist;
    const mode = s.dynamic_watchlist_mode || 'opportunity';
    
    // Toggle buttons
    dom.watchlistModeToggle.querySelectorAll('.toggle-btn').forEach((btn) => {
      btn.className = 'toggle-btn';
      if (!isDyn && btn.dataset.mode === 'custom') {
        btn.classList.add('active-all');
      } else if (isDyn && btn.dataset.mode === mode) {
        btn.classList.add(mode === 'opportunity' ? 'active-call' : 'active-all');
      }
    });

    // Config panel visibility
    dom.dynamicWatchlistConfig.style.display = isDyn ? 'flex' : 'none';
    
    // Hide sector selector dropdown in opportunity mode (since it auto-picks)
    if (dom.dynamicWatchlistSector) {
      dom.dynamicWatchlistSector.style.display = (mode === 'sector') ? 'inline-block' : 'none';
    }
    
    dom.dynamicWatchlistSector.value = s.dynamic_watchlist_plate || 'US.LIST20763';
    dom.dynamicWatchlistLimit.value = s.dynamic_watchlist_limit || 12;

    // Show/hide custom watchlist add button
    if (dom.watchlistAddBtn) {
      dom.watchlistAddBtn.style.display = isDyn ? 'none' : 'inline-flex';
    }
    if (dom.watchlistInputWrap) {
      if (isDyn) dom.watchlistInputWrap.classList.remove('visible');
    }

    // Type toggle
    dom.typeToggle.querySelectorAll('.toggle-btn').forEach((btn) => {
      btn.className = 'toggle-btn';
      if (btn.dataset.value === s.option_type) {
        btn.classList.add(
          s.option_type === 'call' ? 'active-call' :
          s.option_type === 'put'  ? 'active-put'  :
          'active-all'
        );
      }
    });
  }

  function readFiltersFromUI() {
    state.settings.min_dte = parseInt(dom.filterMinDTE.value) || 0;
    state.settings.max_dte = parseInt(dom.filterMaxDTE.value) || 60;
    state.settings.min_score = parseInt(dom.filterMinScore.value) || 0;
    const maxP = parseFloat(dom.filterMaxPremium.value);
    state.settings.max_premium = isNaN(maxP) ? null : maxP;
    state.settings.refresh_interval = parseInt(dom.filterRefreshInterval.value) || 60;
    state.settings.dynamic_watchlist_plate = dom.dynamicWatchlistSector.value;
    state.settings.dynamic_watchlist_limit = parseInt(dom.dynamicWatchlistLimit.value) || 12;
  }

  function applyFilters() {
    const s = state.settings;
    state.filteredResults = state.results.filter((r) => {
      if (s.option_type !== 'all') {
        if (r.option_type.toLowerCase() !== s.option_type) return false;
      }
      if (r.dte < s.min_dte || r.dte > s.max_dte) return false;
      if (r.score < s.min_score) return false;
      if (s.max_premium != null && r.premium > s.max_premium) return false;
      return true;
    });
    
    state.filteredCalendarResults = state.calendarResults.filter((r) => {
      if (s.option_type !== 'all') {
        if (r.option_type.toLowerCase() !== s.option_type) return false;
      }
      if (r.score < s.min_score) return false;
      return true;
    });

    state.filteredYoutubeResults = state.youtubeResults;
    
    sortResults();
  }
  function applyFiltersAndRender() {
    applyFilters();
    if (state.activeTab === 'singles') {
        renderTopPicks();
        renderTable();
    } else if (state.activeTab === 'calendars') {
        renderCalendarTopPicks();
        renderCalendarTable();
    } else if (state.activeTab === 'youtube_picks') {
        renderYoutubeTable();
    }
    renderLastScan();
  }
  function sortResults() {
    const { key, dir } = state.sort;
    const sortFn = (a, b) => {
      let va = a[key], vb = b[key];
      if (typeof va === 'string') va = va.toLowerCase();
      if (typeof vb === 'string') vb = vb.toLowerCase();
      if (va == null) return 1;
      if (vb == null) return -1;
      if (va < vb) return dir === 'asc' ? -1 : 1;
      if (va > vb) return dir === 'asc' ? 1 : -1;
      return 0;
    };
    state.filteredResults.sort(sortFn);
    state.filteredCalendarResults.sort(sortFn);
    state.filteredYoutubeResults.sort((a, b) => a.ticker.localeCompare(b.ticker));
  }
  function handleSort(key) {
    if (state.sort.key === key) {
      state.sort.dir = state.sort.dir === 'asc' ? 'desc' : 'asc';
    } else {
      state.sort.key = key;
      state.sort.dir = 'desc';
    }
    savePrefs();
    applyFiltersAndRender();
    updateSortUI();
  }

  function updateSortUI() {
    if (state.activeTab === 'youtube_picks') return;
    let table = dom.resultsTable;
    if (state.activeTab === 'calendars') table = dom.calendarTable;
    
    table.querySelectorAll('th').forEach((th) => {
      th.classList.remove('sorted-asc', 'sorted-desc');
      const arrow = th.querySelector('.sort-arrow');
      if (arrow) arrow.textContent = '▲';
      if (th.dataset.key === state.sort.key) {
        th.classList.add(state.sort.dir === 'asc' ? 'sorted-asc' : 'sorted-desc');
        if (arrow) arrow.textContent = state.sort.dir === 'asc' ? '▲' : '▼';
      }
    });
  }
  // â"€â"€ Render: Top Picks â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function renderTopPicks() {
    const sorted = [...state.filteredResults].sort((a, b) => b.score - a.score);
    const top3 = sorted.slice(0, 3);
    dom.topPicksCount.textContent = top3.length;

    if (top3.length === 0) {
      dom.topPicksGrid.innerHTML = `
        <div class="empty-state" style="grid-column:1/-1; padding:40px;">
          <p>No top picks yet</p>
          <p class="sub">Run a scan to discover options</p>
        </div>`;
      return;
    }

    const html = top3.map((r, i) => {
      const isCall = r.option_type.toUpperCase() === 'CALL';
      const gc = gradeClass(r.grade);
      return `
        <div class="glass-card hero-card ${isCall ? 'call-card' : 'put-card'} animate-fade-in-up stagger-${i + 1}">
          <div class="hero-header">
            <span class="hero-ticker">${r.ticker}</span>
            <span class="hero-type ${isCall ? 'call' : 'put'}">${r.option_type}</span>
          </div>
          <div class="hero-signal">${r.signal || 'â€"'}</div>
          <div class="hero-metrics">
            <div class="hero-metric">
              <div class="hero-metric-label">Premium</div>
              <div class="hero-metric-value premium">$${fmt(r.premium)}</div>
            </div>
            <div class="hero-metric">
              <div class="hero-metric-label">IV</div>
              <div class="hero-metric-value iv">${fmtPct(r.iv)}</div>
            </div>
            <div class="hero-metric">
              <div class="hero-metric-label">DTE</div>
              <div class="hero-metric-value dte">${r.dte}</div>
            </div>
          </div>
          <div class="hero-metrics" style="margin-bottom:0">
            <div class="hero-metric">
              <div class="hero-metric-label">Strike</div>
              <div class="hero-metric-value">$${fmt(r.strike)}</div>
            </div>
            <div class="hero-metric">
              <div class="hero-metric-label">Delta</div>
              <div class="hero-metric-value">${fmt(r.delta, 3)}</div>
            </div>
            <div class="hero-metric">
              <div class="hero-metric-label">Volume</div>
              <div class="hero-metric-value">${fmtInt(r.volume)}</div>
            </div>
          </div>
          <div class="hero-footer">
            <div class="grade-badge ${gc}">${r.grade || '?'}</div>
            <div class="score-bar-wrap">
              <div class="score-label">
                <span>Score</span>
                <span class="score-value">${r.score}</span>
              </div>
              <div class="score-bar">
                <div class="score-bar-fill ${gc}" style="width:${Math.min(r.score, 100)}%"></div>
              </div>
            </div>
          </div>
        </div>`;
    }).join('');

    const hash = dataFingerprint(top3, ['ticker', 'score', 'grade', 'option_type']);
    if (state._lastTopPicksHash === hash) return;
    state._lastTopPicksHash = hash;
    dom.topPicksGrid.innerHTML = html;
  }

  // â"€â"€ Render: Watchlist â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function renderWatchlist() {
    // Remove old pills and badges
    dom.watchlistBar.querySelectorAll('.watchlist-pill, .watchlist-live-badge').forEach((p) => p.remove());

    const isDyn = !!state.settings.use_dynamic_watchlist;

    if (isDyn) {
      const mode = state.settings.dynamic_watchlist_mode || 'opportunity';
      const badge = document.createElement('span');
      badge.className = 'watchlist-live-badge';
      
      if (mode === 'opportunity') {
        badge.style.cssText = 'background: rgba(245, 158, 11, 0.12); color: var(--amber); border: 1px dashed rgba(245, 158, 11, 0.4); border-radius: 4px; padding: 4px 10px; font-size: 0.76rem; font-weight: 700; display: inline-flex; align-items: center; gap: 6px; margin-right: 12px;';
        badge.innerHTML = `<span style="width: 6px; height: 6px; border-radius: 50%; background: var(--amber); animation: status-pulse 1.5s infinite;"></span> ✨ Live Opportunity Feed`;
      } else {
        const sectorSelect = dom.dynamicWatchlistSector;
        let sectorName = 'Technology';
        if (sectorSelect && sectorSelect.selectedOptions && sectorSelect.selectedOptions[0]) {
          sectorName = sectorSelect.selectedOptions[0].text;
        }
        badge.style.cssText = 'background: rgba(6, 182, 212, 0.12); color: var(--cyan); border: 1px dashed rgba(6, 182, 212, 0.4); border-radius: 4px; padding: 4px 10px; font-size: 0.76rem; font-weight: 700; display: inline-flex; align-items: center; gap: 6px; margin-right: 12px;';
        badge.innerHTML = `<span style="width: 6px; height: 6px; border-radius: 50%; background: var(--cyan); animation: status-pulse 1.5s infinite;"></span> Dynamic Scan: ${sectorName}`;
      }
      dom.watchlistBar.insertBefore(badge, dom.watchlistInputWrap);
    }

    // Insert before the input wrap
    const frag = document.createDocumentFragment();
    state.watchlist.forEach((ticker) => {
      const pill = document.createElement('span');
      pill.className = 'watchlist-pill';
      
      if (isDyn) {
        // Render without remove buttons since it's dynamic
        pill.innerHTML = `${ticker}`;
        pill.style.borderColor = 'rgba(6, 182, 212, 0.15)';
      } else {
        pill.innerHTML = `${ticker} <button class="remove-btn" data-ticker="${ticker}" title="Remove ${ticker}">✕</button>`;
      }
      
      // Click pill to open chart drawer
      pill.addEventListener('click', (e) => {
        if (e.target.classList.contains('remove-btn')) return;
        openChartDrawer(ticker);
      });
      
      frag.appendChild(pill);
    });
    dom.watchlistBar.insertBefore(frag, dom.watchlistInputWrap);

    // Attach remove handlers if not in dynamic mode
    if (!isDyn) {
      dom.watchlistBar.querySelectorAll('.remove-btn').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.stopPropagation();
          removeFromWatchlist(btn.dataset.ticker);
        });
      });
    }
  }

  // â"€â"€ Render: Table â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function renderTable() {
    const data = state.filteredResults;
    dom.resultsCount.textContent = data.length;
    dom.resultsCount.classList.add('animate-count-pop');
    setTimeout(() => dom.resultsCount.classList.remove('animate-count-pop'), 400);

    if (data.length === 0) {
      dom.resultsBody.innerHTML = '';
      dom.emptyState.style.display = 'block';
      return;
    }
    dom.emptyState.style.display = 'none';

    // Remove the previousHTML serialization â€" use data fingerprint instead


    const rows = data.slice(0, 15).map((r, idx) => {
      const isCall = r.option_type.toUpperCase() === 'CALL';
      const gc = gradeClass(r.grade);
      // Key expansion by contract identity, not row index — indices shift when
      // the table is re-sorted or refreshed
      const rowId = `${r.ticker}|${r.expiry}|${r.strike}|${r.option_type}`;
      const expanded = state.expandedRows.has(rowId);
      const bd = r.breakdown || {};

      // Only animate on initial load, skip on background refreshes to avoid 100+ concurrent animations
      const rowClass = !state._initialLoadDone ? 'animate-fade-in' : '';
      const animDelay = !state._initialLoadDone ? `style="animation-delay:${Math.min(idx * 20, 500)}ms"` : '';

      return `
        <tr class="${rowClass}" ${animDelay}>
          <td><strong>${r.score}</strong></td>
          <td><span class="grade-inline grade-badge-sm ${gc}">${r.grade || '?'}</span></td>
          <td><strong class="ticker-link" data-ticker="${r.ticker}">${r.ticker}</strong></td>
          <td><span class="type-badge ${isCall ? 'call' : 'put'}">${r.option_type}</span></td>
          <td>$${fmt(r.strike)}</td>
          <td>$${fmt(r.underlying_price)}</td>
          <td>${r.expiry || 'â€"'}</td>
          <td>${r.dte}</td>
          <td style="color:var(--purple);font-weight:600">$${fmt(r.premium)}</td>
          <td>${fmtPct(r.iv)}</td>
          <td>${fmtPctRaw(r.iv_percentile)}</td>
          <td>${fmt(r.delta, 3)}</td>
          <td>${fmtInt(r.volume)}</td>
          <td>${fmtInt(r.open_interest)}</td>
          <td style="font-weight:700;color:${r.pop >= 0.5 ? 'var(--green)' : r.pop >= 0.35 ? 'var(--amber)' : 'var(--rose)'}">
            ${r.pop ? (r.pop * 100).toFixed(1) + '%' : '—'}
          </td>
          <td style="font-weight:600;color:${r.ev > 0 ? 'var(--green)' : r.ev < 0 ? 'var(--rose)' : 'var(--text-secondary)'}">
            ${r.ev != null ? (r.ev >= 0 ? '+$' : '-$') + fmt(Math.abs(r.ev)) : '—'}
          </td>
          <td style="max-width:180px;white-space:normal;font-size:0.74rem;color:var(--text-secondary);">
            ${r.event_warning ? `<span style="color:var(--amber);font-weight:600;">⚠ ${r.event_warning}</span>` : (r.signal || '—').split(' + ')[0]}
          </td>
          <td>
            <span class="expand-icon ${expanded ? 'open' : ''}" data-idx="${idx}" data-id="${rowId}" title="Show breakdown">▼</span>
          </td>
        </tr>
        <tr class="breakdown-row ${expanded ? 'expanded' : ''}" data-idx="${idx}">
          <td colspan="18" style="padding:0;background:#0a1120;border-top:1px solid #1e293b;">
            <div style="padding:12px 16px;display:flex;gap:16px;align-items:flex-start;">

              <!-- LEFT PANEL: score bars + stats, fixed 320px -->
              <div style="width:320px;flex-shrink:0;">
                <!-- Score bars -->
                ${[['Technical','35%',bd.technical,'#06b6d4'],['Options Flow','45%',bd.options_flow,'#a78bfa'],['Risk/Reward','20%',bd.risk_reward,'#34d399']].map(([name,wt,val,col])=>`
                <div style="margin-bottom:8px;">
                  <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px;">
                    <span style="font-size:0.7rem;color:#64748b;">${name} <span style="color:#334155;">${wt}</span></span>
                    <span style="font-size:0.75rem;font-weight:700;color:${col};">${val??'—'}</span>
                  </div>
                  <div style="height:5px;background:#1e293b;border-radius:3px;overflow:hidden;">
                    <div style="height:100%;width:${val||0}%;background:${col};border-radius:3px;"></div>
                  </div>
                </div>`).join('')}
                <!-- Stat chips -->
                <div style="display:flex;flex-wrap:wrap;gap:6px;margin-top:10px;">
                  ${[
                    ['Bid','$'+fmt(r.bid),'#e2e8f0'],
                    ['Ask','$'+fmt(r.ask),'#e2e8f0'],
                    ['PoP',r.pop?(r.pop*100).toFixed(1)+'%':'—',r.pop>=0.5?'#34d399':r.pop>=0.35?'#f59e0b':'#f87171'],
                    ['Breakeven',r.breakeven?'$'+fmt(r.breakeven):'—','#06b6d4'],
                    ['EV',r.ev!=null?(r.ev>=0?'+$':'-$')+fmt(Math.abs(r.ev)):'—',r.ev>0?'#34d399':'#f87171'],
                    ['Delta',fmt(r.delta,3),'#06b6d4'],
                    ['Gamma',fmt(r.gamma,4),'#94a3b8'],
                    ['Theta','$'+fmt(r.theta,4),'#f87171'],
                    ['Vega',fmt(r.vega,4),'#94a3b8'],
                  ].map(([k,v,c])=>`
                  <div style="background:#0f172a;border:1px solid #1e293b;border-radius:4px;padding:4px 8px;white-space:nowrap;">
                    <span style="font-size:0.62rem;color:#475569;">${k} </span><span style="font-size:0.76rem;font-weight:700;color:${c};">${v}</span>
                  </div>`).join('')}
                </div>
                ${r.event_warning?`<div style="margin-top:8px;font-size:0.72rem;color:#f59e0b;font-weight:600;">⚠ ${r.event_warning}</div>`:''}
                ${r.signal?`<div style="margin-top:6px;font-size:0.68rem;color:#475569;line-height:1.4;">${r.signal}</div>`:''}
              </div>

              <!-- RIGHT PANEL: P&L chart fills remaining space -->
              <div style="flex:1;min-width:0;">
                <div style="font-size:0.62rem;color:#334155;margin-bottom:4px;letter-spacing:.06em;text-transform:uppercase;">
                  P&amp;L at Expiry &nbsp;·&nbsp; <span style="color:#06b6d4;">&#9646; breakeven</span> &nbsp;·&nbsp; <span style="color:#f59e0b;">&#9646; current price</span>
                </div>
                <canvas id="payoff-${idx}" style="display:block;width:100%;height:150px;border-radius:5px;background:#060f1e;"></canvas>
              </div>

            </div>
          </td>
        </tr>`;
    }).join('');

    const hash = dataFingerprint(data.slice(0, 15), ['ticker', 'score', 'grade', 'strike', 'premium']);
    if (state._lastSinglesHash === hash) {
      updateSortUI();
      return;
    }
    state._lastSinglesHash = hash;
    dom.resultsBody.innerHTML = rows;

    // ── Payoff chart renderer ──────────────────────────────────────────────
    async function drawPayoffChart(idx, r) {
      await new Promise(res => setTimeout(res, 80));
      const canvas = document.getElementById(`payoff-${idx}`);
      if (!canvas) return;

      // Use offsetWidth from the parent container (more reliable than getBoundingClientRect inside table)
      const W = canvas.parentElement ? canvas.parentElement.offsetWidth || 500 : 500;
      const H = 150;
      canvas.width = W;
      canvas.height = H;
      canvas.style.width = W + 'px';
      const ctx = canvas.getContext('2d');

      // Compute theoretical at-expiry payoff directly in JS — fast, works for any DTE
      const spot = r.underlying_price;
      const strike = r.strike;
      const premium = r.premium;
      const isCall = r.option_type === 'CALL' || r.option_type === 'call';
      const lo = spot * 0.70, hi = spot * 1.30;
      const N = 200;
      const prices = [], profits = [];
      for (let i = 0; i <= N; i++) {
        const p = lo + (hi - lo) * i / N;
        const pnl = isCall ? Math.max(p - strike, 0) - premium : Math.max(strike - p, 0) - premium;
        prices.push(p);
        profits.push(pnl);
      }
      const breakeven = isCall ? strike + premium : strike - premium;

      try {
        const minP = Math.min(...profits);
        const maxP = Math.max(...profits);
        const range = maxP - minP || 1;
        const pad = { l: 48, r: 12, t: 10, b: 24 };
        const cW = W - pad.l - pad.r;
        const cH = H - pad.t - pad.b;

        ctx.clearRect(0, 0, W, H);
        ctx.fillStyle = '#0f172a';
        ctx.fillRect(0, 0, W, H);

        const toX = (i) => pad.l + (i / (prices.length - 1)) * cW;
        const toY = (p) => pad.t + cH - ((p - minP) / range) * cH;
        const zeroY = toY(0);

        // Zero line
        ctx.strokeStyle = '#475569';
        ctx.lineWidth = 1;
        ctx.setLineDash([4, 4]);
        ctx.beginPath(); ctx.moveTo(pad.l, zeroY); ctx.lineTo(pad.l + cW, zeroY); ctx.stroke();
        ctx.setLineDash([]);

        // Breakeven marker
        if (breakeven) {
          const bIdx = prices.findIndex(p => p >= breakeven);
          if (bIdx > 0) {
            const bx = toX(bIdx);
            ctx.strokeStyle = '#06b6d4';
            ctx.lineWidth = 1;
            ctx.setLineDash([3, 3]);
            ctx.beginPath(); ctx.moveTo(bx, pad.t); ctx.lineTo(bx, pad.t + cH); ctx.stroke();
            ctx.setLineDash([]);
            ctx.fillStyle = '#06b6d4';
            ctx.font = '9px monospace';
            ctx.fillText('$' + fmt(breakeven), bx + 2, pad.t + 10);
          }
        }

        // P&L curve — fill under
        ctx.beginPath();
        prices.forEach((_, i) => {
          i === 0 ? ctx.moveTo(toX(i), toY(profits[i])) : ctx.lineTo(toX(i), toY(profits[i]));
        });
        ctx.lineTo(toX(prices.length - 1), zeroY);
        ctx.lineTo(toX(0), zeroY);
        ctx.closePath();
        const grad = ctx.createLinearGradient(0, pad.t, 0, pad.t + cH);
        grad.addColorStop(0, 'rgba(52,211,153,0.25)');
        grad.addColorStop(1, 'rgba(248,113,113,0.15)');
        ctx.fillStyle = grad;
        ctx.fill();

        // P&L curve line
        ctx.beginPath();
        prices.forEach((_, i) => {
          const y = toY(profits[i]);
          i === 0 ? ctx.moveTo(toX(i), y) : ctx.lineTo(toX(i), y);
        });
        ctx.strokeStyle = profits[profits.length - 1] > 0 ? '#34d399' : '#f87171';
        ctx.lineWidth = 2;
        ctx.stroke();

        // Current price marker
        const cpIdx = prices.findIndex(p => p >= r.underlying_price);
        if (cpIdx > 0) {
          const cx2 = toX(cpIdx);
          ctx.strokeStyle = '#f59e0b';
          ctx.lineWidth = 1;
          ctx.setLineDash([2, 3]);
          ctx.beginPath(); ctx.moveTo(cx2, pad.t); ctx.lineTo(cx2, pad.t + cH); ctx.stroke();
          ctx.setLineDash([]);
          ctx.fillStyle = '#f59e0b';
          ctx.font = '9px monospace';
          ctx.fillText('Now', cx2 + 2, pad.t + cH - 2);
        }

        // Axis labels
        ctx.fillStyle = '#94a3b8';
        ctx.font = '9px monospace';
        ctx.textAlign = 'right';
        ctx.fillText('$' + fmt(maxP), pad.l - 2, pad.t + 8);
        ctx.fillText('$0', pad.l - 2, zeroY + 4);
        ctx.fillText('$' + fmt(minP), pad.l - 2, pad.t + cH);
        ctx.textAlign = 'left';
        ctx.fillText('$' + fmt(prices[0]), pad.l, H - 4);
        ctx.textAlign = 'right';
        ctx.fillText('$' + fmt(prices[prices.length - 1]), W - pad.r, H - 4);

      } catch (e) {
        ctx.fillStyle = '#64748b';
        ctx.font = '11px monospace';
        ctx.fillText('Payoff unavailable', 10, H / 2);
      }
    }

    // Attach expand handlers
    dom.resultsBody.querySelectorAll('.expand-icon').forEach((icon) => {
      icon.addEventListener('click', () => {
        const idx = parseInt(icon.dataset.idx);
        const rowId = icon.dataset.id;
        if (state.expandedRows.has(rowId)) {
          state.expandedRows.delete(rowId);
        } else {
          state.expandedRows.add(rowId);
        }
        icon.classList.toggle('open');
        const bRow = dom.resultsBody.querySelector(`.breakdown-row[data-idx="${idx}"]`);
        if (bRow) {
          bRow.classList.toggle('expanded');
          // Draw payoff chart when expanding
          if (bRow.classList.contains('expanded')) {
            const r = state.filteredResults[idx];
            if (r) drawPayoffChart(idx, r);
          }
        }
      });
    });

    updateSortUI();
  }

  // â"€â"€ Render: YouTube Picks â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  
  async function fetchYoutubeResults() {
    dom.youtubeBody.innerHTML = `<tr><td colspan="16" style="text-align: center; color: var(--cyan); padding: 30px;">ðŸ"¡ Fetching channel data & scanning options...</td></tr>`;
    try {
      const res = await api('/api/scan/youtube');
      if (res && res.status === 'ok') {
        state.youtubeResults = res.results || [];
        state.youtubeVideoTitle = res.video_title || "Latest Video";
        state.youtubeVideoUrl = res.video_url || "#";
        state.youtubeTickers = res.tickers || [];
        
        dom.youtubeVideoTitle.textContent = state.youtubeVideoTitle;
        dom.youtubeVideoLink.href = state.youtubeVideoUrl;
        dom.youtubeTickersFound.textContent = "Tickers found: " + (state.youtubeTickers.join(', ') || 'None');
        
        applyFiltersAndRender();
        toast("Scanned Felix & Friends latest picks successfully!", "success");
      } else {
        dom.youtubeBody.innerHTML = `<tr><td colspan="16" style="text-align: center; color: var(--rose); padding: 30px;">Error: ${res.error || 'Failed to scan YouTube channel predictions.'}</td></tr>`;
        toast("Failed scanning YouTube predictions", "error");
      }
    } catch (e) {
      console.error(e);
      dom.youtubeBody.innerHTML = `<tr><td colspan="16" style="text-align: center; color: var(--rose); padding: 30px;">Error loading YouTube data.</td></tr>`;
      toast("Error fetching YouTube scanner results", "error");
    }
  }

  function renderYoutubeTable() {
    const data = state.filteredYoutubeResults;
    dom.youtubeCount.textContent = data.length;
    dom.youtubeCount.classList.add('animate-count-pop');
    setTimeout(() => dom.youtubeCount.classList.remove('animate-count-pop'), 400);

    if (data.length === 0) {
      dom.youtubeBody.innerHTML = `<tr><td colspan="6" style="text-align: center; color: var(--text-muted); padding: 30px;">No predictions loaded yet. Click Scan Now.</td></tr>`;
      return;
    }

    const rows = data.slice(0, 15).map((r, idx) => {
      let sentimentClass = "leg-buy"; 
      if (r.sentiment.toLowerCase().includes("risk") || r.sentiment.toLowerCase().includes("short")) {
        sentimentClass = "leg-sell"; 
      } else if (r.sentiment.toLowerCase().includes("neutral") || r.sentiment.toLowerCase().includes("accumulate")) {
        sentimentClass = "leg-badge"; 
      }
      
      return `
        <tr class="animate-fade-in" style="animation-delay:${Math.min(idx * 20, 500)}ms">
          <td><strong class="yt-ticker-btn" style="cursor:pointer; color:var(--cyan); text-decoration:underline;">${r.ticker}</strong></td>
          <td>${r.name}</td>
          <td style="font-weight:600; font-variant-numeric:tabular-nums;">$${fmt(r.price)}</td>
          <td style="white-space:normal; max-width:400px; color:var(--text-primary); line-height:1.4; padding: 12px 14px;">${r.prediction}</td>
          <td><span class="leg-badge ${sentimentClass}">${r.sentiment}</span></td>
          <td>
            <button class="watchlist-action-btn yt-chart-btn" data-ticker="${r.ticker}" style="padding: 5px 12px; background:var(--cyan-dim); border:1px solid var(--cyan); color:var(--cyan); border-radius:4px; font-size:0.75rem; cursor:pointer;">
              View Chart
            </button>
          </td>
        </tr>`;
    }).join('');

    dom.youtubeBody.innerHTML = rows;

    // Attach click handlers to open chart
    dom.youtubeBody.querySelectorAll('.yt-ticker-btn, .yt-chart-btn').forEach((el) => {
      el.addEventListener('click', (e) => {
        const ticker = el.dataset.ticker || el.textContent;
        openChartDrawer(ticker);
      });
    });
  }


  // â"€â"€ Render: Calendars â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function renderCalendarTopPicks() {
    const sorted = [...state.filteredCalendarResults].sort((a, b) => b.score - a.score);
    const top3 = sorted.slice(0, 3);

    if (top3.length === 0) {
      dom.calendarTopPicksGrid.innerHTML = `
        <div class="empty-state" style="grid-column:1/-1; padding:40px;">
          <p>No calendar picks yet</p>
        </div>`;
      return;
    }

    const html = top3.map((r, i) => {
      const gc = gradeClass(r.grade);
      return `
        <div class="glass-card hero-card animate-fade-in-up stagger-${i + 1}">
          <div class="hero-header">
            <span class="hero-ticker">${r.ticker}</span>
            <span class="hero-type">${r.option_type} Cal</span>
          </div>
          <div class="hero-signal">${r.signal || 'â€"'}</div>
          <div class="hero-metrics">
            <div class="hero-metric">
              <div class="hero-metric-label">Net Debit</div>
              <div class="hero-metric-value premium">$${fmt(r.net_debit)}</div>
            </div>
            <div class="hero-metric">
              <div class="hero-metric-label">IV Skew</div>
              <div class="hero-metric-value iv">${fmtPct(r.iv_skew)}</div>
            </div>
          </div>
          <div class="hero-footer">
            <div class="grade-badge ${gc}">${r.grade || '?'}</div>
            <div class="score-bar-wrap">
              <div class="score-label">
                <span>Score</span>
                <span class="score-value">${r.score}</span>
              </div>
              <div class="score-bar">
                <div class="score-bar-fill ${gc}" style="width:${Math.min(r.score, 100)}%"></div>
              </div>
            </div>
          </div>
        </div>`;
    }).join('');

    const hash = dataFingerprint(top3, ['ticker', 'score', 'grade']);
    if (state._lastCalTopPicksHash === hash) return;
    state._lastCalTopPicksHash = hash;
    dom.calendarTopPicksGrid.innerHTML = html;
  }

  function renderCalendarTable() {
    const data = state.filteredCalendarResults;
    dom.calendarCount.textContent = data.length;

    const rows = data.slice(0, 15).map((r, idx) => {
      const gc = gradeClass(r.grade);
      // Key expansion by spread identity so re-sorts don't misattribute panels
      const rowId = `cal|${r.ticker}|${r.front_expiry}|${r.back_expiry}|${r.strike}|${r.option_type}`;
      const expanded = state.expandedRows.has(rowId);
      const bd = r.breakdown || {};

      const rowClass = !state._initialLoadDone ? 'animate-fade-in' : '';
      const animDelay = !state._initialLoadDone ? `style="animation-delay:${Math.min(idx * 20, 500)}ms"` : '';

      return `
        <tr class="${rowClass}" ${animDelay}>
          <td><strong>${r.score}</strong></td>
          <td><span class="grade-inline grade-badge-sm ${gc}">${r.grade || '?'}</span></td>
          <td><strong class="ticker-link" data-ticker="${r.ticker}">${r.ticker}</strong></td>
          <td><span class="type-badge">${r.option_type}</span></td>
          <td>$${fmt(r.strike)}</td>
          <td>$${fmt(r.underlying_price)}</td>
          <td style="font-family:monospace;font-size:0.82rem">${r.front_expiry}</td>
          <td style="font-family:monospace;font-size:0.82rem">${r.back_expiry}</td>
          <td style="color:var(--cyan);font-weight:600">${r.dte_gap}d</td>
          <td style="color:var(--purple);font-weight:600">$${fmt(r.net_debit)}</td>
          <td>${fmtPct(r.iv_skew)}</td>
          <td>${fmt(r.theta_advantage, 4)}</td>
          <td style="max-width:200px;white-space:normal;font-size:0.76rem;color:var(--text-secondary)">
            <div style="color:var(--cyan);font-size:0.72rem;margin-bottom:2px;font-family:monospace">SELL ${r.front_expiry} / BUY ${r.back_expiry}</div>
            ${r.signal || 'â€"'}
          </td>
          <td>
            <span class="expand-icon ${expanded ? 'open' : ''}" data-idx="${idx}" data-id="${rowId}" title="Show breakdown">▼</span>
          </td>
        </tr>
        <tr class="breakdown-row ${expanded ? 'expanded' : ''}" data-idx="${idx}">
          <td colspan="14">
            <div class="breakdown-content">
              <div class="breakdown-bars">
                <div class="breakdown-item">
                  <div class="breakdown-item-label">IV Term Structure</div>
                  <div class="breakdown-item-bar"><div class="breakdown-item-fill" style="width:${bd.iv_term_structure || 0}%"></div></div>
                </div>
                <div class="breakdown-item">
                  <div class="breakdown-item-label">Strike Proximity</div>
                  <div class="breakdown-item-bar"><div class="breakdown-item-fill" style="width:${bd.strike_proximity || 0}%"></div></div>
                </div>
              </div>
            </div>
          </td>
        </tr>`;
    }).join('');

    const hash = dataFingerprint(data.slice(0, 15), ['ticker', 'score', 'grade', 'strike', 'net_debit']);
    if (state._lastCalendarHash === hash) {
      updateSortUI();
      return;
    }
    state._lastCalendarHash = hash;
    dom.calendarBody.innerHTML = rows;

    dom.calendarBody.querySelectorAll('.expand-icon').forEach((icon) => {
      icon.addEventListener('click', () => {
        const idx = parseInt(icon.dataset.idx);
        const rowId = icon.dataset.id;
        if (state.expandedRows.has(rowId)) {
          state.expandedRows.delete(rowId);
        } else {
          state.expandedRows.add(rowId);
        }
        icon.classList.toggle('open');
        const bRow = dom.calendarBody.querySelector(`.breakdown-row[data-idx="${idx}"]`);
        if (bRow) bRow.classList.toggle('expanded');
      });
    });

    updateSortUI();
  }

  // â"€â"€ Render: Last Scan â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function renderLastScan() {
    dom.lastScanInfo.textContent = `Last scan: ${timeAgo(state.lastScan)}`;
  }

  // â"€â"€ Market Scanner Logic â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  async function fetchScannerPlates() {
    const data = await api('/api/scanner/plates');
    if (data && data.plates) {
      const optionsHtml = data.plates
        .map(p => `<option value="${p.code}">${p.name}</option>`)
        .join('');
      dom.scannerSectorSelect.innerHTML = optionsHtml;
      if (dom.dynamicWatchlistSector) {
        dom.dynamicWatchlistSector.innerHTML = optionsHtml;
      }
    }
  }

  async function runMarketScan() {
    const code = dom.scannerSectorSelect.value;
    const sort = dom.scannerSortSelect.value;
    if (!code) return;

    dom.runMarketScanBtn.disabled = true;
    const originalText = dom.runMarketScanBtn.innerHTML;
    dom.runMarketScanBtn.textContent = 'Scanning...';
    dom.marketScannerBody.innerHTML = `
      <tr>
        <td colspan="7" style="text-align: center; padding: 30px;">
          <div class="skeleton" style="height: 20px; width: 80%; margin: 10px auto;"></div>
          <div class="skeleton" style="height: 20px; width: 60%; margin: 10px auto;"></div>
        </td>
      </tr>`;

    try {
      const data = await api(`/api/scanner/scan?plate_code=${code}&sort_by=${sort}`);
      if (data && data.results) {
        state.scannerResults = data.results;
        renderScannerResults();
      } else {
        dom.marketScannerBody.innerHTML = `
          <tr>
            <td colspan="7" style="text-align: center; color: var(--rose); padding: 30px;">
              Failed to fetch scan results. Check OpenD connection.
            </td>
          </tr>`;
      }
    } catch (e) {
      console.error(e);
    } finally {
      dom.runMarketScanBtn.disabled = false;
      dom.runMarketScanBtn.innerHTML = originalText;
    }
  }

  function renderScannerResults() {
    let results = state.scannerResults || [];
    
    // Derived / Leveraged stocks filter toggle
    const hideDerived = document.getElementById('filterDerivedStocks')?.checked;
    if (hideDerived) {
      const derivedKeywords = [
        "TQQQ", "SQQQ", "SOXL", "SOXS", "UVXY", "VIXY", "SPXS", "SPXL", "UPRO", "SDOW", "UDOW", "FAS", "FAZ", 
        "LABD", "LABU", "TECL", "TECS", "BOIL", "KOLD", "YINN", "YANG", "GUSH", "DRIP", "DPST", "DRN", "NUGT", "DUST"
      ];
      results = results.filter(r => {
        const t = r.ticker.toUpperCase();
        const n = (r.name || "").toUpperCase();
        // Check if ticker matches a known leverage list or description mentions leverage/yield/index share
        const matchesKeyword = derivedKeywords.some(kw => t.includes(kw));
        const mentionsDerived = n.includes("3X") || n.includes("2X") || n.includes("BEAR") || n.includes("BULL") || n.includes("LEVERAGED") || n.includes("DAILY ACTIVE");
        return !matchesKeyword && !mentionsDerived;
      });
    }

    if (results.length === 0) {
      dom.marketScannerBody.innerHTML = `
        <tr>
          <td colspan="7" style="text-align: center; color: var(--text-muted); padding: 30px;">
            No stocks found meeting the criteria.
          </td>
        </tr>`;
      return;
    }

    dom.marketScannerBody.innerHTML = results.slice(0, 15).map(r => {
      const inWatchlist = state.watchlist.includes(r.ticker);
      const changeClass = r.change_percent >= 0 ? 'gainer' : 'loser';
      const changeSign = r.change_percent >= 0 ? '+' : '';
      
      const buttonHtml = inWatchlist 
        ? `<button class="watchlist-action-btn remove-from-watchlist-btn" data-ticker="${r.ticker}" style="background: rgba(225, 29, 72, 0.1); color: var(--rose); border: 1px solid rgba(225, 29, 72, 0.2); border-radius: 4px; padding: 4px 8px; font-size: 0.76rem; cursor: pointer; transition: all 0.2s;">✕ Watchlist</button>`
        : `<button class="watchlist-action-btn add-to-watchlist-btn" data-ticker="${r.ticker}" style="background: rgba(16, 185, 129, 0.1); color: var(--emerald); border: 1px solid rgba(16, 185, 129, 0.2); border-radius: 4px; padding: 4px 8px; font-size: 0.76rem; cursor: pointer; transition: all 0.2s;">+ Watchlist</button>`;

      return `
        <tr>
          <td><strong class="ticker-link" data-ticker="${r.ticker}">${r.ticker}</strong></td>
          <td style="color: var(--text-secondary); font-size: 0.84rem;">${r.name}</td>
          <td>$${fmt(r.price)}</td>
          <td class="${changeClass}"><strong>${changeSign}${fmt(r.change_percent)}%</strong></td>
          <td>${fmtInt(r.volume)}</td>
          <td>$${fmtInt(r.turnover)}</td>
          <td>${buttonHtml}</td>
        </tr>`;
    }).join('');

    // Bind action button events
    dom.marketScannerBody.querySelectorAll('.add-to-watchlist-btn').forEach(btn => {
      btn.addEventListener('click', async () => {
        const ticker = btn.dataset.ticker;
        btn.disabled = true;
        btn.textContent = 'Adding...';
        await addToWatchlist(ticker);
        renderScannerResults();
      });
    });

    dom.marketScannerBody.querySelectorAll('.remove-from-watchlist-btn').forEach(btn => {
      btn.addEventListener('click', async () => {
        const ticker = btn.dataset.ticker;
        btn.disabled = true;
        btn.textContent = 'Removing...';
        await removeFromWatchlist(ticker);
        renderScannerResults();
      });
    });
  }

  // â"€â"€ Chart Drawer and Rendering â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  let chartInstance = null;
  let volumeChartInstance = null;
  let candleSeries = null;
  let volumeSeries = null;

  // Automatically resize Lightweight Charts when container width changes
  const chartResizeObserver = new ResizeObserver((entries) => {
    for (let entry of entries) {
      const newWidth = entry.contentRect.width;
      if (newWidth > 0) {
        if (chartInstance) {
          try { chartInstance.resize(newWidth, 350); } catch (e) {}
        }
        if (volumeChartInstance) {
          try { volumeChartInstance.resize(newWidth, 120); } catch (e) {}
        }
      }
    }
  });

  async function openChartDrawer(ticker, days = 250) {
    if (!ticker) return;
    
    // Normalize ticker
    ticker = ticker.replace('US.', '').toUpperCase();
    
    // If same ticker is already loaded, just open the drawer without recreating
    if (state._tvWidgetTicker === ticker && dom.chartDrawer.classList.contains('open')) {
      return;
    }
    
    state.activeChartTicker = ticker;
    dom.chartTicker.textContent = ticker;
    dom.chartDrawer.classList.add('open');
    
    // Start observing chart container for resize now that drawer is open
    if (dom.candleChart) {
      chartResizeObserver.observe(dom.candleChart);
    }
    
    // Fetch TradingView indicators in parallel
    fetchAndRenderTradingViewSignals(ticker);
    
    // Fetch Top Options in parallel
    fetchAndRenderChartOptions(ticker);

    // Initialize TradingView Widget â€" only recreate if ticker changed
    if (typeof TradingView !== 'undefined') {
      if (state._tvWidgetTicker !== ticker) {
        state._tvWidgetTicker = ticker;
        try {
          // Clear old widget content
          document.getElementById('tradingviewWidget').innerHTML = '';
          new TradingView.widget({
            "autosize": true,
            "symbol": ticker,
            "interval": "D",
            "timezone": "Etc/UTC",
            "theme": "dark",
            "style": "1",
            "locale": "en",
            "enable_publishing": false,
            "hide_side_toolbar": false,
            "allow_symbol_change": true,
            "container_id": "tradingviewWidget"
          });
        } catch (err) {
          console.error("Error creating TV widget:", err);
        }
      }
    } else {
      document.getElementById('tradingviewWidget').innerHTML = 
        '<div style="display:flex;align-items:center;justify-content:center;height:100%;color:var(--rose)">TradingView Widget script failed to load.</div>';
    }
  }

  async function fetchAndRenderChartOptions(ticker) {
  const callsBody = document.getElementById('chartCallsBody');
  const putsBody = document.getElementById('chartPutsBody');
  const status = document.getElementById('chartOptionsStatus');

  if (!callsBody || !putsBody) return;
  
  status.textContent = 'Scanning...';
  status.style.color = 'var(--text-secondary)';
  callsBody.innerHTML = '<tr><td colspan="13" style="text-align: center; color: var(--text-muted); padding: 15px;">Scanning options chain...</td></tr>';
  putsBody.innerHTML = '<tr><td colspan="13" style="text-align: center; color: var(--text-muted); padding: 15px;">Scanning options chain...</td></tr>';
  
  const data = await api('/api/stock/' + ticker + '/options');
  if (data && data.status === 'ok') {
    status.textContent = 'Updated';
    status.style.color = 'var(--emerald)';
    
    const renderRows = (opts, isCallClass) => {
      if (!opts || opts.length === 0) return '<tr><td colspan="13" style="text-align: center; color: var(--text-muted); padding: 15px;">No valid options found</td></tr>';
      return opts.map((r) => {
        const gc = gradeClass(r.grade);
        return `<tr>
          <td><strong>${r.score}</strong></td>
          <td><span class="grade-inline grade-badge-sm ${gc}">${r.grade || '?'}</span></td>
          <td><span class="type-badge ${isCallClass}">${r.option_type}</span></td>
          <td>${fmt(r.strike)}</td>
          <td>${r.expiry || '-'}</td>
          <td>${r.dte}</td>
          <td style="color:var(--purple);font-weight:600">${fmt(r.premium)}</td>
          <td>${fmtPct(r.iv)}</td>
          <td>${fmtPctRaw(r.iv_percentile)}</td>
          <td>${fmt(r.delta, 3)}</td>
          <td>${fmtInt(r.volume)}</td>
          <td>${fmtInt(r.open_interest)}</td>
          <td style="max-width:200px;white-space:normal;font-size:0.76rem;color:var(--text-secondary)">${r.signal || '-'}</td>
        </tr>`;
      }).join('');
    };

    callsBody.innerHTML = renderRows(data.calls, 'call');
    putsBody.innerHTML = renderRows(data.puts, 'put');
  } else {
    status.textContent = 'Failed';
    status.style.color = 'var(--rose)';
    callsBody.innerHTML = '<tr><td colspan="13" style="text-align: center; color: var(--rose); padding: 15px;">Error scanning options</td></tr>';
    putsBody.innerHTML = '<tr><td colspan="13" style="text-align: center; color: var(--rose); padding: 15px;">Error scanning options</td></tr>';
  }
}


  async function fetchAndRenderTradingViewSignals(ticker) {
    const badge = $('#tvSummaryBadge');
    const votes = $('#tvSignalVotes');
    const metrics = $('#tvMetrics');

    if (!badge || !votes || !metrics) return;

    badge.className = '';
    badge.style.background = 'rgba(255, 255, 255, 0.05)';
    badge.style.color = 'var(--text-secondary)';
    badge.textContent = 'Loading...';
    votes.textContent = 'Buy: - | Sell: - | Neutral: -';
    metrics.innerHTML = '';

    const data = await api(`/api/stock/tradingview?ticker=${ticker}`);
    if (data && data.status === 'ok') {
      const rec = data.summary.RECOMMENDATION || 'NEUTRAL';
      badge.textContent = rec;
      
      // Style badge according to signal
      if (rec.includes('BUY')) {
        badge.style.background = 'rgba(16, 185, 129, 0.15)';
        badge.style.color = 'var(--emerald)';
      } else if (rec.includes('SELL')) {
        badge.style.background = 'rgba(225, 29, 72, 0.15)';
        badge.style.color = 'var(--rose)';
      } else {
        badge.style.background = 'rgba(255, 255, 255, 0.08)';
        badge.style.color = 'var(--text-secondary)';
      }

      votes.innerHTML = `Buy: <strong style="color:var(--emerald)">${data.summary.BUY}</strong> | Sell: <strong style="color:var(--rose)">${data.summary.SELL}</strong> | Neutral: <strong>${data.summary.NEUTRAL}</strong>`;

      const ind = data.indicators;
      const metricsList = [
        { name: 'RSI (14)', val: fmt(ind.RSI) },
        { name: 'CCI (20)', val: fmt(ind.CCI) },
        { name: 'ADX (14)', val: fmt(ind.ADX) },
        { name: 'Stoch RSI (K/D)', val: `${fmt(ind.Stoch_RSI_K)} / ${fmt(ind.Stoch_RSI_D)}` },
        { name: 'MACD (Val/Sig)', val: `${fmt(ind.MACD_macd)} / ${fmt(ind.MACD_signal)}` },
        { name: 'SMA (10/20)', val: `${fmt(ind.SMA10)} / ${fmt(ind.SMA20)}` },
      ];

      metrics.innerHTML = metricsList.map(m => `
        <div style="display:flex; justify-content:space-between; padding:4px 0; border-bottom:1px solid rgba(255,255,255,0.02);">
          <span style="color:var(--text-muted);">${m.name}:</span>
          <strong style="color:var(--text-primary); font-variant-numeric:tabular-nums;">${m.val}</strong>
        </div>
      `).join('');
    } else {
      badge.textContent = 'ERROR';
      badge.style.background = 'rgba(225, 29, 72, 0.1)';
      badge.style.color = 'var(--rose)';
      votes.textContent = 'Could not fetch TradingView indicators.';
    }

    try {
      const res = await api('/api/stock/' + encodeURIComponent(ticker) + '/rating');
      const rc = document.getElementById('chartRatingContent');
      const rs = document.getElementById('chartRatingStatus');
      if (res && res.status === 'ok' && res.rating) {
        const r = res.rating;
        document.getElementById('crScore').textContent = r.score.toFixed(0) + '/100';
        document.getElementById('crGrade').textContent = r.grade;
        document.getElementById('crTrend').textContent = r.trend || '-';
        document.getElementById('crBias').textContent = r.options_bias || '-';
        document.getElementById('crSignals').innerHTML = r.signals.map(s => '<li>' + s + '</li>').join('');
        
        if (rs) {
          rs.textContent = 'Updated';
          rs.style.color = 'var(--emerald)';
        }
        if (rc) rc.style.display = 'block';
      } else {
        if (rs) {
          rs.textContent = 'Failed';
          rs.style.color = 'var(--rose)';
        }
      }
    } catch(err) {
      const rs = document.getElementById('chartRatingStatus');
      if (rs) rs.textContent = 'Error';
    }
  }

  function getNextBusinessDays(startDateStr, count) {
    const dates = [];
    let curr = new Date(startDateStr);
    while (dates.length < count) {
      curr.setDate(curr.getDate() + 1);
      const day = curr.getDay();
      if (day !== 0 && day !== 6) { // skip weekends
        dates.push(curr.toISOString().split('T')[0]);
      }
    }
    return dates;
  }

  function calculatePrediction(candles, predictionDays = 15) {
    if (candles.length < 10) return [];
    
    // Fit linear regression over last 30 candles
    const sampleSize = Math.min(candles.length, 30);
    const subset = candles.slice(-sampleSize);
    
    let sumX = 0, sumY = 0, sumXX = 0, sumXY = 0;
    for (let i = 0; i < sampleSize; i++) {
      const y = Number(subset[i].close);
      const x = i;
      sumX += x;
      sumY += y;
      sumXX += x * x;
      sumXY += x * y;
    }
    
    const slope = (sampleSize * sumXY - sumX * sumY) / (sampleSize * sumXX - sumX * sumX);
    const intercept = (sumY - slope * sumX) / sampleSize;
    
    // Connect to the last candle
    const lastCandle = candles[candles.length - 1];
    const predictionData = [{
      time: lastCandle.time,
      value: Number(lastCandle.close)
    }];
    
    // Generate future dates
    const futureDates = getNextBusinessDays(lastCandle.time, predictionDays);
    for (let i = 0; i < predictionDays; i++) {
      const projectedX = (sampleSize - 1) + (i + 1);
      const projectedPrice = slope * projectedX + intercept;
      
      predictionData.push({
        time: futureDates[i],
        value: projectedPrice
      });
    }
    
    return predictionData;
  }

  function calculateGaps(candles) {
    const gaps = [];
    for (let i = 1; i < candles.length; i++) {
      const prev = candles[i-1];
      const curr = candles[i];
      if (Number(curr.low) > Number(prev.high)) {
        // Gap Up
        gaps.push({
          price: (Number(prev.high) + Number(curr.low)) / 2,
          bottom: Number(prev.high),
          top: Number(curr.low),
          type: 'up',
          index: i
        });
      } else if (Number(curr.high) < Number(prev.low)) {
        // Gap Down
        gaps.push({
          price: (Number(curr.high) + Number(prev.low)) / 2,
          bottom: Number(curr.high),
          top: Number(prev.low),
          type: 'down',
          index: i
        });
      }
    }
    
    // Determine unfilled gaps
    const unfilledGaps = [];
    for (let gap of gaps) {
      let filled = false;
      for (let j = gap.index; j < candles.length; j++) {
        const c = candles[j];
        if (gap.type === 'up' && Number(c.low) <= gap.bottom) {
          filled = true;
          break;
        }
        if (gap.type === 'down' && Number(c.high) >= gap.top) {
          filled = true;
          break;
        }
      }
      if (!filled) {
        unfilledGaps.push(gap);
      }
    }
    return unfilledGaps;
  }

  function renderTradingViewChart(candles) {
    dom.candleChart.innerHTML = '';
    dom.volumeChart.innerHTML = '';
    
    const width = dom.candleChart.clientWidth || 450;
    
    chartInstance = LightweightCharts.createChart(dom.candleChart, {
      width: width,
      height: 350,
      layout: {
        background: { type: 'solid', color: '#0a0e17' },
        textColor: '#94a3b8',
      },
      grid: {
        vertLines: { color: 'rgba(255, 255, 255, 0.05)' },
        horzLines: { color: 'rgba(255, 255, 255, 0.05)' },
      },
      crosshair: {
        mode: LightweightCharts.CrosshairMode.Normal,
      },
      timeScale: {
        borderColor: 'rgba(255, 255, 255, 0.1)',
      },
    });

    candleSeries = chartInstance.addSeries(LightweightCharts.CandlestickSeries, {
      upColor: '#10b981',
      downColor: '#f43f5e',
      borderVisible: false,
      wickUpColor: '#10b981',
      wickDownColor: '#f43f5e',
    });

    volumeChartInstance = LightweightCharts.createChart(dom.volumeChart, {
      width: width,
      height: 120,
      layout: {
        background: { type: 'solid', color: '#0a0e17' },
        textColor: '#94a3b8',
      },
      grid: {
        vertLines: { color: 'rgba(255, 255, 255, 0.05)' },
        horzLines: { color: 'rgba(255, 255, 255, 0.05)' },
      },
      timeScale: {
        borderColor: 'rgba(255, 255, 255, 0.1)',
        visible: true,
      },
    });

    volumeSeries = volumeChartInstance.addSeries(LightweightCharts.HistogramSeries, {
      priceFormat: {
        type: 'volume',
      },
      priceScaleId: '',
    });



    const validCandles = candles.filter(c => c.time && typeof c.time === 'string' && c.time.length === 10);

    const formattedCandles = validCandles.map(c => ({
      time: c.time,
      open: Number(c.open),
      high: Number(c.high),
      low: Number(c.low),
      close: Number(c.close)
    }));

    const formattedVolume = validCandles.map(c => ({
      time: c.time,
      value: Number(c.volume),
      color: Number(c.close) >= Number(c.open) ? 'rgba(16, 185, 129, 0.3)' : 'rgba(244, 63, 94, 0.3)'
    }));

    candleSeries.setData(formattedCandles);
    volumeSeries.setData(formattedVolume);

    if (state.showGapFills) {
      const unfilled = calculateGaps(validCandles);
      const recentGaps = unfilled.slice(-5);
      recentGaps.forEach(gap => {
        try {
          candleSeries.createPriceLine({
            price: gap.price,
            color: gap.type === 'up' ? '#10b981' : '#f43f5e',
            lineWidth: 1.5,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            axisLabelVisible: true,
            title: `GAP (${gap.type.toUpperCase()})`,
          });
        } catch (e) {
          console.error(e);
        }
      });
    }

    if (state.showPrediction) {
      const predictionData = calculatePrediction(validCandles);
      if (predictionData.length > 0) {
        try {
          const predictionSeries = chartInstance.addSeries(LightweightCharts.LineSeries, {
            color: '#06b6d4',
            lineWidth: 2,
            lineStyle: LightweightCharts.LineStyle.Dashed,
            title: 'PREDICTION',
          });
          predictionSeries.setData(predictionData);
        } catch (e) {
          console.error(e);
        }
      }
    }

    chartInstance.timeScale().fitContent();
    volumeChartInstance.timeScale().fitContent();

    chartInstance.timeScale().subscribeVisibleTimeRangeChange(range => {
      if (range) {
        try { volumeChartInstance.timeScale().setVisibleRange(range); } catch (e) {}
      }
    });
    volumeChartInstance.timeScale().subscribeVisibleTimeRangeChange(range => {
      if (range) {
        try { chartInstance.timeScale().setVisibleRange(range); } catch (e) {}
      }
    });
  }

  function closeChartDrawer() {
    dom.chartDrawer.classList.remove('open');
    state.activeChartTicker = null;
    state._tvWidgetTicker = null;
    state.lastLoadedCandles = null;
    chartInstance = null;
    volumeChartInstance = null;
    // Stop observing chart container when drawer closes
    if (dom.candleChart) {
      chartResizeObserver.unobserve(dom.candleChart);
    }
  }

  // â"€â"€ Event Bindings â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  function bindEvents() {
    // Scan button
    dom.scanNowBtn.addEventListener('click', triggerScan);

    // Scanner tabs
    document.querySelectorAll('.scanner-tab').forEach((tab) => {
      tab.addEventListener('click', () => {
        document.querySelectorAll('.scanner-tab').forEach(t => t.classList.remove('active'));
        tab.classList.add('active');
        state.activeTab = tab.dataset.tab;
        
        const filterSection = document.querySelector('.filter-section');
        
        // helper: hide everything, then show only what the active tab needs
        const hideAll = () => {
          dom.topPicksGrid.style.display = 'none';
          dom.calendarTopPicksGrid.style.display = 'none';
          if ($('#topPicksSection')) $('#topPicksSection').style.display = 'none';
          if ($('#watchlistSection')) $('#watchlistSection').style.display = 'none';
          if (filterSection) filterSection.style.display = 'none';
          document.getElementById('resultsSection').style.display = 'none';
          dom.calendarSection.style.display = 'none';
          dom.marketScannerSection.style.display = 'none';
          dom.youtubeSection.style.display = 'none';
          if (dom.faqSection) dom.faqSection.style.display = 'none';
        };

        hideAll();

        if (state.activeTab === 'singles') {
          dom.topPicksGrid.style.display = '';
          $('#topPicksSection').style.display = '';
          $('#watchlistSection').style.display = '';
          if (filterSection) filterSection.style.display = '';
          document.getElementById('resultsSection').style.display = '';
          requestAnimationFrame(() => applyFiltersAndRender());
        } else if (state.activeTab === 'calendars') {
          dom.calendarTopPicksGrid.style.display = '';
          $('#topPicksSection').style.display = '';
          $('#watchlistSection').style.display = '';
          if (filterSection) filterSection.style.display = '';
          dom.calendarSection.style.display = '';
          requestAnimationFrame(() => applyFiltersAndRender());
        } else if (state.activeTab === 'market_scanner') {
          dom.marketScannerSection.style.display = '';
          renderScannerResults();
        } else if (state.activeTab === 'youtube_picks') {
          if (filterSection) filterSection.style.display = '';
          dom.youtubeSection.style.display = '';
          requestAnimationFrame(() => applyFiltersAndRender());
          if (state.youtubeResults.length === 0) {
            fetchYoutubeResults();
          }
        } else if (state.activeTab === 'faq') {
          if (dom.faqSection) dom.faqSection.style.display = '';
        }
      });
    });

    dom.runMarketScanBtn.addEventListener('click', runMarketScan);
    
    dom.calendarTable.querySelectorAll('th[data-key]').forEach((th) => {
      th.addEventListener('click', () => handleSort(th.dataset.key));
    });


    // Sort headers
    dom.resultsTable.querySelectorAll('th[data-key]').forEach((th) => {
      th.addEventListener('click', () => handleSort(th.dataset.key));
    });
    dom.youtubeTable.querySelectorAll('th[data-key]').forEach((th) => {
      th.addEventListener('click', () => handleSort(th.dataset.key));
    });

    // Type toggle
    dom.typeToggle.querySelectorAll('.toggle-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.settings.option_type = btn.dataset.value;
        syncFiltersToUI();
        requestAnimationFrame(() => applyFiltersAndRender());
        saveSettings();
      });
    });

    // Filter inputs (debounced)
    let filterTimeout;
    function onFilterChange() {
      clearTimeout(filterTimeout);
      filterTimeout = setTimeout(() => {
        readFiltersFromUI();
        requestAnimationFrame(() => applyFiltersAndRender());
        saveSettings();
      }, 300);
    }
    dom.filterMinDTE.addEventListener('input', onFilterChange);
    dom.filterMaxDTE.addEventListener('input', onFilterChange);
    dom.filterMaxPremium.addEventListener('input', onFilterChange);

    // Min Score slider
    dom.filterMinScore.addEventListener('input', () => {
      dom.minScoreValue.textContent = dom.filterMinScore.value;
      onFilterChange();
    });

    // Refresh interval
    dom.filterRefreshInterval.addEventListener('change', () => {
      readFiltersFromUI();
      saveSettings();
      startCountdown();
    });

    // Watchlist mode toggle
    if (dom.watchlistModeToggle) {
      dom.watchlistModeToggle.querySelectorAll('.toggle-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
          const mode = btn.dataset.mode;
          if (mode === 'custom') {
            state.settings.use_dynamic_watchlist = false;
          } else {
            state.settings.use_dynamic_watchlist = true;
            state.settings.dynamic_watchlist_mode = mode; // "opportunity" or "sector"
          }
          syncFiltersToUI();
          saveSettings().then(() => {
            // Trigger an immediate scan refresh when changing modes
            triggerScan();
          });
        });
      });
    }

    // Dynamic watchlist configs change handlers
    if (dom.dynamicWatchlistSector) {
      dom.dynamicWatchlistSector.addEventListener('change', () => {
        readFiltersFromUI();
        saveSettings().then(() => {
          triggerScan();
        });
      });
    }
    if (dom.dynamicWatchlistLimit) {
      dom.dynamicWatchlistLimit.addEventListener('change', () => {
        readFiltersFromUI();
        saveSettings().then(() => {
          triggerScan();
        });
      });
    }

    // Watchlist add
    dom.watchlistAddBtn.addEventListener('click', () => {
      dom.watchlistInputWrap.classList.toggle('visible');
      if (dom.watchlistInputWrap.classList.contains('visible')) {
        dom.watchlistInput.value = '';
        dom.watchlistInput.focus();
      }
    });
    dom.watchlistConfirmBtn.addEventListener('click', () => {
      const ticker = dom.watchlistInput.value.trim();
      if (ticker) {
        addToWatchlist(ticker);
        dom.watchlistInput.value = '';
        dom.watchlistInputWrap.classList.remove('visible');
      }
    });
    dom.watchlistInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter') dom.watchlistConfirmBtn.click();
      if (e.key === 'Escape') dom.watchlistInputWrap.classList.remove('visible');
    });

    // Chart Drawer event handlers
    dom.chartCloseBtn.addEventListener('click', closeChartDrawer);

    if (dom.toggleGapFillsBtn) {
      dom.toggleGapFillsBtn.addEventListener('click', () => {
        state.showGapFills = !state.showGapFills;
        dom.toggleGapFillsBtn.classList.toggle('active', state.showGapFills);
        if (state.lastLoadedCandles) {
          renderTradingViewChart(state.lastLoadedCandles);
        }
      });
    }

    if (dom.togglePredictionBtn) {
      dom.togglePredictionBtn.addEventListener('click', () => {
        state.showPrediction = !state.showPrediction;
        dom.togglePredictionBtn.classList.toggle('active', state.showPrediction);
        if (state.lastLoadedCandles) {
          renderTradingViewChart(state.lastLoadedCandles);
        }
      });
    }

    if (dom.timeframeSelector) {
      dom.timeframeSelector.querySelectorAll('.timeframe-btn').forEach(btn => {
        btn.addEventListener('click', () => {
          dom.timeframeSelector.querySelectorAll('.timeframe-btn').forEach(b => b.classList.remove('active'));
          btn.classList.add('active');
          const days = parseInt(btn.dataset.days);
          if (state.activeChartTicker) {
            openChartDrawer(state.activeChartTicker, days);
          }
        });
      });
    }

    // Event delegation for opening charts from table tickers and cards
    dom.resultsBody.addEventListener('click', (e) => {
      const strong = e.target.closest('strong');
      if (strong && strong.parentElement.cellIndex === 2) {
        openChartDrawer(strong.textContent);
      }
    });
    dom.calendarBody.addEventListener('click', (e) => {
      const strong = e.target.closest('strong');
      if (strong && strong.parentElement.cellIndex === 2) {
        openChartDrawer(strong.textContent);
      }
    });
    dom.youtubeBody.addEventListener('click', (e) => {
      const strong = e.target.closest('strong');
      if (strong && strong.parentElement.cellIndex === 2) {
        openChartDrawer(strong.textContent);
      }
    });
    dom.marketScannerBody.addEventListener('click', (e) => {
      const strong = e.target.closest('strong');
      if (strong && strong.parentElement.cellIndex === 0) {
        openChartDrawer(strong.textContent);
      }
    });
    dom.topPicksGrid.addEventListener('click', (e) => {
      const tickerEl = e.target.closest('.hero-ticker');
      if (tickerEl) {
        openChartDrawer(tickerEl.textContent);
      }
    });
    dom.calendarTopPicksGrid.addEventListener('click', (e) => {
      const tickerEl = e.target.closest('.hero-ticker');
      if (tickerEl) {
        openChartDrawer(tickerEl.textContent);
      }
    });

    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape') closeChartDrawer();
    });

    // Sidebar Drag-to-Resize Implementation
    function initResizeHandle() {
      const handle = document.getElementById('drawerResizeHandle');
      const drawer = dom.chartDrawer;
      let isResizing = false;
      let startX = 0;
      let startWidth = 0;

      if (!handle || !drawer) return;

      const onMouseDown = (e) => {
        isResizing = true;
        startX = e.clientX;
        startWidth = parseInt(document.defaultView.getComputedStyle(drawer).width, 10);
        drawer.classList.add('resizing');
        handle.classList.add('resizing');
        document.body.classList.add('is-resizing');
        document.body.style.cursor = 'ew-resize';
        document.body.style.userSelect = 'none';
        e.preventDefault();
      };

      let resizeRaf = null;
      const onMouseMove = (e) => {
        if (!isResizing) return;
        if (resizeRaf) cancelAnimationFrame(resizeRaf);
        resizeRaf = requestAnimationFrame(() => {
          const deltaX = startX - e.clientX;
          let newWidth = startWidth + deltaX;

          if (newWidth < 350) newWidth = 350;
          if (newWidth > window.innerWidth * 0.85) newWidth = window.innerWidth * 0.85;

          drawer.style.width = `${newWidth}px`;
        });
      };

      const onMouseUp = () => {
        if (isResizing) {
          isResizing = false;
          drawer.classList.remove('resizing');
          handle.classList.remove('resizing');
          document.body.classList.remove('is-resizing');
          document.body.style.cursor = '';
          document.body.style.userSelect = '';
        }
      };

      handle.addEventListener('mousedown', onMouseDown);
      document.addEventListener('mousemove', onMouseMove);
      document.addEventListener('mouseup', onMouseUp);

      // Touch events for mobile/tablet support
      const onTouchStart = (e) => {
        isResizing = true;
        startX = e.touches[0].clientX;
        startWidth = parseInt(document.defaultView.getComputedStyle(drawer).width, 10);
        drawer.classList.add('resizing');
        handle.classList.add('resizing');
        document.body.classList.add('is-resizing');
        document.body.style.userSelect = 'none';
      };

      let touchRaf = null;
      const onTouchMove = (e) => {
        if (!isResizing) return;
        if (touchRaf) cancelAnimationFrame(touchRaf);
        touchRaf = requestAnimationFrame(() => {
          const deltaX = startX - e.touches[0].clientX;
          let newWidth = startWidth + deltaX;

          if (newWidth < 350) newWidth = 350;
          if (newWidth > window.innerWidth * 0.85) newWidth = window.innerWidth * 0.85;

          drawer.style.width = `${newWidth}px`;
        });
        if (e.cancelable) e.preventDefault();
      };

      const onTouchEnd = () => {
        if (isResizing) {
          isResizing = false;
          drawer.classList.remove('resizing');
          handle.classList.remove('resizing');
          document.body.classList.remove('is-resizing');
          document.body.style.userSelect = '';
        }
      };

      handle.addEventListener('touchstart', onTouchStart, { passive: true });
      document.addEventListener('touchmove', onTouchMove, { passive: false });
      document.addEventListener('touchend', onTouchEnd);
    }

    // Scoring & Methodology Modal Controls
    const scoringInfoBtn = document.getElementById('scoringInfoBtn');
    const closeMethodologyBtn = document.getElementById('closeMethodologyBtn');
    const methodologyModal = document.getElementById('methodologyModal');
    if (scoringInfoBtn && methodologyModal) {
      scoringInfoBtn.addEventListener('click', () => {
        methodologyModal.style.display = 'flex';
      });
    }
    if (closeMethodologyBtn && methodologyModal) {
      closeMethodologyBtn.addEventListener('click', () => {
        methodologyModal.style.display = 'none';
      });
    }
    if (methodologyModal) {
      methodologyModal.addEventListener('click', (e) => {
        if (e.target === methodologyModal) {
          methodologyModal.style.display = 'none';
        }
      });
    }

    // Derived stocks filter checkbox event listener
    const filterDerivedStocks = document.getElementById('filterDerivedStocks');
    if (filterDerivedStocks) {
      filterDerivedStocks.addEventListener('change', () => {
        requestAnimationFrame(() => renderScannerResults());
      });
    }

    initResizeHandle();
  }

  // â"€â"€ Init â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  async function init() {
    loadPrefs();
    syncFiltersToUI();
    bindEvents();
    updateSortUI();

    // Don't observe candle chart on init â€" will be connected lazily when drawer opens

    // Fetch setup data first so the UI knows the correct watchlist and scan mode
    await Promise.all([
      fetchSettings(),
      fetchWatchlist(),
      fetchStatus(),
      fetchScannerPlates(),
    ]);

    // Force scan immediately on startup with the loaded watchlist setup
    await triggerScan();
    state._initialLoadDone = true;

    // Start auto-refresh countdown
    startCountdown();

    // Periodic status check (every 30s)
    setInterval(fetchStatus, 30000);
  }

  // â"€â"€ Boot â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€â"€
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();

  //  Stock Rating Modal Logic 
  const stockRatingModal = document.getElementById('stockRatingModal');
  const closeStockRatingBtn = document.getElementById('closeStockRatingBtn');

  if (closeStockRatingBtn && stockRatingModal) {
    closeStockRatingBtn.addEventListener('click', () => {
      stockRatingModal.style.display = 'none';
    });
  }

  document.body.addEventListener('click', async (e) => {
    if (e.target.classList.contains('ticker-link')) {
      const ticker = e.target.dataset.ticker;
      if (!ticker) return;

      stockRatingModal.style.display = 'flex';
      document.getElementById('srTicker').textContent = ticker;
      document.getElementById('srPrice').textContent = 'Loading...';
      document.getElementById('srLoading').style.display = 'block';
      document.getElementById('srContent').style.display = 'none';

      try {
        const res = await api(`/api/stock/` + encodeURIComponent(ticker) + `/rating`);
        if (res && res.status === 'ok' && res.rating) {
          const r = res.rating;
          document.getElementById('srPrice').textContent = '$' + fmt(r.price);
          document.getElementById('srGrade').textContent = r.grade;
          document.getElementById('srScore').textContent = r.score.toFixed(0) + '/100';
          document.getElementById('srRsi').textContent = r.rsi ? r.rsi.toFixed(1) : 'N/A';
          document.getElementById('srTrend').textContent = r.trend || '-';
          document.getElementById('srBias').textContent = r.options_bias || '-';
          
          const signalsList = document.getElementById('srSignals');
          signalsList.innerHTML = r.signals.map(s => `<li>${s}</li>`).join('');
          
          document.getElementById('srLoading').style.display = 'none';
          document.getElementById('srContent').style.display = 'flex';
        } else {
          document.getElementById('srLoading').textContent = 'Failed to load rating.';
        }
      } catch (err) {
        document.getElementById('srLoading').textContent = 'Error loading rating.';
      }
    }
  });





