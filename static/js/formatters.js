/* TaxSaathi Formatting, Escaping & Animation Helpers */

window.TS = window.TS || {};

(function (TS) {
  TS.formatINR = function (value) {
    const n = Math.round(Number(value) || 0);
    const neg = n < 0;
    const s = Math.abs(n).toString();
    let out = s;
    if (s.length > 3) {
      const last3 = s.slice(-3);
      let rest = s.slice(0, -3);
      const parts = [];
      while (rest.length > 2) {
        parts.unshift(rest.slice(-2));
        rest = rest.slice(0, -2);
      }
      if (rest) parts.unshift(rest);
      out = parts.join(',') + ',' + last3;
    }
    return (neg ? '-₹' : '₹') + out;
  };

  TS.formatCompactINR = function (value) {
    const abs = Math.abs(Number(value) || 0);
    const sign = value < 0 ? '-' : '';
    if (abs >= 10000000) return `${sign}₹${(abs / 10000000).toFixed(2).replace(/\.00$/, '')}Cr`;
    if (abs >= 100000) return `${sign}₹${(abs / 100000).toFixed(abs % 100000 === 0 ? 0 : 1)}L`;
    if (abs >= 1000) return `${sign}₹${(abs / 1000).toFixed(abs % 1000 === 0 ? 0 : 1)}k`;
    return `${sign}₹${Math.round(abs)}`;
  };

  TS.parseNumber = function (raw) {
    if (raw === null || raw === undefined || raw === '') return 0;
    const cleaned = String(raw).replace(/[₹,\s]/g, '');
    const n = Number(cleaned);
    return Number.isFinite(n) && n >= 0 ? Math.round(n) : 0;
  };

  TS.escapeHTML = function (str) {
    return String(str ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  };

  TS.formatMarkdownLite = function (text) {
    const lines = String(text ?? '').split('\n');
    const out = [];
    let i = 0;

    function inlineFmt(str) {
      return TS.escapeHTML(str).replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
    }

    while (i < lines.length) {
      const line = lines[i].trim();
      if (line.startsWith('|') && line.endsWith('|') && i + 1 < lines.length && /^\|[\s:|-]+\|$/.test(lines[i + 1].trim())) {
        const headers = line.slice(1, -1).split('|').map((c) => inlineFmt(c.trim()));
        i += 2;
        const rows = [];
        while (i < lines.length && lines[i].trim().startsWith('|') && lines[i].trim().endsWith('|')) {
          rows.push(lines[i].trim().slice(1, -1).split('|').map((c) => inlineFmt(c.trim())));
          i += 1;
        }
        const thead = '<thead><tr>' + headers.map((h) => `<th>${h}</th>`).join('') + '</tr></thead>';
        const tbody = '<tbody>' + rows.map((r) => '<tr>' + r.map((c) => `<td>${c}</td>`).join('') + '</tr>').join('') + '</tbody>';
        out.push(`<div class="chat-table-wrap"><table class="chat-table">${thead}${tbody}</table></div>`);
        continue;
      }
      out.push(inlineFmt(lines[i]));
      i += 1;
    }
    return out.join('<br>').replace(/(<br>)+(<div class="chat-table-wrap">)/g, '$2').replace(/(<\/div>)(<br>)+/g, '$1');
  };

  TS.animateCountUp = function (el, target, duration = 720) {
    if (!el) return;
    const end = Math.round(Number(target) || 0);
    const prefersReduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    if (prefersReduced || duration <= 0) {
      el.textContent = TS.formatINR(end);
      return;
    }
    const startTime = performance.now();
    const startVal = 0;
    function tick(now) {
      const t = Math.min(1, (now - startTime) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      const current = Math.round(startVal + (end - startVal) * eased);
      el.textContent = TS.formatINR(current);
      if (t < 1) {
        requestAnimationFrame(tick);
      } else {
        el.textContent = TS.formatINR(end);
      }
    }
    requestAnimationFrame(tick);
  };

  TS.updateSliderFill = function (input, activeColor, trackColor) {
    if (!input) return;
    const min = Number(input.min) || 0;
    const max = Number(input.max) || 100;
    const val = Number(input.value) || 0;
    const pct = max > min ? ((val - min) / (max - min)) * 100 : 0;
    const active = activeColor || '#F4A259';
    const track = trackColor || 'rgba(15, 76, 92, 0.12)';
    input.style.background = `linear-gradient(to right, ${active} 0%, ${active} ${pct}%, ${track} ${pct}%, ${track} 100%)`;
  };
})(window.TS);
