/* TaxSaathi API Client — talks strictly to Python backend */

window.TS = window.TS || {};

(function (TS) {
  async function postJSON(url, body) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const err = new Error(data.error || `Request failed (${res.status})`);
      err.field = data.field;
      err.code = data.code;
      err.status = res.status;
      throw err;
    }
    return data;
  }

  TS.api = {
    getRules: async function (taxYear) {
      const res = await fetch(`/api/rules/${encodeURIComponent(taxYear)}`);
      if (!res.ok) throw new Error('Unable to load tax rules');
      return res.json();
    },
    calculate: function (profile) {
      return postJSON('/api/calculate', profile);
    },
    opportunities: function (profile) {
      return postJSON('/api/opportunities', profile);
    },
    simulate: function (baseline, scenario) {
      return postJSON('/api/simulate', { baseline, scenario });
    },
    ask: function (question, profile, history) {
      return postJSON('/api/ask', { question, profile, history: history || [] });
    },
    downloadReportPDF: async function (profile) {
      const res = await fetch('/api/report', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(profile || {}),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.error || 'Could not generate PDF report');
      }
      return res.blob();
    },
  };
})(window.TS);
