// Net Worth Analytics: tiles, stacked liquid/illiquid trend, allocations, investments.

const LIQUID = '#0ea5e9';      // same as the Net Worth page
const ILLIQUID = '#a7770a';
const INVESTED = '#7602c3';    // the Investments category colour
const UNCLASSIFIED = '#9ca3af';

// Asset categories are user-defined, so they get the dataviz skill's validated
// 8-hue palette by their position in Net Worth Config (stable unless reordered).
const ASSET_PALETTE = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#4a3aa7', '#e34948'];

const nwFmt = (n, d = 0) => new Intl.NumberFormat(undefined, { minimumFractionDigits: d, maximumFractionDigits: d }).format(n);
let NW_CCY = 'CHF';            // the page's display currency (amounts arrive already converted)
const nwChf = (n, d = 0) => `${NW_CCY} ${nwFmt(Number(n) || 0, d)}`;
const nwSigned = (n, d = 0) => `${n >= 0 ? '+' : '−'}${nwFmt(Math.abs(n), d)}`;

function nwDate(iso, opts = { day: 'numeric', month: 'short', year: 'numeric' }) {
    const [y, m, d] = String(iso).slice(0, 10).split('-').map(Number);
    return new Date(y, m - 1, d).toLocaleDateString(undefined, opts);
}

const axisMoney = {
    ticks: { callback: v => v === 0 ? `${NW_CCY} 0` : `${NW_CCY} ${nwFmt(v / 1000)}k` },
    grid: { color: 'rgba(148,163,184,0.2)' },
};
const moneyTooltip = c => `${c.dataset.label}: ${nwChf(c.parsed.y)}`;

// A real time axis (snapshots are irregular: an 18-month gap must look like one).
// Linear scale over timestamps, so no date adapter library is needed.
const toTime = iso => { const [y, m, d] = String(iso).slice(0, 10).split('-').map(Number); return new Date(y, m - 1, d).getTime(); };
const timeAxis = points => {
    const xs = points.map(p => p.x);
    const pad = Math.max((Math.max(...xs) - Math.min(...xs)) * 0.02, 86400000);
    return {
        type: 'linear',
        min: Math.min(...xs) - pad,
        max: Math.max(...xs) + pad,
        grid: { display: false },
        // Ticks on the 1st of the month, every 1/2/3/6/12 months so at most ~7 show.
        afterBuildTicks: axis => { axis.ticks = monthTicks(axis.min, axis.max); },
        ticks: {
            autoSkip: false,
            callback: v => new Date(v).toLocaleDateString(undefined, { month: 'short', year: 'numeric' }),
        },
    };
};

function monthTicks(min, max) {
    const start = new Date(min), end = new Date(max);
    const months = (end.getFullYear() - start.getFullYear()) * 12 + end.getMonth() - start.getMonth();
    const step = [1, 2, 3, 6, 12].find(s => months / s <= 7) || 12;
    const d = new Date(start.getFullYear(), start.getMonth() + 1, 1);
    while (d.getMonth() % step !== 0) d.setMonth(d.getMonth() + 1);   // align to Jan/Apr/Jul… for readable steps
    const ticks = [];
    for (; d.getTime() <= max; d.setMonth(d.getMonth() + step)) ticks.push({ value: d.getTime() });
    return ticks;
}
const timeTitle = items => items.length ? new Date(items[0].parsed.x).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '';

function emptyChart(canvasId, message) {
    const box = document.getElementById(canvasId).parentElement;
    box.innerHTML = `<div class="empty-chart">${esc(message)}</div>`;
}

// ---------- tiles ----------

function renderTiles(trend, investments) {
    const last = trend[trend.length - 1];
    const first = trend[0];
    const tiles = [];
    if (last) {
        const total = Number(last.total_networth_chf);
        const growth = total - Number(first.total_networth_chf);
        const growthPct = Number(first.total_networth_chf) ? growth / Number(first.total_networth_chf) * 100 : 0;
        const liquidShare = total ? Number(last.total_liquid_chf) / total * 100 : 0;
        tiles.push(`
            <div class="summary-card total">
                <div class="label">Net worth</div>
                <div class="value big">${nwChf(total)}</div>
                <div class="sub-value">as of ${esc(nwDate(last.snapshot_date))}</div>
            </div>
            <div class="summary-card net">
                <div class="label">Growth</div>
                <div class="value"><span class="change ${growth >= 0 ? 'up' : 'down'}">${nwSigned(growth)}</span></div>
                <div class="sub-value">${nwSigned(growthPct, 1)}% since ${esc(nwDate(first.snapshot_date))} (${trend.length} snapshots)</div>
            </div>
            <div class="summary-card liquid">
                <div class="label">Liquid share</div>
                <div class="value">${nwFmt(liquidShare)}%</div>
                <div class="share-bar"><span style="width:${liquidShare}%; background:${LIQUID}"></span><span style="width:${100 - liquidShare}%; background:${ILLIQUID}"></span></div>
                <div class="sub-value">${nwChf(last.total_liquid_chf)} usable now</div>
            </div>`);
    } else {
        tiles.push(`<div class="summary-card total"><div class="label">Net worth</div><div class="value big">—</div>
            <div class="sub-value">Record snapshots on the Net Worth page to see your trend.</div></div>`);
    }
    const inv = investments[investments.length - 1];
    if (inv) {
        const prev = investments[investments.length - 2];
        const change = prev ? inv.total_chf - prev.total_chf : null;
        tiles.push(`
            <div class="summary-card invested">
                <div class="label">Investments</div>
                <div class="value">${nwChf(inv.total_chf)}</div>
                <div class="sub-value">as of ${esc(nwDate(inv.date))}${change != null ? ` · <span class="change ${change >= 0 ? 'up' : 'down'}">${nwSigned(change)}</span> since ${esc(nwDate(prev.date))}` : ''}</div>
            </div>`);
    }
    document.getElementById('tiles').innerHTML = tiles.join('');
}

// ---------- emergency fund ----------

const EF_COLORS = { low: '#dc2626', ok: '#d97706', comfortable: '#16a34a' };

function renderEmergencyFund(ef) {
    const summary = document.getElementById('efSummary');
    const [low, high] = ef.target_months;
    if (ef.months == null) {
        summary.innerHTML = '<p class="empty-state">Upload a few complete months of transactions to see how long your cash would last.</p>';
    } else {
        const scale = Math.max(high * 2, Math.ceil(ef.months + 1));
        const at = m => `${Math.min(m, scale) / scale * 100}%`;
        const w = ef.spending_window;
        const verdict = ef.status === 'low' ? `Below the 3-month minimum: about ${nwChf(ef.short_of_minimum_chf)} short.`
            : ef.status === 'ok' ? 'Within the 3 to 6 month range.'
            : `More than 6 months: about ${nwChf(ef.above_target_chf)} beyond that could be invested instead.`;
        summary.innerHTML = `
            <div class="ef-months" style="color:${EF_COLORS[ef.status]}">${nwFmt(ef.months, 1)} <span>months</span></div>
            <p class="ef-line">${nwChf(ef.cash_chf)} in cash ÷ ${nwChf(ef.monthly_spending_chf)} regular spending a month</p>
            <div class="ef-gauge" role="img" aria-label="${nwFmt(ef.months, 1)} months on a scale to ${scale}">
                <span class="zone" style="left:0; width:${at(low)}; background:#fee2e2"></span>
                <span class="zone" style="left:${at(low)}; width:calc(${at(high)} - ${at(low)}); background:#fef3c7"></span>
                <span class="zone" style="left:${at(high)}; right:0; background:#dcfce7"></span>
                <span class="marker" style="left:${at(ef.months)}; background:${EF_COLORS[ef.status]}"></span>
            </div>
            <div class="ef-scale"><span style="left:0">0</span><span style="left:${at(low)}">${low}</span><span style="left:${at(high)}">${high}</span><span style="left:100%">${scale} months</span></div>
            <p class="ef-verdict">${verdict}</p>
            ${w ? `<p class="ef-basis">Spending from ${esc(nwDate(w.from + '-01', { month: 'short', year: 'numeric' }))} to ${esc(nwDate(w.to + '-01', { month: 'short', year: 'numeric' }))}, trips left out.</p>` : ''}`;
    }
    document.getElementById('efAccounts').innerHTML = ef.accounts.length
        ? `<thead><tr><th>Counted as cash</th><th class="num">Value (${esc(NW_CCY)})</th></tr></thead><tbody>` +
          ef.accounts.map(a => `<tr><td>${esc(a.account_name)} <span class="perf-asof">${esc(nwDate(a.as_of))}</span></td><td class="num">${nwFmt(a.value_chf)}</td></tr>`).join('') +
          `<tr class="perf-group"><td><strong>Total</strong></td><td class="num"><strong>${nwFmt(ef.cash_chf)}</strong></td></tr></tbody>`
        : '<tr><td class="empty-state">No liquid cash or savings accounts with a value yet.</td></tr>';
}

// ---------- currency exposure ----------

const CURRENCY_COLORS = { CHF: '#dc2626', EUR: '#2a78d6', USD: '#1baf7a', 'Foreign (via fund)': '#a78bfa' };
const currencyColor = (code, i) => CURRENCY_COLORS[code] || ASSET_PALETTE[(i + 3) % ASSET_PALETTE.length];

function renderCurrencyExposure(fx) {
    const summary = document.getElementById('fxSummary');
    const columns = document.getElementById('fxColumns');
    if (!fx || !fx.currencies.length) {
        summary.innerHTML = '<p class="empty-state">Record account values on the Net Worth page to see your currencies.</p>';
        columns.innerHTML = '';
        return;
    }
    const money = (n, d = 0) => `${fx.home} ${nwFmt(Number(n) || 0, d)}`;
    const others = fx.currencies.filter(c => c.currency !== fx.home)
        .map(c => c.currency === 'Foreign (via fund)' ? "funds' foreign holdings" : c.currency);
    summary.innerHTML = `
        <div class="fx-headline">
            <div class="ef-months">${nwFmt(fx.foreign_pct)}% <span>outside ${esc(fx.home)}</span></div>
            <p class="ef-line">${money(fx.foreign)} of ${money(fx.total)}</p>
        </div>
        <div class="fx-overview">
            <div class="fx-bar">${fx.currencies.map((c, i) => `<span style="width:${c.share_pct}%; background:${currencyColor(c.currency, i)}" title="${esc(c.currency)}: ${nwFmt(c.share_pct, 1)}%"></span>`).join('')}</div>
            ${others.length ? `<p class="ef-verdict">If ${others.join(' and ')} moved 10% against the ${fx.home === 'EUR' ? 'euro' : fx.home === 'CHF' ? 'franc' : esc(fx.home)}, your net worth would change by about ${money(fx.move_10pct)}.</p>` : ''}
        </div>`;
    columns.innerHTML = fx.currencies.map((c, i) => `
        <section class="fx-col" style="border-top-color:${currencyColor(c.currency, i)}">
            <header>
                <span class="fx-code">${esc(c.currency)}</span>
                <span class="fx-share">${nwFmt(c.share_pct, 1)}%</span>
            </header>
            <div class="fx-amount">${money(c.value)}</div>
            <div class="fx-move">${c.move_10pct ? `10% move: ±${money(c.move_10pct)}` : `Your home currency here`}</div>
            <ul>${c.accounts.map(a => `<li><span>${esc(a.account_name)}</span><span>${nwFmt(a.value)}</span></li>`).join('')}</ul>
        </section>`).join('');
}

// ---------- money put in vs growth ----------

const PUT_IN = '#94a3b8';
const GROWTH = '#16a34a';
const LOSS = '#dc2626';

function growthText(chf, pct) {
    const cls = chf >= 0 ? 'up' : 'down';
    return `<span class="change ${cls}">${nwSigned(chf)}</span>${pct != null ? ` <span class="perf-pct ${cls}">${nwSigned(pct, 1)}%</span>` : ''}`;
}

// Growth as the headline (a coloured %), the amount small underneath.
function pctBadge(pct, strong = false) {
    if (pct == null) return '<span class="muted">—</span>';
    return `<span class="pct-badge ${pct >= 0 ? 'up' : 'down'}${strong ? ' strong' : ''}">${nwSigned(pct, 1)}%</span>`;
}

function renderPerformance(perf) {
    const t = perf.totals;
    const any = perf.institutions.length > 0;
    const hasRealised = perf.institutions.some(g => g.realised_chf);
    document.getElementById('perfTiles').innerHTML = any ? `
        <div class="perf-tile"><div class="label">Put in</div><div class="value">${nwChf(t.put_in_chf)}</div></div>
        <div class="perf-tile"><div class="label">Worth now</div><div class="value">${nwChf(t.value_chf)}</div></div>
        <div class="perf-tile highlight"><div class="label">Growth</div><div class="value">${pctBadge(t.growth_pct, true)}</div>
            <div class="sub">${nwSigned(t.growth_chf)} ${NW_CCY}</div></div>
        ${hasRealised ? `<div class="perf-tile"><div class="label">Realised P&amp;L</div><div class="value">${growthText(t.realised_chf, null)}</div></div>` : ''}` : '';

    // One "as of" line when every value has the same date; otherwise per account.
    const dates = new Set(perf.institutions.flatMap(g => g.accounts.map(r => r.as_of)));
    const common = dates.size === 1 ? [...dates][0] : null;
    document.getElementById('perfAsOf').textContent = any && common ? `Values as of ${nwDate(common)}. Amounts in ${NW_CCY}.` : any ? `Amounts in ${NW_CCY}.` : '';

    const head = `<thead><tr><th>Investment</th><th class="num">Put in</th><th class="num">Worth now</th><th class="num">Growth</th>
        <th class="num" title="Annualised return from dated contributions (Net Worth → Contributions)">Per year</th>${hasRealised ? '<th class="num">Realised</th>' : ''}</tr></thead>`;
    const perYear = r => r.yearly_pct != null
        ? `${pctBadge(r.yearly_pct)}<span class="cell-sub">since ${esc(nwDate(r.yearly_since, { month: 'short', year: 'numeric' }))}</span>`
        : r.yearly_short ? `<span class="muted" title="Less than a year of contributions: not annualised">under 1 yr</span>`
        : '<span class="muted">—</span>';
    const line = (r, group = false) => `
        <tr class="${group ? 'perf-group' : 'perf-account'}">
            <td>${group ? esc(r.institution) : `${esc(r.account_name)}${!common ? ` <span class="perf-asof">${esc(nwDate(r.as_of))}</span>` : ''}`}</td>
            <td class="num">${nwFmt(r.put_in_chf)}</td>
            <td class="num">${nwFmt(r.value_chf)}</td>
            <td class="num">${pctBadge(r.growth_pct, group)}<span class="cell-sub">${nwSigned(r.growth_chf)}</span></td>
            <td class="num">${perYear(r)}</td>
            ${hasRealised ? `<td class="num">${r.realised_chf ? nwSigned(r.realised_chf) : '<span class="muted">—</span>'}</td>` : ''}
        </tr>`;
    document.getElementById('perfTable').innerHTML = any
        ? head + '<tbody>' + perf.institutions.map(g =>
            line(g, true) + g.accounts.map(r => line(r)).join('')).join('') + '</tbody>'
        : '<tr><td class="empty-state">Nothing to compare yet: record values with a quantity and average price, or with the money you put in.</td></tr>';

    const missing = document.getElementById('perfMissing');
    missing.hidden = !perf.missing.length;
    missing.innerHTML = perf.missing.length
        ? `<i class="fa-solid fa-circle-info"></i> Not included yet, because there's no "money put in so far": ${perf.missing.map(m => `<strong>${esc(m.account_name)}</strong> (${nwChf(m.value_chf)})`).join(', ')}.
           Add it on the <a href="/networth">Net Worth</a> page by editing the account's latest value.`
        : '';

    destroyChart('performance');
    const h = perf.history;
    if (h.length < 1) return emptyChart('performanceChart', 'No history yet.');
    const pts = key => h.map(r => ({ x: toTime(r.date), y: r[key] }));
    registerChart('performance', new Chart(document.getElementById('performanceChart'), {
        type: 'line',
        data: {
            datasets: [
                { label: 'Put in', data: pts('put_in_chf'), borderColor: PUT_IN, backgroundColor: PUT_IN + '55', fill: 'origin', borderWidth: 2, pointRadius: 3 },
                { label: 'Worth', data: pts('value_chf'), borderColor: GROWTH, backgroundColor: GROWTH + '33', fill: '-1', borderWidth: 2, pointRadius: 3 },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: { position: 'bottom' },
                tooltip: {
                    callbacks: {
                        title: timeTitle,
                        label: moneyTooltip,
                        footer: items => {
                            const r = h[items[0].dataIndex];
                            return `Growth: ${nwSigned(r.growth_chf)} ${NW_CCY}`;
                        },
                    },
                },
            },
            scales: { x: timeAxis(pts('value_chf')), y: { ...axisMoney, beginAtZero: true } },
        },
    }));
}

// ---------- charts ----------

function renderNetWorthChart(trend) {
    destroyChart('netWorth');
    if (!trend.length) return emptyChart('netWorthChart', 'No snapshots yet.');
    const area = (label, key, color) => ({
        label,
        data: trend.map(r => ({ x: toTime(r.snapshot_date), y: Number(r[key]) })),
        borderColor: color,
        backgroundColor: color + '55',
        borderWidth: 2,
        fill: true,
        pointRadius: 4,
        pointBackgroundColor: color,
        cubicInterpolationMode: 'monotone',
    });
    registerChart('netWorth', new Chart(document.getElementById('netWorthChart'), {
        type: 'line',
        data: {
            datasets: [area('Liquid', 'total_liquid_chf', LIQUID), area('Illiquid', 'total_illiquid_chf', ILLIQUID)],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            interaction: { mode: 'index', intersect: false },
            plugins: {
                legend: { position: 'bottom' },
                tooltip: {
                    callbacks: {
                        title: timeTitle,
                        label: moneyTooltip,
                        footer: items => `Net worth: ${nwChf(items.reduce((s, i) => s + i.parsed.y, 0))}`,
                    },
                },
            },
            scales: {
                y: { ...axisMoney, stacked: true, beginAtZero: true },
                x: timeAxis(trend.map(r => ({ x: toTime(r.snapshot_date) }))),
            },
        },
    }));
}

function renderInvestmentChart(points) {
    destroyChart('investments');
    if (!points.length) return emptyChart('investmentChart', 'No investment accounts with values yet.');
    registerChart('investments', new Chart(document.getElementById('investmentChart'), {
        type: 'line',
        data: {
            datasets: [{
                label: 'Investments',
                data: points.map(p => ({ x: toTime(p.date), y: Number(p.total_chf) })),
                borderColor: INVESTED,
                backgroundColor: INVESTED + '22',
                borderWidth: 2,
                fill: 'origin',
                pointRadius: 4,
                pointBackgroundColor: INVESTED,
                cubicInterpolationMode: 'monotone',
            }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false }, tooltip: { callbacks: { title: timeTitle, label: moneyTooltip } } },
            scales: { y: { ...axisMoney, beginAtZero: true }, x: timeAxis(points.map(p => ({ x: toTime(p.date) }))) },
        },
    }));
}

function assetColor(name, categories) {
    const i = categories.findIndex(c => c.value === name);
    return i === -1 ? UNCLASSIFIED : ASSET_PALETTE[i % ASSET_PALETTE.length];
}

function shareRows(rows, nameKey, colorOf) {
    const total = rows.reduce((s, r) => s + Number(r.total_chf), 0);
    return rows.map(r => {
        const share = total ? Number(r.total_chf) / total * 100 : 0;
        const color = colorOf(r[nameKey]);
        return `
            <tr>
                <td><span class="swatch" style="background:${color}"></span>${esc(r[nameKey])}</td>
                <td class="bar-cell"><div class="bar-track"><div class="bar-fill" style="width:${share}%; background:${color}"></div></div></td>
                <td class="num">${nwFmt(share, 1)}%</td>
                <td class="num">${nwChf(r.total_chf)}</td>
            </tr>`;
    }).join('');
}

function renderAllocation(allocation, categories) {
    destroyChart('allocation');
    const table = document.getElementById('allocationTable');
    if (!allocation.length) {
        table.innerHTML = '<tr><td class="empty-state">No account values yet.</td></tr>';
        return emptyChart('allocationChart', '—');
    }
    const colors = allocation.map(r => assetColor(r.asset_category, categories));
    registerChart('allocation', new Chart(document.getElementById('allocationChart'), {
        type: 'doughnut',
        data: {
            labels: allocation.map(r => r.asset_category),
            datasets: [{ data: allocation.map(r => Number(r.total_chf)), backgroundColor: colors, borderWidth: 2, borderColor: '#fff' }],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            cutout: '62%',
            plugins: { legend: { display: false }, tooltip: { callbacks: { label: c => `${c.label}: ${nwChf(c.parsed)}` } } },
        },
    }));
    table.innerHTML = shareRows(allocation, 'asset_category', name => assetColor(name, categories));
}

function renderInstitutions(rows) {
    document.getElementById('institutionTable').innerHTML =
        shareRows(rows, 'institution', () => '#4f8ef7') || '<tr><td class="empty-state">No account values yet.</td></tr>';
}

// CHF | EUR switch: saves the choice as the display currency (like the dashboards' picker) and reloads.
function renderCurrencySwitch(data) {
    const el = document.getElementById('currencySwitch');
    el.innerHTML = data.available_currencies.map(c =>
        `<button type="button" data-currency="${esc(c)}" class="${c === data.currency ? 'active' : ''}" aria-pressed="${c === data.currency}">${esc(c)}</button>`).join('');
    el.onclick = async e => {
        const b = e.target.closest('button[data-currency]');
        if (!b || b.classList.contains('active')) return;
        el.querySelectorAll('button').forEach(x => x.disabled = true);
        await fetch('/api/settings', {
            method: 'PATCH',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ display_currency: b.dataset.currency }),
        });
        loadNetWorthCharts();
    };
}

// ---------- Swiss tax: taxable wealth and pillar 3a (always CHF) ----------

const chf = (n, d = 0) => `CHF ${nwFmt(Number(n) || 0, d)}`;

async function loadSwissTax(year) {
    const res = await fetch(`/api/analytics/swiss-tax${year ? `?year=${year}` : ''}`);
    if (!res.ok) return;
    const data = await res.json();
    const select = document.getElementById('taxYear');
    select.innerHTML = data.years.map(y => `<option value="${y}"${y === data.year ? ' selected' : ''}>${y}</option>`).join('');
    select.onchange = () => loadSwissTax(Number(select.value));
    renderTaxableWealth(data.taxable_wealth);
    renderPillar3a(data.pillar3a);
}

function renderTaxableWealth(t) {
    const above = t.above_threshold_chf > 0;
    document.getElementById('taxSummary').innerHTML = `
        <div class="tax-headline">
            <div><div class="ef-months">${chf(t.total_chf)}</div>
                <p class="ef-line">taxable on ${esc(nwDate(t.year_end))}</p></div>
            <div class="tax-threshold">
                <span class="tax-threshold-label">Tax-free up to <strong>${chf(t.threshold_chf)}</strong>
                    ${t.threshold_label ? `<span class="muted">(${esc(t.threshold_label)})</span>` : ''}
                    <button type="button" class="icon-btn small" id="taxThresholdEdit" title="Change the threshold"><i class="fa-solid fa-pen"></i></button></span>
                <span class="tax-verdict ${above ? 'above' : 'below'}">${above ? `${chf(t.above_threshold_chf)} above it` : 'Below threshold'}</span>
            </div>
        </div>`;
    document.getElementById('taxThresholdEdit').onclick = async () => {
        const amount = prompt('Tax-free wealth threshold (CHF):', t.threshold_chf);
        if (amount === null || amount.trim() === '' || isNaN(Number(amount)) || Number(amount) < 0) return;
        const label = prompt('Label (e.g. canton and status):', t.threshold_label);
        if (label === null) return;
        await fetch('/api/analytics/swiss-tax/threshold', {
            method: 'PUT', headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ threshold: Number(amount), label }),
        });
        loadSwissTax(t.year);
    };
    document.getElementById('taxTable').innerHTML = t.accounts.length ? `
        <thead><tr><th>Account</th><th>Institution</th><th class="num">Value</th><th class="num">Rate to CHF</th><th class="num">CHF</th></tr></thead>
        <tbody>${t.accounts.map(a => `<tr>
            <td>${esc(a.account_name)} <span class="perf-asof">${esc(nwDate(a.as_of))}</span></td>
            <td>${esc(a.institution || '—')}</td>
            <td class="num">${a.value_original != null ? `${esc(a.currency)} ${nwFmt(a.value_original)}` : '—'}</td>
            <td class="num">${a.currency === 'CHF' ? '<span class="muted">1</span>' : a.rate_to_chf != null ? nwFmt(a.rate_to_chf, 4) : '—'}</td>
            <td class="num">${nwFmt(a.value_chf)}</td></tr>`).join('')}
        <tr class="perf-group"><td colspan="4"><strong>Total</strong></td><td class="num"><strong>${nwFmt(t.total_chf)}</strong></td></tr></tbody>`
        : '<tr><td class="empty-state">No values recorded on or before this date.</td></tr>';
}

function renderPillar3a(p) {
    const pct = Math.min(100, p.used_pct || 0);
    const done = p.remaining_chf <= 0;
    document.getElementById('p3aSummary').innerHTML = `
        <div class="ef-months">${chf(p.paid_chf)} <span>of ${chf(p.limit_chf)}</span></div>
        <div class="p3a-bar" role="img" aria-label="${nwFmt(pct, 0)}% of the maximum paid"><span style="width:${pct}%" class="${done ? 'full' : ''}"></span></div>
        <div class="p3a-facts">
            <div><span>Paid</span><strong>${chf(p.paid_chf)}</strong></div>
            <div><span>Remaining</span><strong class="${done ? 'up' : ''}">${chf(p.remaining_chf)}</strong></div>
            <div><span>Deadline</span><strong>${esc(nwDate(p.deadline, { day: 'numeric', month: 'short' }))}</strong></div>
        </div>
        ${p.over_chf > 0 ? `<p class="ef-verdict down">${chf(p.over_chf)} over the maximum: the extra can't be deducted.</p>` : ''}
        <p class="ef-basis">Maximum for ${p.year}: ${chf(p.limit_chf)}${p.source === 'default' ? (p.from_year && p.from_year !== p.year ? ` (from ${p.from_year})` : ' (default)') : ''}
            <button type="button" class="link-btn" id="p3aLimitEdit">change</button></p>
        ${p.payments.length ? `<ul class="p3a-payments">${p.payments.map(x => `<li><span>${esc(nwDate(x.date))} · ${esc(x.account_name || '')}</span><span>${chf(x.amount_chf)}</span></li>`).join('')}</ul>`
            : '<p class="ef-basis">No 3a payments recorded this year. Add them in Net Worth → Contributions.</p>'}`;
    document.getElementById('p3aLimitEdit').onclick = async () => {
        const v = prompt(`Pillar 3a maximum for ${p.year} (CHF):`, p.limit_chf);
        if (v === null || !(Number(v) > 0)) return;
        await fetch(`/api/analytics/swiss-tax/3a-limit/${p.year}`, {
            method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ limit_chf: Number(v) }),
        });
        loadSwissTax(p.year);
    };
}

async function loadNetWorthCharts() {
    const [res, lookups] = await Promise.all([
        fetch('/api/analytics/networth-charts'),
        fetch('/api/networth/lookups').then(r => r.json()),
    ]);
    if (!res.ok) {
        console.error('Failed to load net worth charts');
        return;
    }
    const data = await res.json();
    NW_CCY = data.currency;
    renderCurrencySwitch(data);
    const note = document.getElementById('nwFxNote');
    note.hidden = data.currency === 'CHF';
    note.textContent = data.currency === 'CHF' ? '' :
        `Converted from CHF at the ECB rate of each date: snapshots and recorded values at theirs, latest values at today's (1 CHF = ${nwFmt(data.rate_from_chf, 4)} ${data.currency}). Percentages don't change.`;
    const categories = lookups.asset_categories || [];   // already in Config order
    renderTiles(data.networth_trend, data.investment_trend);
    renderEmergencyFund(data.emergency_fund);
    renderCurrencyExposure(data.currency_exposure);
    renderPerformance(data.performance);
    renderNetWorthChart(data.networth_trend);
    renderAllocation(data.asset_allocation, categories);
    renderInstitutions(data.institution_allocation);
    renderInvestmentChart(data.investment_trend);
    loadSwissTax();
}

document.addEventListener('DOMContentLoaded', loadNetWorthCharts);
