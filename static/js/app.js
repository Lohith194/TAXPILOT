/* TAXPILOT Main Application — Profile Wizard, 3D Duel, Charts, What-If Lab, PILOT AI & Report */

(function () {
  const TS = window.TS;
  const STORAGE_KEY = 'taxsaathi_profile_v1';
  const CHAT_STORAGE_KEY = 'taxpilot_chat_v1';
  const DEFAULT_CHAT_MESSAGES = [
    {
      role: 'bot',
      text: "Hi! I'm **PILOT AI** — Your Intelligent Tax Co-Pilot. Ask me about your result, tax slabs, HRA, Section 123 (earlier 80C), Section 126 (earlier 80D), NPS, or marginal relief. I only answer from TAXPILOT's verified notes.",
      sources: [],
    },
  ];

  function loadSessionChat() {
    try {
      const raw = sessionStorage.getItem(CHAT_STORAGE_KEY);
      if (!raw) return null;
      const parsed = JSON.parse(raw);
      return Array.isArray(parsed) && parsed.length ? parsed : null;
    } catch {
      return null;
    }
  }

  function persistSessionChat() {
    try {
      sessionStorage.setItem(CHAT_STORAGE_KEY, JSON.stringify(state.chatMessages.slice(-20)));
    } catch {
      // Ignore storage quota issues
    }
  }

  const METRO_CITIES_2026 = [
    'Delhi', 'Mumbai', 'Kolkata', 'Chennai',
    'Bengaluru', 'Hyderabad', 'Pune', 'Ahmedabad',
  ];
  const METRO_CITIES_2025 = ['Delhi', 'Mumbai', 'Kolkata', 'Chennai'];

  const PERSONAS = {
    rahul: {
      name: 'Rahul',
      tax_year: '2026-27',
      age_group: 'below_60',
      annual_salary: 1200000,
      interest_income: 8000,
      pays_rent: true,
      annual_rent: 300000,
      hra_received: 240000,
      basic_plus_da: 540000,
      city: 'Bengaluru',
      is_metro: true,
      sec_123: 50000,
      sec_126_self: 15000,
      sec_126_parents: 0,
      parents_senior: false,
      nps_self: 0,
    },
    priya: {
      name: 'Priya',
      tax_year: '2026-27',
      age_group: 'below_60',
      annual_salary: 800000,
      interest_income: 4000,
      pays_rent: false,
      annual_rent: 0,
      hra_received: 0,
      basic_plus_da: 0,
      city: '',
      is_metro: false,
      sec_123: 24000,
      sec_126_self: 0,
      sec_126_parents: 0,
      parents_senior: false,
      nps_self: 0,
    },
    suresh: {
      name: 'Suresh',
      tax_year: '2026-27',
      age_group: 'below_60',
      annual_salary: 2400000,
      interest_income: 0,
      pays_rent: true,
      annual_rent: 660000,
      hra_received: 540000,
      basic_plus_da: 1080000,
      city: 'Mumbai',
      is_metro: true,
      sec_123: 150000,
      sec_126_self: 25000,
      sec_126_parents: 50000,
      parents_senior: true,
      nps_self: 50000,
    },
  };

  function defaultProfile() {
    return {
      tax_year: '2026-27',
      age_group: 'below_60',
      annual_salary: 1200000,
      interest_income: 0,
      pays_rent: false,
      annual_rent: 0,
      hra_received: 0,
      basic_plus_da: 0,
      city: 'Bengaluru',
      is_metro: true,
      sec_123: 0,
      sec_126_self: 0,
      sec_126_parents: 0,
      parents_senior: false,
      nps_self: 0,
    };
  }

  const state = {
    view: 'landing',
    profile: loadSavedProfile() || defaultProfile(),
    result: null,
    labScenario: null,
    labResult: null,
    labDelta: null,
    labTimer: null,
    wizardIndex: 0,
    wizardDirection: 'next',
    chartRegime: 'new',
    chartStage: 'income',
    oppFilter: 'all',
    chatOpen: false,
    chatMessages: loadSessionChat() || [...DEFAULT_CHAT_MESSAGES],
    chatSuggestions: [
      'Why is my old regime tax higher?',
      'How is marginal relief calculated?',
      'Which cities get 50% HRA?',
      'Explain Section 123 (earlier 80C)',
    ],
    expandedSlabs: { new: false, old: false },
  };

  function loadSavedProfile() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      if (!raw) return null;
      return Object.assign(defaultProfile(), JSON.parse(raw));
    } catch {
      return null;
    }
  }

  function persistProfile() {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(state.profile));
    } catch {
      // Ignore storage quota issues
    }
  }

  function showToast(msg) {
    const el = document.getElementById('toast');
    if (!el) return;
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => el.classList.remove('show'), 2600);
  }

  function getMetroCities(year) {
    return year === '2025-26' ? METRO_CITIES_2025 : METRO_CITIES_2026;
  }

  function getWizardSteps() {
    const steps = ['year', 'age', 'salary', 'interest', 'rent'];
    if (state.profile.pays_rent) steps.push('hra');
    steps.push('sec123', 'sec126', 'nps', 'review');
    return steps;
  }

  /* ============================================
     VIEW ROUTING & NAVIGATION
     ============================================ */
  function setView(viewName, scrollTop = true) {
    state.view = viewName;
    document.querySelectorAll('.view-panel').forEach((p) => {
      p.classList.toggle('active', p.id === `view-${viewName}`);
    });
    document.querySelectorAll('[data-nav]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.nav === viewName);
    });
    updateYearSwitchUI();
    if (viewName === 'profile') renderWizard();
    if (viewName === 'dashboard') renderDashboard();
    if (viewName === 'lab') {
      ensureLabState();
      renderLab();
    }
    if (viewName === 'report') renderReport();
    if (scrollTop) window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  function updateYearSwitchUI() {
    document.querySelectorAll('[data-year]').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.year === state.profile.tax_year);
    });
  }

  /* ============================================
     LANDING MINI PREVIEW (Instant client estimate for hero demo)
     ============================================ */
  function quickNewTaxPreview(salary) {
    const taxable = Math.max(0, salary - 75000);
    const slabs = [
      [0, 400000, 0],
      [400000, 800000, 0.05],
      [800000, 1200000, 0.10],
      [1200000, 1600000, 0.15],
      [1600000, 2000000, 0.20],
      [2000000, 2400000, 0.25],
      [2400000, Infinity, 0.30],
    ];
    let tax = 0;
    for (const [lo, hi, r] of slabs) {
      if (taxable > lo) tax += (Math.min(taxable, hi) - lo) * r;
    }
    if (taxable <= 1200000) tax = Math.max(0, tax - Math.min(tax, 60000));
    else if (tax > taxable - 1200000) tax = taxable - 1200000;
    return Math.round(tax * 1.04);
  }

  function quickOldTaxPreview(salary) {
    // Assumes only standard deduction ₹50k for baseline preview
    const taxable = Math.max(0, salary - 50000);
    const slabs = [
      [0, 250000, 0],
      [250000, 500000, 0.05],
      [500000, 1000000, 0.20],
      [1000000, Infinity, 0.30],
    ];
    let tax = 0;
    for (const [lo, hi, r] of slabs) {
      if (taxable > lo) tax += (Math.min(taxable, hi) - lo) * r;
    }
    if (taxable <= 500000) tax = Math.max(0, tax - Math.min(tax, 12500));
    return Math.round(tax * 1.04);
  }

  function initHeroPreview() {
    const slider = document.getElementById('heroSalarySlider');
    if (!slider) return;
    const render = () => {
      const sal = Number(slider.value);
      const newT = quickNewTaxPreview(sal);
      const oldT = quickOldTaxPreview(sal);
      const diff = oldT - newT;
      document.getElementById('heroSalaryValue').textContent = TS.formatINR(sal);
      document.getElementById('heroNewTax').textContent = TS.formatINR(newT);
      document.getElementById('heroOldTax').textContent = TS.formatINR(oldT);
      const noteEl = document.getElementById('heroPreviewNote');
      if (newT === 0) {
        noteEl.innerHTML = '✨ <strong>₹0 tax zone!</strong> Standard deduction + Sec 156 (87A) rebate wipes it out.';
      } else if (sal === 1285000 || (sal > 1275000 && sal <= 1345000)) {
        noteEl.innerHTML = `🛡️ <strong>Marginal relief active!</strong> Tax before cess is capped above ₹12L taxable.`;
      } else {
        noteEl.innerHTML = `New saves <strong>${TS.formatINR(Math.abs(diff))}</strong> before personal deductions.`;
      }
      TS.updateSliderFill(slider, '#F4A259', 'rgba(255,255,255,0.2)');
    };
    slider.addEventListener('input', render);
    render();
  }

  /* ============================================
     PROFILE WIZARD (One card at a time)
     ============================================ */
  function renderWizard(errorMsg = '') {
    const container = document.getElementById('wizardCard');
    if (!container) return;

    const steps = getWizardSteps();
    if (state.wizardIndex >= steps.length) state.wizardIndex = steps.length - 1;
    if (state.wizardIndex < 0) state.wizardIndex = 0;

    const step = steps[state.wizardIndex];
    const pct = Math.round(((state.wizardIndex + 1) / steps.length) * 100);
    document.getElementById('wizardStepLabel').textContent = `Step ${state.wizardIndex + 1} of ${steps.length}`;
    document.getElementById('wizardProgressFill').style.width = `${pct}%`;

    const p = state.profile;
    const isSenior = p.age_group === '60_79' || p.age_group === '80_plus';
    const dSelfLimit = isSenior ? 50000 : 25000;
    const dParLimit = p.parents_senior ? 50000 : 25000;
    const metros = getMetroCities(p.tax_year);

    let bodyHTML = '';

    if (step === 'year') {
      bodyHTML = `
        <div class="wizard-q-eyebrow">Stop 1 · Money Profile</div>
        <h2 class="wizard-q-title">Which tax year are we planning?</h2>
        <p class="wizard-q-sub">Tax Year 2026-27 uses the new Income-tax Act, 2025 section numbers. Both labels are always shown side by side.</p>
        <div class="choice-grid">
          <button type="button" class="choice-card ${p.tax_year === '2026-27' ? 'selected' : ''}" data-set="tax_year" data-val="2026-27">
            <span class="choice-title">Tax Year 2026-27 (Default)</span>
            <span class="choice-sub">Apr 2026 – Mar 2027 · Income-tax Act, 2025 · 8 HRA metro cities</span>
          </button>
          <button type="button" class="choice-card ${p.tax_year === '2025-26' ? 'selected' : ''}" data-set="tax_year" data-val="2025-26">
            <span class="choice-title">FY 2025-26</span>
            <span class="choice-sub">Apr 2025 – Mar 2026 · Income-tax Act, 1961 · 4 HRA metro cities</span>
          </button>
        </div>
      `;
    } else if (step === 'age') {
      bodyHTML = `
        <div class="wizard-q-eyebrow">Age Group</div>
        <h2 class="wizard-q-title">Which age bracket are you in?</h2>
        <p class="wizard-q-sub">This adjusts the Old Regime nil-tax slab and your Section 126 (earlier 80D) health insurance cap.</p>
        <div class="choice-grid cols-3">
          <button type="button" class="choice-card ${p.age_group === 'below_60' ? 'selected' : ''}" data-set="age_group" data-val="below_60">
            <span class="choice-title">Below 60</span>
            <span class="choice-sub">₹2.5L nil slab (Old)</span>
          </button>
          <button type="button" class="choice-card ${p.age_group === '60_79' ? 'selected' : ''}" data-set="age_group" data-val="60_79">
            <span class="choice-title">60 – 79 yrs</span>
            <span class="choice-sub">₹3L nil slab (Old)</span>
          </button>
          <button type="button" class="choice-card ${p.age_group === '80_plus' ? 'selected' : ''}" data-set="age_group" data-val="80_plus">
            <span class="choice-title">80+ yrs</span>
            <span class="choice-sub">₹5L nil slab (Old)</span>
          </button>
        </div>
      `;
    } else if (step === 'salary') {
      const presets = [800000, 1200000, 1275000, 1285000, 1800000, 2400000];
      bodyHTML = `
        <div class="wizard-q-eyebrow">Annual Salary</div>
        <h2 class="wizard-q-title">What is your gross annual salary?</h2>
        <p class="wizard-q-sub">Include basic pay, allowances & bonus before deductions. Version 1 covers resident salaried income up to ₹50 lakh.</p>
        <div class="currency-input-wrap">
          <span class="currency-symbol">₹</span>
          <input id="wizInput" type="text" inputmode="numeric" class="currency-input" value="${p.annual_salary ? TS.formatINR(p.annual_salary).slice(1) : ''}" placeholder="12,00,000" data-field="annual_salary"/>
        </div>
        <div class="quick-chips">
          ${presets.map((v) => `<button type="button" class="chip-btn ${p.annual_salary === v ? 'active' : ''}" data-quick="annual_salary" data-val="${v}">${TS.formatCompactINR(v)}</button>`).join('')}
        </div>
        <div class="hint-box">Try <strong>₹12.85L</strong> to see New Regime marginal relief kick in automatically!</div>
      `;
    } else if (step === 'interest') {
      const presets = [0, 8000, 20000, 50000];
      bodyHTML = `
        <div class="wizard-q-eyebrow">Other Income</div>
        <h2 class="wizard-q-title">Any bank savings or FD interest?</h2>
        <p class="wizard-q-sub">Enter total annual interest earned. Leave ₹0 if none or unsure.</p>
        <div class="currency-input-wrap">
          <span class="currency-symbol">₹</span>
          <input id="wizInput" type="text" inputmode="numeric" class="currency-input" value="${p.interest_income ? TS.formatINR(p.interest_income).slice(1) : '0'}" placeholder="0" data-field="interest_income"/>
        </div>
        <div class="quick-chips">
          ${presets.map((v) => `<button type="button" class="chip-btn ${p.interest_income === v ? 'active' : ''}" data-quick="interest_income" data-val="${v}">${v === 0 ? 'None (₹0)' : TS.formatCompactINR(v)}</button>`).join('')}
        </div>
      `;
    } else if (step === 'rent') {
      bodyHTML = `
        <div class="wizard-q-eyebrow">Smart Branching</div>
        <h2 class="wizard-q-title">Do you pay house rent?</h2>
        <p class="wizard-q-sub">We only ask HRA questions if you pay rent — otherwise we skip right past them.</p>
        <div class="choice-grid">
          <button type="button" class="choice-card ${p.pays_rent ? 'selected' : ''}" data-set="pays_rent" data-val="true">
            <span class="choice-title">Yes, I pay rent</span>
            <span class="choice-sub">Let's check my Old Regime HRA exemption</span>
          </button>
          <button type="button" class="choice-card ${!p.pays_rent ? 'selected' : ''}" data-set="pays_rent" data-val="false">
            <span class="choice-title">No, skip HRA</span>
            <span class="choice-sub">Jump directly to investments</span>
          </button>
        </div>
      `;
    } else if (step === 'hra') {
      const cityOpts = metros.concat(['Other city (40%)']);
      const selectedCity = metros.includes(p.city) ? p.city : 'Other city (40%)';
      bodyHTML = `
        <div class="wizard-q-eyebrow">HRA Details · Old Regime Only</div>
        <h2 class="wizard-q-title">Tell us about your rent & HRA</h2>
        <p class="wizard-q-sub">Enter annual figures. Under ${p.tax_year}, <strong>${metros.length} metro cities</strong> qualify for the 50% cap.</p>
        <div class="field-grid">
          <div class="field-group">
            <label class="field-label" for="hraRent">Annual rent paid</label>
            <div class="currency-input-wrap">
              <span class="currency-symbol" style="font-size:1.1rem">₹</span>
              <input id="hraRent" type="text" inputmode="numeric" class="currency-input compact" data-field="annual_rent" value="${p.annual_rent ? TS.formatINR(p.annual_rent).slice(1) : ''}" placeholder="3,00,000"/>
            </div>
          </div>
          <div class="field-group">
            <label class="field-label" for="hraRecv">HRA received (annual)</label>
            <div class="currency-input-wrap">
              <span class="currency-symbol" style="font-size:1.1rem">₹</span>
              <input id="hraRecv" type="text" inputmode="numeric" class="currency-input compact" data-field="hra_received" value="${p.hra_received ? TS.formatINR(p.hra_received).slice(1) : ''}" placeholder="2,40,000"/>
            </div>
          </div>
          <div class="field-group">
            <label class="field-label" for="hraBasic">Basic pay + eligible DA</label>
            <div class="currency-input-wrap">
              <span class="currency-symbol" style="font-size:1.1rem">₹</span>
              <input id="hraBasic" type="text" inputmode="numeric" class="currency-input compact" data-field="basic_plus_da" value="${p.basic_plus_da ? TS.formatINR(p.basic_plus_da).slice(1) : ''}" placeholder="5,40,000"/>
            </div>
          </div>
          <div class="field-group">
            <label class="field-label" for="hraCity">City tier</label>
            <select id="hraCity" class="select-input">
              ${cityOpts.map((c) => `<option value="${TS.escapeHTML(c)}" ${c === selectedCity ? 'selected' : ''}>${TS.escapeHTML(c)}${c.includes('Other') ? '' : ' (50%)'}</option>`).join('')}
            </select>
          </div>
        </div>
        <div class="hint-box">50% metros for ${p.tax_year}: ${metros.join(', ')}. All other cities use 40%.</div>
      `;
    } else if (step === 'sec123') {
      const over = p.sec_123 > 150000;
      const presets = [0, 50000, 100000, 150000];
      bodyHTML = `
        <div class="wizard-q-eyebrow">Section 123 (earlier 80C)</div>
        <h2 class="wizard-q-title">How much do you invest in EPF, PPF, ELSS, or LIC?</h2>
        <p class="wizard-q-sub">Combined Old Regime cap is <strong>₹1,50,000</strong> per year. If you enter more, we cap it and notify you.</p>
        <div class="currency-input-wrap">
          <span class="currency-symbol">₹</span>
          <input id="wizInput" type="text" inputmode="numeric" class="currency-input" value="${p.sec_123 ? TS.formatINR(p.sec_123).slice(1) : '0'}" data-field="sec_123"/>
        </div>
        <div class="quick-chips">
          ${presets.map((v) => `<button type="button" class="chip-btn ${p.sec_123 === v ? 'active' : ''}" data-quick="sec_123" data-val="${v}">${v === 0 ? '₹0' : v === 150000 ? 'Max ₹1.5L' : TS.formatCompactINR(v)}</button>`).join('')}
        </div>
        ${over ? '<div class="hint-box warn">Heads up: Only ₹1,50,000 is allowed under Section 123 (earlier 80C). We will cap it automatically.</div>' : ''}
      `;
    } else if (step === 'sec126') {
      bodyHTML = `
        <div class="wizard-q-eyebrow">Section 126 (earlier 80D)</div>
        <h2 class="wizard-q-title">Health insurance premiums paid?</h2>
        <p class="wizard-q-sub">Non-cash premiums in Old Regime. Self cap: ${TS.formatINR(dSelfLimit)} · Parents cap: ${TS.formatINR(dParLimit)}.</p>
        <div class="field-grid">
          <div class="field-group">
            <label class="field-label" for="dSelf">Self & family</label>
            <div class="currency-input-wrap">
              <span class="currency-symbol" style="font-size:1.1rem">₹</span>
              <input id="dSelf" type="text" inputmode="numeric" class="currency-input compact" data-field="sec_126_self" value="${p.sec_126_self ? TS.formatINR(p.sec_126_self).slice(1) : '0'}"/>
            </div>
          </div>
          <div class="field-group">
            <label class="field-label" for="dParents">Parents (optional)</label>
            <div class="currency-input-wrap">
              <span class="currency-symbol" style="font-size:1.1rem">₹</span>
              <input id="dParents" type="text" inputmode="numeric" class="currency-input compact" data-field="sec_126_parents" value="${p.sec_126_parents ? TS.formatINR(p.sec_126_parents).slice(1) : '0'}"/>
            </div>
          </div>
        </div>
        <label style="display:inline-flex;align-items:center;gap:8px;margin-top:14px;font-size:0.86rem;font-weight:600;color:var(--ink-700);cursor:pointer">
          <input type="checkbox" id="parentsSeniorChk" ${p.parents_senior ? 'checked' : ''} style="width:18px;height:18px;accent-color:var(--teal-800)"/>
          My parents are senior citizens (60+ yrs — raises cap to ₹50,000)
        </label>
      `;
    } else if (step === 'nps') {
      const presets = [0, 25000, 50000];
      bodyHTML = `
        <div class="wizard-q-eyebrow">Section 124 (earlier 80CCD)</div>
        <h2 class="wizard-q-title">Any self NPS Tier-1 contribution?</h2>
        <p class="wizard-q-sub">Additional Old Regime deduction up to <strong>₹50,000</strong> above your Section 123 (80C) limit.</p>
        <div class="currency-input-wrap">
          <span class="currency-symbol">₹</span>
          <input id="wizInput" type="text" inputmode="numeric" class="currency-input" value="${p.nps_self ? TS.formatINR(p.nps_self).slice(1) : '0'}" data-field="nps_self"/>
        </div>
        <div class="quick-chips">
          ${presets.map((v) => `<button type="button" class="chip-btn ${p.nps_self === v ? 'active' : ''}" data-quick="nps_self" data-val="${v}">${v === 0 ? 'None (₹0)' : v === 50000 ? 'Max ₹50k' : TS.formatCompactINR(v)}</button>`).join('')}
        </div>
      `;
    } else if (step === 'review') {
      bodyHTML = `
        <div class="wizard-q-eyebrow">Ready for the reveal</div>
        <h2 class="wizard-q-title">Everything look right?</h2>
        <p class="wizard-q-sub">Python will calculate both regimes deterministically and flip your duel cards in under a second.</p>
        <div class="review-grid">
          <div class="review-item"><span class="review-label">Tax Year</span><span class="review-value">${TS.escapeHTML(p.tax_year)}</span></div>
          <div class="review-item"><span class="review-label">Age Group</span><span class="review-value">${p.age_group === 'below_60' ? 'Below 60' : p.age_group === '60_79' ? '60–79 yrs' : '80+ yrs'}</span></div>
          <div class="review-item"><span class="review-label">Annual Salary</span><span class="review-value tnum">${TS.formatINR(p.annual_salary)}</span></div>
          <div class="review-item"><span class="review-label">Interest Income</span><span class="review-value tnum">${TS.formatINR(p.interest_income)}</span></div>
          <div class="review-item"><span class="review-label">HRA / Rent</span><span class="review-value">${p.pays_rent ? `${TS.formatINR(p.annual_rent)} (${p.is_metro ? '50%' : '40%'})` : 'No rent'}</span></div>
          <div class="review-item"><span class="review-label">Sec 123 (80C)</span><span class="review-value tnum">${TS.formatINR(p.sec_123)}</span></div>
          <div class="review-item"><span class="review-label">Sec 126 (80D)</span><span class="review-value tnum">${TS.formatINR(p.sec_126_self + p.sec_126_parents)}</span></div>
          <div class="review-item"><span class="review-label">NPS Sec 124</span><span class="review-value tnum">${TS.formatINR(p.nps_self)}</span></div>
        </div>
      `;
    }

    const animClass = state.wizardDirection === 'prev' ? 'slide-prev' : 'slide-next';
    const isFirst = state.wizardIndex === 0;
    const isLast = step === 'review';

    container.innerHTML = `
      <div class="${animClass}">
        ${bodyHTML}
        ${errorMsg ? `<div class="wizard-error">${TS.escapeHTML(errorMsg)}</div>` : ''}
      </div>
      <div class="wizard-footer">
        <button type="button" class="btn-secondary" id="wizBackBtn" ${isFirst ? 'style="visibility:hidden"' : ''}>← Back</button>
        <button type="button" class="${isLast ? 'btn-primary' : 'btn-teal'}" id="wizNextBtn">
          ${isLast ? 'Reveal My Tax Duel ✨' : 'Continue →'}
        </button>
      </div>
    `;

    // Wire inputs
    container.querySelectorAll('[data-field]').forEach((input) => {
      input.addEventListener('input', () => {
        state.profile[input.dataset.field] = TS.parseNumber(input.value);
        persistProfile();
      });
    });

    const citySel = container.querySelector('#hraCity');
    if (citySel) {
      citySel.addEventListener('change', () => {
        const val = citySel.value;
        if (val.includes('Other')) {
          state.profile.city = 'Other';
          state.profile.is_metro = false;
        } else {
          state.profile.city = val;
          state.profile.is_metro = true;
        }
        persistProfile();
      });
    }

    const parChk = container.querySelector('#parentsSeniorChk');
    if (parChk) {
      parChk.addEventListener('change', () => {
        state.profile.parents_senior = parChk.checked;
        persistProfile();
      });
    }

    container.querySelectorAll('[data-set]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const key = btn.dataset.set;
        let val = btn.dataset.val;
        if (key === 'pays_rent') val = val === 'true';
        state.profile[key] = val;
        if (key === 'tax_year') {
          const m = getMetroCities(val);
          state.profile.is_metro = m.includes(state.profile.city);
          updateYearSwitchUI();
        }
        persistProfile();
        renderWizard();
      });
    });

    container.querySelectorAll('[data-quick]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.profile[btn.dataset.quick] = Number(btn.dataset.val);
        persistProfile();
        renderWizard();
      });
    });

    const backBtn = container.querySelector('#wizBackBtn');
    if (backBtn) {
      backBtn.addEventListener('click', () => {
        state.wizardDirection = 'prev';
        state.wizardIndex -= 1;
        renderWizard();
      });
    }

    const nextBtn = container.querySelector('#wizNextBtn');
    if (nextBtn) {
      nextBtn.addEventListener('click', async () => {
        if (step === 'salary' && state.profile.annual_salary > 5000000) {
          renderWizard('Version 1 supports salaried income up to ₹50,00,000. Higher incomes involve surcharge rules outside v1.');
          return;
        }
        if (isLast) {
          await runCalculationAndOpenDashboard();
        } else {
          state.wizardDirection = 'next';
          state.wizardIndex += 1;
          renderWizard();
        }
      });
    }
  }

  async function runCalculationAndOpenDashboard(customMsg) {
    try {
      persistProfile();
      const data = await TS.api.calculate(state.profile);
      state.result = data;
      state.labScenario = { ...state.profile };
      state.labResult = data;
      state.labDelta = { new_tax_diff: 0, old_tax_diff: 0, best_tax_diff: 0, winner_changed: false };
      setView('dashboard');
      if (customMsg) showToast(customMsg);
    } catch (err) {
      if (state.view === 'profile') renderWizard(err.message);
      else showToast(err.message);
    }
  }

  /* ============================================
     DASHBOARD (3D Duel + Charts + Opportunities)
     ============================================ */
  function renderDashboard() {
    const emptyEl = document.getElementById('dashboardEmpty');
    const contentEl = document.getElementById('dashboardContent');
    if (!state.result) {
      emptyEl.style.display = 'block';
      contentEl.style.display = 'none';
      return;
    }
    emptyEl.style.display = 'none';
    contentEl.style.display = 'block';

    const r = state.result;
    const comp = r.comparison;
    const newR = r.new_regime;
    const oldR = r.old_regime;
    const winner = comp.winner;

    // Winner banner
    const banner = document.getElementById('winnerBanner');
    banner.innerHTML = `
      <div>
        <div class="winner-kicker">✨ ${TS.escapeHTML(r.meta.label)} · ${winner === 'tie' ? 'Exact Tie' : `${winner.toUpperCase()} Regime Wins`}</div>
        <h1 class="winner-headline">${TS.escapeHTML(comp.headline)}</h1>
        <div class="winner-reasons">
          ${r.story.reasons.map((t) => `<div>• ${TS.escapeHTML(t)}</div>`).join('')}
        </div>
        <div style="display:flex;flex-wrap:wrap;gap:10px;margin-top:16px">
          <button type="button" class="explain-btn on-dark" data-ask="Why is my old regime tax higher?">✨ Explain this result</button>
          <button type="button" class="explain-btn on-dark" data-nav-jump="lab">🎛️ Try What-If Lab</button>
          <button type="button" class="explain-btn on-dark" data-nav-jump="report">📄 One-Page Report</button>
        </div>
      </div>
      <div class="winner-stat-stack">
        <div class="winner-stat-label">${winner === 'tie' ? 'Tax Difference' : 'Annual Savings'}</div>
        <div class="winner-stat-big tnum" id="bannerSavingsNum">₹0</div>
        <div style="font-size:0.8rem;color:rgba(255,255,255,0.75)">
          ${winner === 'tie' ? 'Pick New Regime for simpler filing.' : `That's about <strong>${TS.formatINR(r.story.monthly_difference)}/month</strong> kept in your pocket.`}
        </div>
      </div>
    `;
    TS.animateCountUp(document.getElementById('bannerSavingsNum'), comp.savings, 760);

    // Notices
    const noticeWrap = document.getElementById('dashboardNotices');
    if (r.notices && r.notices.length) {
      noticeWrap.innerHTML = `<div class="notice-bar"><strong>Heads up:</strong>${r.notices.map((n) => `<span>• ${TS.escapeHTML(n.message)}</span>`).join('')}</div>`;
    } else {
      noticeWrap.innerHTML = '';
    }

    // 3D Duel Cards
    const duelGrid = document.getElementById('duelGrid');
    const maxEff = Math.max(2, newR.effective_tax_rate, oldR.effective_tax_rate, 10);

    function buildDuelCard(reg, key) {
      const isWinner = winner === key || (winner === 'tie' && key === 'new');
      const barPct = Math.min(100, (reg.effective_tax_rate / maxEff) * 100);
      const isExpanded = state.expandedSlabs[key];
      const rebateLabel = reg.marginal_relief > 0 ? 'Marginal Relief' : 'Rebate (156/87A)';
      const rebateVal = reg.marginal_relief > 0 ? reg.marginal_relief : reg.rebate;
      const askTopic = key === 'new'
        ? (reg.marginal_relief > 0 ? 'How is marginal relief calculated?' : 'Explain New Regime Section 202 slabs')
        : (reg.hra_exemption > 0 ? 'How is my HRA exemption calculated?' : 'Why is my old regime tax higher?');

      return `
        <div class="duel-card-wrap" id="duelWrap-${key}">
          <div class="duel-card-inner">
            <article class="duel-card ${isWinner ? 'winner' : ''}">
              <div class="duel-top">
                <div>
                  <h2 class="duel-title">${TS.escapeHTML(reg.name)}</h2>
                  <div class="duel-section">${TS.escapeHTML(reg.section)}</div>
                </div>
                <span class="${isWinner ? 'winner-tag' : 'runner-tag'}">${winner === 'tie' && key === 'new' ? 'Simpler Pick' : isWinner ? 'Best Fit' : 'Higher Tax'}</span>
              </div>

              <div class="duel-tax-row">
                <div class="duel-tax-amount tnum" id="duelTax-${key}">₹0</div>
                <button type="button" class="explain-btn" data-ask="${TS.escapeHTML(askTopic)}">✨ Explain</button>
              </div>
              <div style="font-size:0.78rem;color:var(--ink-500)">Total annual tax incl. 4% cess</div>

              <div class="duel-rate-bar-wrap">
                <div class="duel-rate-meta">
                  <span>Effective tax rate</span>
                  <span class="tnum">${reg.effective_tax_rate}%</span>
                </div>
                <div class="rate-bar-track">
                  <div class="rate-bar-fill" style="width:${barPct}%"></div>
                </div>
              </div>

              <div class="duel-breakdown-mini">
                <div class="metric-chip">
                  <div class="metric-chip-label">Deductions</div>
                  <div class="metric-chip-val tnum">${TS.formatINR(reg.total_deductions)}</div>
                </div>
                <div class="metric-chip">
                  <div class="metric-chip-label">Taxable Income</div>
                  <div class="metric-chip-val tnum">${TS.formatINR(reg.taxable_income)}</div>
                </div>
                <div class="metric-chip">
                  <div class="metric-chip-label">${rebateLabel}</div>
                  <div class="metric-chip-val tnum" style="color:${rebateVal > 0 ? 'var(--mint-700)' : 'inherit'}">${rebateVal > 0 ? '-' : ''}${TS.formatINR(rebateVal)}</div>
                </div>
                <div class="metric-chip">
                  <div class="metric-chip-label">Est. Take-Home/mo</div>
                  <div class="metric-chip-val tnum">${TS.formatINR(reg.take_home_monthly)}</div>
                </div>
              </div>

              <button type="button" class="duel-expand-btn" data-toggle-slab="${key}">
                ${isExpanded ? 'Hide step-by-step slab math ▲' : 'View step-by-step slab math ▼'}
              </button>

              ${isExpanded ? `
                <div class="slab-table-wrap">
                  <table class="data-table">
                    <thead>
                      <tr><th>Slab</th><th class="num">Rate</th><th class="num">Income</th><th class="num">Tax</th></tr>
                    </thead>
                    <tbody>
                      ${reg.slabs.map((s) => `
                        <tr>
                          <td>${TS.escapeHTML(s.label)}</td>
                          <td class="num">${s.rate_percent}%</td>
                          <td class="num">${TS.formatINR(s.taxable_in_slab)}</td>
                          <td class="num">${TS.formatINR(s.tax)}</td>
                        </tr>
                      `).join('')}
                      <tr>
                        <td colspan="3"><strong>4% Health & Ed. Cess</strong></td>
                        <td class="num"><strong>${TS.formatINR(reg.cess)}</strong></td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              ` : ''}
            </article>
          </div>
        </div>
      `;
    }

    duelGrid.innerHTML = buildDuelCard(newR, 'new') + buildDuelCard(oldR, 'old');

    // Trigger signature 3D flip + count-up!
    requestAnimationFrame(() => {
      setTimeout(() => {
        document.getElementById('duelWrap-new')?.classList.add('flipped');
        document.getElementById('duelWrap-old')?.classList.add('flipped');
        TS.animateCountUp(document.getElementById('duelTax-new'), newR.total_tax, 780);
        TS.animateCountUp(document.getElementById('duelTax-old'), oldR.total_tax, 860);
      }, 60);
    });

    // Wire slab toggles and explain buttons
    duelGrid.querySelectorAll('[data-toggle-slab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const k = btn.dataset.toggleSlab;
        state.expandedSlabs[k] = !state.expandedSlabs[k];
        renderDashboard();
      });
    });

    wireExplainAndJumpButtons(banner);
    wireExplainAndJumpButtons(duelGrid);

    // Render charts
    renderCharts();
    // Render Opportunity Finder
    renderOpportunities();
  }

  function renderCharts() {
    if (!state.result) return;
    document.querySelectorAll('[data-wf-regime]').forEach((b) => {
      b.classList.toggle('active', b.dataset.wfRegime === state.chartRegime);
    });
    document.querySelectorAll('[data-wf-stage]').forEach((b) => {
      b.classList.toggle('active', b.dataset.wfStage === state.chartStage);
    });
    const regObj = state.chartRegime === 'old' ? state.result.old_regime : state.result.new_regime;
    TS.renderWaterfallChart(document.getElementById('waterfallChart'), regObj, state.chartStage);
    TS.renderComparisonBarChart(document.getElementById('comparisonBarChart'), state.result);
  }

  function renderOpportunities() {
    const opps = state.result?.opportunities;
    if (!opps) return;
    const c = opps.counts;
    const filters = [
      { key: 'all', label: `All (${opps.opportunities.length})` },
      { key: 'claimed', label: `Claimed (${c.claimed})` },
      { key: 'room_left', label: `Room left (${c.room_left})` },
      { key: 'need_info', label: `Need info (${c.need_info})` },
      { key: 'not_in_regime', label: `Not in regime (${c.not_in_regime})` },
    ];

    const filterRow = document.getElementById('oppFilterRow');
    filterRow.innerHTML = filters.map((f) => `
      <button type="button" class="chip-btn ${state.oppFilter === f.key ? 'active' : ''}" data-opp-filter="${f.key}">${f.label}</button>
    `).join('');
    filterRow.querySelectorAll('[data-opp-filter]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.oppFilter = btn.dataset.oppFilter;
        renderOpportunities();
      });
    });

    const list = state.oppFilter === 'all'
      ? opps.opportunities
      : opps.opportunities.filter((o) => o.status_key === state.oppFilter);

    const grid = document.getElementById('oppGrid');
    if (!list.length) {
      grid.innerHTML = '<div style="grid-column:1/-1;text-align:center;color:var(--ink-500);padding:24px">No items match this filter right now.</div>';
      return;
    }

    grid.innerHTML = list.map((o) => {
      const pct = o.limit > 0 ? Math.min(100, Math.round((o.claimed / o.limit) * 100)) : 0;
      return `
        <article class="opp-card">
          <div class="opp-top">
            <div>
              <h3 class="opp-title">${TS.escapeHTML(o.title)}</h3>
              <div class="opp-section">${TS.escapeHTML(o.section)}</div>
            </div>
            <span class="status-badge ${o.status_key}">${TS.escapeHTML(o.status)}</span>
          </div>
          <p class="opp-summary">${TS.escapeHTML(o.summary)}</p>
          ${o.limit > 0 ? `
            <div>
              <div style="display:flex;justify-content:space-between;font-size:0.72rem;color:var(--ink-500);margin-bottom:4px;font-weight:600">
                <span>${TS.formatINR(o.claimed)} used</span>
                <span>Limit ${TS.formatINR(o.limit)}</span>
              </div>
              <div class="opp-meter-track">
                <div class="opp-meter-fill ${o.status_key}" style="width:${pct}%"></div>
              </div>
            </div>
          ` : ''}
          <div class="opp-tip">${TS.escapeHTML(o.tip)}</div>
          <div class="opp-footer">
            <span class="opp-saving-tag">${o.potential_tax_saving > 0 && o.status_key === 'room_left' ? `Est. save up to ${TS.formatINR(o.potential_tax_saving)}` : o.regime_scope}</span>
            <button type="button" class="explain-btn" data-ask="Explain ${TS.escapeHTML(o.title)} (${TS.escapeHTML(o.section)})">✨ Ask</button>
          </div>
        </article>
      `;
    }).join('');

    wireExplainAndJumpButtons(grid);
  }

  /* ============================================
     WHAT-IF LAB (Live Split Simulator)
     ============================================ */
  function ensureLabState() {
    if (!state.labScenario) {
      state.labScenario = { ...state.profile };
    }
    if (!state.labResult && state.result) {
      state.labResult = state.result;
    }
  }

  function renderLab() {
    ensureLabState();
    const s = state.labScenario;

    // Sync slider controls
    const bindings = [
      ['labSalary', 'annual_salary', 'labSalaryVal'],
      ['labSec123', 'sec_123', 'labSec123Val'],
      ['labSec126Self', 'sec_126_self', 'labSec126SelfVal'],
      ['labSec126Parents', 'sec_126_parents', 'labSec126ParentsVal'],
      ['labNps', 'nps_self', 'labNpsVal'],
      ['labRent', 'annual_rent', 'labRentVal'],
      ['labInterest', 'interest_income', 'labInterestVal'],
    ];

    bindings.forEach(([id, key, pillId]) => {
      const el = document.getElementById(id);
      const pill = document.getElementById(pillId);
      if (el) {
        el.value = s[key] || 0;
        TS.updateSliderFill(el, '#F4A259', 'rgba(15, 76, 92, 0.12)');
      }
      if (pill) pill.textContent = TS.formatINR(s[key] || 0);
    });

    const metroToggle = document.getElementById('labMetroToggle');
    if (metroToggle) metroToggle.checked = !!s.is_metro;

    if (!state.labResult) {
      runLabSimulate();
      return;
    }
    renderLabCockpit();
  }

  function renderLabCockpit() {
    const r = state.labResult;
    if (!r) return;
    const newR = r.new_regime;
    const oldR = r.old_regime;
    const comp = r.comparison;
    const d = state.labDelta;

    const deltaEl = document.getElementById('labDeltaBanner');
    if (deltaEl) {
      if (!d || d.best_tax_diff === 0) {
        deltaEl.className = 'delta-banner flat';
        deltaEl.textContent = 'Move any slider to test changes without losing your real profile.';
      } else if (d.best_tax_diff < 0) {
        deltaEl.className = 'delta-banner';
        deltaEl.textContent = `🎉 You'd save ${TS.formatINR(Math.abs(d.best_tax_diff))} MORE tax vs your profile!` + (d.winner_changed ? ` (Best regime flipped to ${comp.winner.toUpperCase()}!)` : '');
      } else {
        deltaEl.className = 'delta-banner up';
        deltaEl.textContent = `Tax increases by ${TS.formatINR(d.best_tax_diff)} vs your profile.` + (d.winner_changed ? ` (Best regime flipped to ${comp.winner.toUpperCase()}!)` : '');
      }
    }

    document.getElementById('labNewTax').textContent = TS.formatINR(newR.total_tax);
    document.getElementById('labOldTax').textContent = TS.formatINR(oldR.total_tax);
    document.getElementById('labNewRate').textContent = `${newR.effective_tax_rate}% effective`;
    document.getElementById('labOldRate').textContent = `${oldR.effective_tax_rate}% effective`;
    document.getElementById('labNewCard').classList.toggle('win', comp.winner === 'new' || comp.winner === 'tie');
    document.getElementById('labOldCard').classList.toggle('win', comp.winner === 'old');
    document.getElementById('labHeadline').textContent = comp.headline;

    // Mobile sticky bar
    const mBar = document.getElementById('mobileLabSummary');
    if (mBar) {
      mBar.textContent = `New ${TS.formatCompactINR(newR.total_tax)} · Old ${TS.formatCompactINR(oldR.total_tax)} (${comp.winner === 'tie' ? 'Tie' : comp.winner.toUpperCase() + ' wins'})`;
    }
  }

  function scheduleLabSimulate() {
    clearTimeout(state.labTimer);
    state.labTimer = setTimeout(runLabSimulate, 110);
  }

  async function runLabSimulate() {
    try {
      const payload = { ...state.labScenario };
      if (payload.annual_rent > 0) {
        payload.pays_rent = true;
        if (!payload.basic_plus_da) payload.basic_plus_da = Math.round(payload.annual_salary * 0.45);
        if (!payload.hra_received) payload.hra_received = Math.round(payload.basic_plus_da * 0.45);
      } else {
        payload.pays_rent = false;
      }
      const res = await TS.api.simulate(state.profile, payload);
      state.labResult = res.scenario;
      state.labDelta = res.delta;
      renderLabCockpit();
    } catch (err) {
      showToast(err.message);
    }
  }

  /* ============================================
     REPORT (Executive One-Page Snapshot + PDF)
     ============================================ */
  function renderReport() {
    const emptyEl = document.getElementById('reportEmpty');
    const sheetEl = document.getElementById('reportSheet');
    if (!state.result) {
      emptyEl.style.display = 'block';
      sheetEl.style.display = 'none';
      return;
    }
    emptyEl.style.display = 'none';
    sheetEl.style.display = 'block';

    const r = state.result;
    const newR = r.new_regime;
    const oldR = r.old_regime;
    const winObj = r.comparison.winner === 'old' ? oldR : newR;
    const opps = r.opportunities;

    sheetEl.innerHTML = `
      <div class="report-banner">
        <div>
          <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.1em;color:var(--marigold-400);font-weight:700">One-Page Tax Snapshot</div>
          <h1 style="font-size:1.85rem;font-weight:800;margin-top:4px">TAXPILOT</h1>
          <div style="font-size:0.86rem;color:rgba(255,255,255,0.8)">${TS.escapeHTML(r.meta.sublabel)}</div>
        </div>
        <div style="text-align:right;font-size:0.76rem;color:rgba(255,255,255,0.75)">
          Educational Estimate Only<br/>Not professional tax advice
        </div>
      </div>

      <div class="report-body">
        <div class="report-highlight">
          <div>
            <div style="font-size:0.72rem;font-weight:700;text-transform:uppercase;letter-spacing:0.08em;color:var(--mint-700)">Best Fit Result</div>
            <div style="font-family:var(--font-display);font-size:1.35rem;font-weight:800;color:var(--teal-950)">${TS.escapeHTML(r.comparison.headline)}</div>
          </div>
          <div style="font-size:0.85rem;color:var(--ink-700);font-weight:600" class="tnum">
            Gross: ${TS.formatINR(r.gross_income)} · Monthly Take-Home: ${TS.formatINR(winObj.take_home_monthly)}
          </div>
        </div>

        <h2 class="report-section-title">1. Regime Comparison</h2>
        <div style="overflow-x:auto">
          <table class="data-table">
            <thead>
              <tr><th>Line Item</th><th class="num">New Regime</th><th class="num">Old Regime</th></tr>
            </thead>
            <tbody>
              <tr><td>Gross Income</td><td class="num">${TS.formatINR(r.gross_income)}</td><td class="num">${TS.formatINR(r.gross_income)}</td></tr>
              <tr><td>Standard Deduction</td><td class="num">-${TS.formatINR(newR.standard_deduction)}</td><td class="num">-${TS.formatINR(oldR.standard_deduction)}</td></tr>
              <tr><td>HRA Exemption</td><td class="num">Not allowed</td><td class="num">${oldR.hra_exemption > 0 ? '-' : ''}${TS.formatINR(oldR.hra_exemption)}</td></tr>
              <tr><td>Deductions (Sec 123/124/126/Int.)</td><td class="num">Not allowed</td><td class="num">${oldR.chapter_deductions > 0 ? '-' : ''}${TS.formatINR(oldR.chapter_deductions)}</td></tr>
              <tr><td><strong>Taxable Income</strong></td><td class="num"><strong>${TS.formatINR(newR.taxable_income)}</strong></td><td class="num"><strong>${TS.formatINR(oldR.taxable_income)}</strong></td></tr>
              <tr><td>Slab Tax</td><td class="num">${TS.formatINR(newR.slab_tax)}</td><td class="num">${TS.formatINR(oldR.slab_tax)}</td></tr>
              <tr><td>Rebate (Sec 156 / 87A)</td><td class="num">${newR.rebate > 0 ? '-' : ''}${TS.formatINR(newR.rebate)}</td><td class="num">${oldR.rebate > 0 ? '-' : ''}${TS.formatINR(oldR.rebate)}</td></tr>
              <tr><td>Marginal Relief</td><td class="num">${newR.marginal_relief > 0 ? '-' : ''}${TS.formatINR(newR.marginal_relief)}</td><td class="num">₹0</td></tr>
              <tr><td>Health & Education Cess (4%)</td><td class="num">${TS.formatINR(newR.cess)}</td><td class="num">${TS.formatINR(oldR.cess)}</td></tr>
              <tr style="background:var(--teal-50)"><td><strong>Total Tax Payable</strong></td><td class="num"><strong>${TS.formatINR(newR.total_tax)}</strong></td><td class="num"><strong>${TS.formatINR(oldR.total_tax)}</strong></td></tr>
              <tr><td>Effective Tax Rate</td><td class="num">${newR.effective_tax_rate}%</td><td class="num">${oldR.effective_tax_rate}%</td></tr>
            </tbody>
          </table>
        </div>

        <h2 class="report-section-title">2. Opportunity Summary</h2>
        <div class="mini-badge-cluster" style="margin-bottom:14px">
          <span class="status-badge claimed">${opps.counts.claimed} Claimed</span>
          <span class="status-badge room_left">${opps.counts.room_left} Room left</span>
          <span class="status-badge need_info">${opps.counts.need_info} Need info</span>
          <span class="status-badge not_in_regime">${opps.counts.not_in_regime} Not in winner regime</span>
        </div>

        <h2 class="report-section-title">3. Winning Slab Breakdown (${TS.escapeHTML(winObj.name)})</h2>
        <div style="overflow-x:auto">
          <table class="data-table">
            <thead><tr><th>Slab</th><th class="num">Rate</th><th class="num">Income in Slab</th><th class="num">Tax</th></tr></thead>
            <tbody>
              ${winObj.slabs.map((s) => `
                <tr><td>${TS.escapeHTML(s.label)}</td><td class="num">${s.rate_percent}%</td><td class="num">${TS.formatINR(s.taxable_in_slab)}</td><td class="num">${TS.formatINR(s.tax)}</td></tr>
              `).join('')}
            </tbody>
          </table>
        </div>

        <p style="margin-top:24px;padding-top:14px;border-top:1px solid var(--border-subtle);font-size:0.75rem;color:var(--ink-400)">
          <strong>Privacy & Disclaimer:</strong> TAXPILOT does not collect PAN, Aadhaar, or bank details. Calculations come from deterministic Python rules. Always confirm current tax rules on incometaxindia.gov.in before filing.
        </p>
      </div>
    `;
  }

  /* ============================================
     ASK SAATHI DRAWER
     ============================================ */
  function openChat(prefillQuestion) {
    state.chatOpen = true;
    document.getElementById('saathiDrawer').classList.add('open');
    document.getElementById('drawerBackdrop').classList.add('open');
    renderChat();
    if (prefillQuestion) {
      sendChatMessage(prefillQuestion);
    } else {
      setTimeout(() => document.getElementById('chatInput')?.focus(), 200);
    }
  }

  function closeChat() {
    state.chatOpen = false;
    document.getElementById('saathiDrawer').classList.remove('open');
    document.getElementById('drawerBackdrop').classList.remove('open');
  }

  function renderChat(typing = false) {
    const box = document.getElementById('chatMessages');
    if (!box) return;
    box.innerHTML = state.chatMessages.map((m) => `
      <div class="chat-bubble ${m.role}">
        <div>${TS.formatMarkdownLite(m.text)}</div>
        ${m.sources && m.sources.length ? `
          <div class="chat-sources">
            ${m.sources.map((src) => `<span class="source-pill">Source: ${TS.escapeHTML(src.title)}</span>`).join('')}
          </div>
        ` : ''}
      </div>
    `).join('') + (typing ? `<div class="chat-bubble bot"><div class="typing-dots"><span></span><span></span><span></span></div></div>` : '');
    box.scrollTop = box.scrollHeight;

    const sugg = document.getElementById('chatSuggestions');
    if (sugg) {
      sugg.innerHTML = state.chatSuggestions.map((q) => `
        <button type="button" class="chip-btn" style="flex-shrink:0" data-chat-sugg="${TS.escapeHTML(q)}">${TS.escapeHTML(q)}</button>
      `).join('');
      sugg.querySelectorAll('[data-chat-sugg]').forEach((b) => {
        b.addEventListener('click', () => sendChatMessage(b.dataset.chatSugg));
      });
    }
  }

  async function sendChatMessage(text) {
    const q = (text || '').trim();
    if (!q) return;
    const recentHistory = state.chatMessages
      .slice(-10)
      .map((m) => ({ role: m.role, text: m.text }));
    state.chatMessages.push({ role: 'user', text: q, sources: [] });
    persistSessionChat();
    renderChat(true);
    try {
      const profileToSend = state.result ? state.profile : null;
      const res = await TS.api.ask(q, profileToSend, recentHistory);
      state.chatMessages.push({
        role: 'bot',
        text: res.answer,
        sources: res.sources || [],
      });
      if (res.suggestions && res.suggestions.length) state.chatSuggestions = res.suggestions;
    } catch {
      state.chatMessages.push({
        role: 'bot',
        text: 'PILOT AI could not reach the server just now — your calculator and comparison still work normally!',
        sources: [],
      });
    }
    persistSessionChat();
    renderChat(false);
  }

  function wireExplainAndJumpButtons(root) {
    if (!root) return;
    root.querySelectorAll('[data-ask]').forEach((btn) => {
      btn.addEventListener('click', () => openChat(btn.dataset.ask));
    });
    root.querySelectorAll('[data-nav-jump]').forEach((btn) => {
      btn.addEventListener('click', () => setView(btn.dataset.navJump));
    });
  }

  /* ============================================
     GLOBAL EVENT WIRING
     ============================================ */
  function init() {
    initHeroPreview();

    // Navigation clicks (desktop + mobile bottom nav)
    document.querySelectorAll('[data-nav]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const target = btn.dataset.nav;
        if (target === 'lab' && !state.result) {
          state.labScenario = { ...state.profile };
        }
        setView(target);
      });
    });

    // Global tax year switcher
    document.querySelectorAll('[data-year]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        state.profile.tax_year = btn.dataset.year;
        const m = getMetroCities(btn.dataset.year);
        state.profile.is_metro = m.includes(state.profile.city);
        persistProfile();
        updateYearSwitchUI();
        if (state.result) {
          await runCalculationAndOpenDashboard(`Switched to ${btn.dataset.year}`);
        } else if (state.view === 'profile') {
          renderWizard();
        }
      });
    });

    // Start CTA buttons
    document.querySelectorAll('[data-start-wizard]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.wizardIndex = 0;
        setView('profile');
      });
    });

    // Demo persona quick loaders
    document.querySelectorAll('[data-persona]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const p = PERSONAS[btn.dataset.persona];
        if (!p) return;
        const { name, ...fields } = p;
        state.profile = { ...fields };
        await runCalculationAndOpenDashboard(`Loaded ${name}'s tax story!`);
      });
    });

    // Clear my data
    document.getElementById('clearDataBtn')?.addEventListener('click', () => {
      localStorage.removeItem(STORAGE_KEY);
      state.profile = defaultProfile();
      state.result = null;
      state.labScenario = null;
      state.labResult = null;
      state.labDelta = null;
      state.wizardIndex = 0;
      setView('landing');
      showToast('All local data cleared.');
    });

    // Chart toggles
    document.querySelectorAll('[data-wf-regime]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.chartRegime = btn.dataset.wfRegime;
        renderCharts();
      });
    });
    document.querySelectorAll('[data-wf-stage]').forEach((btn) => {
      btn.addEventListener('click', () => {
        state.chartStage = btn.dataset.wfStage;
        renderCharts();
      });
    });

    // What-If Lab slider bindings
    const labMap = {
      labSalary: ['annual_salary', 'labSalaryVal'],
      labSec123: ['sec_123', 'labSec123Val'],
      labSec126Self: ['sec_126_self', 'labSec126SelfVal'],
      labSec126Parents: ['sec_126_parents', 'labSec126ParentsVal'],
      labNps: ['nps_self', 'labNpsVal'],
      labRent: ['annual_rent', 'labRentVal'],
      labInterest: ['interest_income', 'labInterestVal'],
    };
    Object.entries(labMap).forEach(([id, [key, pillId]]) => {
      const el = document.getElementById(id);
      if (!el) return;
      el.addEventListener('input', () => {
        ensureLabState();
        const val = Number(el.value);
        state.labScenario[key] = val;
        if (key === 'annual_rent') state.labScenario.pays_rent = val > 0;
        const pill = document.getElementById(pillId);
        if (pill) pill.textContent = TS.formatINR(val);
        TS.updateSliderFill(el, '#F4A259', 'rgba(15, 76, 92, 0.12)');
        scheduleLabSimulate();
      });
    });

    document.getElementById('labMetroToggle')?.addEventListener('change', (e) => {
      ensureLabState();
      state.labScenario.is_metro = e.target.checked;
      scheduleLabSimulate();
    });

    document.querySelectorAll('[data-lab-preset]').forEach((btn) => {
      btn.addEventListener('click', () => {
        ensureLabState();
        const preset = btn.dataset.labPreset;
        if (preset === 'max123') state.labScenario.sec_123 = 150000;
        if (preset === 'addHealth') state.labScenario.sec_126_self = 25000;
        if (preset === 'addNps') state.labScenario.nps_self = 50000;
        if (preset === 'cliff') state.labScenario.annual_salary = 1285000;
        renderLab();
        runLabSimulate();
      });
    });

    document.getElementById('labResetBtn')?.addEventListener('click', () => {
      state.labScenario = { ...state.profile };
      renderLab();
      runLabSimulate();
      showToast('Reset to your saved profile.');
    });

    document.getElementById('labApplyBtn')?.addEventListener('click', async () => {
      ensureLabState();
      state.profile = { ...state.labScenario };
      if (state.profile.annual_rent > 0) {
        state.profile.pays_rent = true;
        if (!state.profile.basic_plus_da) state.profile.basic_plus_da = Math.round(state.profile.annual_salary * 0.45);
        if (!state.profile.hra_received) state.profile.hra_received = Math.round(state.profile.basic_plus_da * 0.45);
      }
      await runCalculationAndOpenDashboard('Applied What-If scenario as your profile!');
    });

    // Report actions
    document.getElementById('printReportBtn')?.addEventListener('click', () => window.print());
    document.getElementById('downloadPdfBtn')?.addEventListener('click', async () => {
      if (!state.result) return;
      try {
        showToast('Building one-page PDF snapshot...');
        const blob = await TS.api.downloadReportPDF(state.profile);
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `TAXPILOT-${state.profile.tax_year}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
        showToast('PDF downloaded!');
      } catch (err) {
        showToast(err.message);
      }
    });

    // PILOT AI Drawer
    document.getElementById('openSaathiBtn')?.addEventListener('click', () => openChat());
    document.getElementById('closeSaathiBtn')?.addEventListener('click', closeChat);
    document.getElementById('clearChatBtn')?.addEventListener('click', () => {
      state.chatMessages = [...DEFAULT_CHAT_MESSAGES];
      try { sessionStorage.removeItem(CHAT_STORAGE_KEY); } catch {}
      renderChat(false);
      showToast('Chat history cleared.');
    });
    document.getElementById('drawerBackdrop')?.addEventListener('click', closeChat);
    document.getElementById('chatForm')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const input = document.getElementById('chatInput');
      const val = input.value;
      input.value = '';
      sendChatMessage(val);
    });

    // Keyboard friendliness in Wizard & Drawer
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && state.chatOpen) {
        closeChat();
        return;
      }
      if (state.view === 'profile' && !state.chatOpen && e.key === 'Enter') {
        if (document.activeElement?.tagName === 'BUTTON') return;
        e.preventDefault();
        document.getElementById('wizNextBtn')?.click();
      }
    });

    // Wire landing Ask triggers
    wireExplainAndJumpButtons(document.body);
    updateYearSwitchUI();
  }

  document.addEventListener('DOMContentLoaded', init);
})();
