/* TaxSaathi Custom Interactive SVG Charts — Zero CDN dependency, razor sharp */

window.TS = window.TS || {};

(function (TS) {
  function getTooltip() {
    return document.getElementById('chartTooltip');
  }

  function showTooltip(evt, title, value, note) {
    const tip = getTooltip();
    if (!tip) return;
    tip.innerHTML = `<div style="font-weight:700;margin-bottom:2px">${TS.escapeHTML(title)}</div>` +
      `<div style="font-family:var(--font-display);font-size:0.95rem;color:#F7BA82;font-weight:700">${TS.escapeHTML(value)}</div>` +
      (note ? `<div style="color:rgba(255,255,255,0.78);font-size:0.72rem;margin-top:2px">${TS.escapeHTML(note)}</div>` : '');
    const x = Math.min(window.innerWidth - 250, Math.max(12, evt.clientX + 14));
    const y = Math.min(window.innerHeight - 100, Math.max(12, evt.clientY - 14));
    tip.style.left = x + 'px';
    tip.style.top = y + 'px';
    tip.classList.add('visible');
  }

  function hideTooltip() {
    const tip = getTooltip();
    if (tip) tip.classList.remove('visible');
  }

  function buildWaterfallSteps(regimeObj, stage) {
    if (stage === 'tax') {
      const steps = [
        { label: 'Slab Tax', delta: regimeObj.slab_tax, kind: 'start', note: 'Tax from progressive slabs before rebate' },
      ];
      if (regimeObj.rebate > 0) {
        steps.push({ label: 'Rebate', delta: -regimeObj.rebate, kind: 'relief', note: regimeObj.rebate_section });
      }
      if (regimeObj.marginal_relief > 0) {
        steps.push({ label: 'Marg. Relief', delta: -regimeObj.marginal_relief, kind: 'relief', note: 'Caps tax above ₹12L cliff' });
      }
      steps.push({ label: '4% Cess', delta: regimeObj.cess, kind: 'tax', note: 'Health & Education Cess' });
      steps.push({ label: 'Final Tax', delta: regimeObj.total_tax, kind: 'end', note: `Effective rate: ${regimeObj.effective_tax_rate}%` });
      return steps;
    }

    // Default: Income -> Taxable Income
    const steps = [
      { label: 'Gross', delta: regimeObj.gross_income, kind: 'start', note: 'Salary + other interest income' },
      { label: 'Std. Ded.', delta: -regimeObj.standard_deduction, kind: 'deduction', note: 'Automatic salaried deduction' },
    ];
    if (regimeObj.hra_exemption > 0) {
      steps.push({ label: 'HRA', delta: -regimeObj.hra_exemption, kind: 'deduction', note: 'Old regime house rent exemption' });
    }
    if (regimeObj.chapter_deductions > 0) {
      steps.push({ label: 'Sec 123-126', delta: -regimeObj.chapter_deductions, kind: 'deduction', note: '80C, 80D, NPS & interest deduction' });
    }
    steps.push({ label: 'Taxable', delta: regimeObj.taxable_income, kind: 'end', note: 'Income taxed across slabs' });
    return steps;
  }

  TS.renderWaterfallChart = function (container, regimeObj, stage) {
    if (!container || !regimeObj) return;
    const steps = buildWaterfallSteps(regimeObj, stage || 'income');

    // Compute running bar ranges
    let running = 0;
    const bars = steps.map((s) => {
      if (s.kind === 'start' || s.kind === 'end') {
        const y0 = 0;
        const y1 = Math.max(0, s.delta);
        if (s.kind === 'start') running = y1;
        return { ...s, y0, y1 };
      }
      const start = running;
      const end = Math.max(0, running + s.delta);
      running = end;
      return { ...s, y0: Math.min(start, end), y1: Math.max(start, end) };
    });

    const maxVal = Math.max(1000, ...bars.map((b) => Math.max(b.y0, b.y1))) * 1.18;
    const W = 620;
    const H = 264;
    const padL = 56;
    const padR = 16;
    const padT = 28;
    const padB = 46;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const yScale = (v) => padT + plotH - (v / maxVal) * plotH;

    const colorMap = {
      start: '#0F4C5C',
      end: stage === 'tax' ? '#D97E2E' : '#166478',
      deduction: '#5BBA8F',
      relief: '#5BBA8F',
      tax: '#F4A259',
    };

    const gridLines = [0, 0.25, 0.5, 0.75, 1].map((frac) => {
      const val = maxVal * frac;
      const y = yScale(val);
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="rgba(15,76,92,0.08)" stroke-dasharray="${frac === 0 ? '' : '4 4'}"/>
        <text x="${padL - 8}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#6F8389" font-size="11" font-weight="500">${TS.escapeHTML(TS.formatCompactINR(val))}</text>
      `;
    }).join('');

    const slotW = plotW / bars.length;
    const barW = Math.min(68, slotW * 0.62);

    const connectors = bars.map((b, i) => {
      if (i === bars.length - 1) return '';
      const next = bars[i + 1];
      const x1 = padL + i * slotW + slotW / 2 + barW / 2;
      const x2 = padL + (i + 1) * slotW + slotW / 2 - barW / 2;
      const connVal = b.kind === 'start' || b.kind === 'end' ? b.y1 : (b.delta < 0 ? b.y0 : b.y1);
      if (next.kind === 'end' && stage === 'tax') {
        // Connect straight to end total
        const y = yScale(connVal);
        return `<line x1="${x1.toFixed(1)}" y1="${y.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(15,76,92,0.22)" stroke-dasharray="3 3" stroke-width="1.2"/>`;
      }
      const y = yScale(connVal);
      return `<line x1="${x1.toFixed(1)}" y1="${y.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(15,76,92,0.24)" stroke-dasharray="3 3" stroke-width="1.2"/>`;
    }).join('');

    const barSvg = bars.map((b, i) => {
      const cx = padL + i * slotW + slotW / 2;
      const x = cx - barW / 2;
      const yTop = yScale(b.y1);
      const h = Math.max(4, yScale(b.y0) - yTop);
      const fill = colorMap[b.kind] || '#0F4C5C';
      const displayVal = b.kind === 'start' || b.kind === 'end'
        ? TS.formatCompactINR(b.delta)
        : (b.delta >= 0 ? '+' : '') + TS.formatCompactINR(b.delta);
      const fullVal = b.kind === 'start' || b.kind === 'end'
        ? TS.formatINR(b.delta)
        : (b.delta >= 0 ? '+' : '') + TS.formatINR(b.delta);

      return `
        <g class="wf-group" style="cursor:pointer" data-title="${TS.escapeHTML(b.label)}" data-val="${TS.escapeHTML(fullVal)}" data-note="${TS.escapeHTML(b.note || '')}">
          <rect class="wf-bar" x="${x.toFixed(1)}" y="${yTop.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}" rx="7" fill="${fill}" style="animation-delay:${i * 75}ms"/>
          <text x="${cx.toFixed(1)}" y="${Math.max(14, yTop - 7).toFixed(1)}" text-anchor="middle" fill="#0F2329" font-size="11" font-weight="700">${TS.escapeHTML(displayVal)}</text>
          <text x="${cx.toFixed(1)}" y="${H - 18}" text-anchor="middle" fill="#465D65" font-size="11" font-weight="600">${TS.escapeHTML(b.label)}</text>
        </g>
      `;
    }).join('');

    container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Tax journey waterfall chart">${gridLines}${connectors}${barSvg}</svg>`;

    container.querySelectorAll('.wf-group').forEach((g) => {
      g.addEventListener('pointermove', (e) => {
        showTooltip(e, g.dataset.title, g.dataset.val, g.dataset.note);
      });
      g.addEventListener('pointerleave', hideTooltip);
      g.addEventListener('click', (e) => {
        showTooltip(e, g.dataset.title, g.dataset.val, g.dataset.note);
      });
    });
  };

  TS.renderComparisonBarChart = function (container, result) {
    if (!container || !result) return;
    const newR = result.new_regime;
    const oldR = result.old_regime;

    const groups = [
      { label: 'Deductions', newVal: newR.total_deductions, oldVal: oldR.total_deductions, note: 'Exemptions & deductions claimed' },
      { label: 'Slab Tax', newVal: newR.slab_tax, oldVal: oldR.slab_tax, note: 'Before rebate & marginal relief' },
      { label: 'Final Tax', newVal: newR.total_tax, oldVal: oldR.total_tax, note: 'Includes 4% cess' },
    ];

    const maxVal = Math.max(10000, ...groups.flatMap((g) => [g.newVal, g.oldVal])) * 1.22;
    const W = 400;
    const H = 264;
    const padL = 52;
    const padR = 14;
    const padT = 28;
    const padB = 46;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const yScale = (v) => padT + plotH - (v / maxVal) * plotH;

    const gridLines = [0, 0.33, 0.66, 1].map((f) => {
      const val = maxVal * f;
      const y = yScale(val);
      return `
        <line x1="${padL}" y1="${y.toFixed(1)}" x2="${W - padR}" y2="${y.toFixed(1)}" stroke="rgba(15,76,92,0.08)" stroke-dasharray="${f === 0 ? '' : '4 4'}"/>
        <text x="${padL - 7}" y="${(y + 4).toFixed(1)}" text-anchor="end" fill="#6F8389" font-size="11">${TS.escapeHTML(TS.formatCompactINR(val))}</text>
      `;
    }).join('');

    const slotW = plotW / groups.length;
    const barW = Math.min(34, slotW * 0.28);
    const gap = 6;

    const barsSvg = groups.map((g, i) => {
      const cx = padL + i * slotW + slotW / 2;
      const xNew = cx - barW - gap / 2;
      const xOld = cx + gap / 2;
      const yNew = yScale(g.newVal);
      const yOld = yScale(g.oldVal);
      const hNew = Math.max(4, yScale(0) - yNew);
      const hOld = Math.max(4, yScale(0) - yOld);

      return `
        <g>
          <rect class="wf-bar cmp-bar" x="${xNew.toFixed(1)}" y="${yNew.toFixed(1)}" width="${barW}" height="${hNew.toFixed(1)}" rx="6" fill="#0F4C5C"
            style="cursor:pointer;animation-delay:${i * 90}ms"
            data-title="New Regime · ${TS.escapeHTML(g.label)}" data-val="${TS.escapeHTML(TS.formatINR(g.newVal))}" data-note="${TS.escapeHTML(g.note)}"/>
          <rect class="wf-bar cmp-bar" x="${xOld.toFixed(1)}" y="${yOld.toFixed(1)}" width="${barW}" height="${hOld.toFixed(1)}" rx="6" fill="#F4A259"
            style="cursor:pointer;animation-delay:${i * 90 + 60}ms"
            data-title="Old Regime · ${TS.escapeHTML(g.label)}" data-val="${TS.escapeHTML(TS.formatINR(g.oldVal))}" data-note="${TS.escapeHTML(g.note)}"/>
          <text x="${(xNew + barW / 2).toFixed(1)}" y="${Math.max(14, yNew - 6).toFixed(1)}" text-anchor="middle" fill="#0F4C5C" font-size="10" font-weight="700">${TS.escapeHTML(TS.formatCompactINR(g.newVal))}</text>
          <text x="${(xOld + barW / 2).toFixed(1)}" y="${Math.max(14, yOld - 6).toFixed(1)}" text-anchor="middle" fill="#B6631B" font-size="10" font-weight="700">${TS.escapeHTML(TS.formatCompactINR(g.oldVal))}</text>
          <text x="${cx.toFixed(1)}" y="${H - 18}" text-anchor="middle" fill="#465D65" font-size="11" font-weight="600">${TS.escapeHTML(g.label)}</text>
        </g>
      `;
    }).join('');

    container.innerHTML = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="New vs Old comparison bar chart">${gridLines}${barsSvg}</svg>`;

    container.querySelectorAll('.cmp-bar').forEach((r) => {
      r.addEventListener('pointermove', (e) => showTooltip(e, r.dataset.title, r.dataset.val, r.dataset.note));
      r.addEventListener('pointerleave', hideTooltip);
      r.addEventListener('click', (e) => showTooltip(e, r.dataset.title, r.dataset.val, r.dataset.note));
    });
  };
})(window.TS);
