/* ShopOps dashboard — zero dependencies */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
let uid = 0;
const state = { meta: null, monthly: [], structure: null, sellers: null, users: null, delivery: null, risk: null, tab: "overview" };

const TABS = {
  overview: { kicker: "OVERVIEW", title: "经营总览", hint: "先看经营基本盘：GMV、迟到、评分与复购。" },
  structure: { kicker: "STRUCTURE", title: "经营结构", hint: "品类、州与卖家：增长来自哪里，体验风险又集中在谁身上。" },
  users: { kicker: "CUSTOMERS", title: "用户与复购", hint: "首购月队列留存与 RFM 分层，并诚实面对低复购的现实。" },
  delivery: { kicker: "DELIVERY", title: "履约与口碑", hint: "迟到值多少分？用控制变量与倾向分层给出区间估计。" },
  risk: { kicker: "ACTION", title: "风险与行动", hint: "只盯一部分订单，如何最大化拦住迟到单？" },
  method: { kicker: "METHOD", title: "口径与边界", hint: "每个数字怎么定义、怎么算、不能说明什么。" },
};

const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const num = (v, d = 2) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Number(v).toFixed(d));
const int = (v) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : Math.round(Number(v)).toLocaleString("en-US"));
const pct = (v, d = 2) => (v === null || v === undefined || Number.isNaN(Number(v)) ? "—" : `${(Number(v) * 100).toFixed(d)}%`);
const money = (v, d = 2) => (v >= 1e6 ? `R$ ${(v / 1e6).toFixed(d)}M` : v >= 1e3 ? `R$ ${(v / 1e3).toFixed(1)}k` : `R$ ${Number(v).toFixed(0)}`);

/* tooltip */
const tip = $("#tooltip");
function showTip(html, ev) { tip.innerHTML = html; tip.classList.add("show"); moveTip(ev); }
function moveTip(ev) {
  const r = tip.getBoundingClientRect(); let x = ev.clientX + 14, y = ev.clientY + 14;
  if (x + r.width > innerWidth - 8) x = ev.clientX - r.width - 14;
  if (y + r.height > innerHeight - 8) y = ev.clientY - r.height - 14;
  tip.style.left = Math.max(6, x) + "px"; tip.style.top = Math.max(6, y) + "px";
}
document.addEventListener("mouseover", (ev) => { const el = ev.target.closest("[data-tip]"); if (el) showTip(el.getAttribute("data-tip"), ev); });
document.addEventListener("mousemove", (ev) => { if (tip.classList.contains("show")) moveTip(ev); });
document.addEventListener("mouseout", (ev) => { if (ev.target.closest("[data-tip]")) tip.classList.remove("show"); });

function switchTab(name, scroll = true) {
  if (!TABS[name]) return;
  state.tab = name;
  $$(".pane").forEach((p) => p.classList.toggle("active", p.id === `pane-${name}`));
  $$("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === name));
  $("#paneKicker").textContent = TABS[name].kicker; $("#paneTitle").textContent = TABS[name].title; $("#paneHint").textContent = TABS[name].hint;
  if (location.hash !== `#${name}`) history.replaceState(null, "", `#${name}`);
  if (scroll) $("#workspace").scrollIntoView({ behavior: "smooth", block: "start" });
}

/* ---------- hero ---------- */
function renderHero() {
  const m = state.meta, k = m.kpi;
  $("#heroFoot").innerHTML = `<span><b>${int(k.orders)}</b> 订单</span><span><b>${money(k.gmv)}</b> 有效 GMV</span><span><b>${pct(k.lateRate)}</b> 迟到率</span><span><b>${num(k.avgReview, 2)}</b> 平均评分</span>`;
  const stats = [
    [money(k.gmv), "", "有效 GMV", `有效订单 ${int(k.validOrders)} · 客单价 R$ ${num(k.aov, 0)}`],
    [pct(k.lateRate), "", "迟到率", `${int(k.lateOrders)} / ${int(k.deliveredOrders)} 已签收订单`],
    [num(k.avgReview, 2), "分", "平均评分", `低分率 ${pct(k.lowReviewRate)} · 好评率 ${pct(k.highReviewRate)}`],
    [pct(k.repeatRate), "", "复购客户占比", `${int(k.repeatCustomers)} / ${int(k.customers)} 位客户`],
    [`${pct(m.risk.top20Capture, 1)}`, "", "top-20% 订单捕获的迟到单", `风险模型 AUC ${num(m.risk.auc, 3)} · 基线 ${num(m.risk.baselineAuc, 3)}`],
  ];
  $("#statStrip").innerHTML = stats.map(([v, u, kk, c]) => `<div class="stat"><div class="num">${v}${u ? `<small>${u}</small>` : ""}</div><div class="cap">${kk} · ${c}</div></div>`).join("");
  $("#highlights").innerHTML = m.highlights.map((h) => `<article class="hl"><div class="kicker">${esc(h.kicker)}</div><div class="big">${esc(h.stat)}<small>${esc(h.unit)}</small></div><h3>${esc(h.title)}</h3><p>${esc(h.body)}</p></article>`).join("");
}

/* ---------- overview ---------- */
function renderOverview() {
  const rows = state.monthly;
  const W = 720, H = 320, L = 58, R = 50, T = 18, B = 38;
  const maxGmv = Math.max(...rows.map((r) => r.gmv)) * 1.1;
  const maxLate = 0.14;
  const x0 = L, plotW = W - L - R, plotH = H - T - B;
  const bw = plotW / rows.length;
  const x = (i) => x0 + i * bw + bw / 2;
  const yg = (v) => T + (1 - v / maxGmv) * plotH;
  const yl = (v) => T + (1 - Math.min(v, maxLate) / maxLate) * plotH;
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="月度 GMV 与迟到率">`;
  for (let i = 0; i <= 4; i++) {
    const v = (maxGmv * i) / 4, y = yg(v);
    s += `<line x1="${L}" x2="${W - R}" y1="${y}" y2="${y}" class="grid-line"/><text x="${L - 8}" y="${y + 3}" text-anchor="end" class="axis-text">${v >= 1e6 ? (v / 1e6).toFixed(1) + "M" : Math.round(v / 1000) + "k"}</text>`;
    const pv = (maxLate * i) / 4;
    s += `<text x="${W - R + 8}" y="${y + 3}" class="axis-text" fill="var(--orange)">${(pv * 100).toFixed(1)}%</text>`;
  }
  s += `<text x="16" y="${T + plotH / 2}" text-anchor="middle" class="axis-title" transform="rotate(-90 16 ${T + plotH / 2})">GMV（R$）</text>`;
  s += `<text x="${W - 12}" y="${T + plotH / 2}" text-anchor="middle" class="axis-title" fill="var(--orange)" transform="rotate(90 ${W - 12} ${T + plotH / 2})">迟到率</text>`;
  rows.forEach((r, i) => {
    const barH = Math.max(2, (r.gmv / maxGmv) * plotH);
    const fill = r.is_complete ? "var(--navy-2)" : "#cfc7b6";
    const tipd = `<b>${r.month}</b>${r.is_complete ? "" : " · 不完整月"}<br>GMV ${money(r.gmv)} · 订单 ${int(r.orders)} · AOV R$ ${num(r.aov, 0)}<br>迟到率 ${pct(r.late_rate)} · 平均评分 ${num(r.avg_review, 2)}`;
    s += `<rect x="${x(i) - bw * 0.31}" y="${yg(r.gmv)}" width="${bw * 0.62}" height="${barH}" rx="2.5" fill="${fill}" data-tip="${tipd}"/>`;
  });
  const pts = rows.filter((r) => r.is_complete && r.late_rate != null).map((r) => `${x(rows.indexOf(r))},${yl(r.late_rate)}`);
  s += `<polyline points="${pts.join(" ")}" fill="none" stroke="var(--orange)" stroke-width="2.2" stroke-linejoin="round"/>`;
  rows.forEach((r) => {
    if (!r.is_complete || r.late_rate == null) return;
    const i = rows.indexOf(r);
    s += `<circle cx="${x(i)}" cy="${yl(r.late_rate)}" r="2.6" fill="var(--orange)" stroke="#fff" stroke-width="1" data-tip="<b>${r.month}</b><br>迟到率 ${pct(r.late_rate)} · 已签收 ${int(r.delivered_orders)}"/>`;
  });
  rows.forEach((r, i) => { if (i % 3 === 0) s += `<text x="${x(i)}" y="${H - B + 16}" text-anchor="middle" class="axis-text">${r.month.slice(2)}</text>`; });
  s += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/></svg>`;
  $("#monthlyChart").innerHTML = s;

  const k = state.meta.kpi;
  const stages = [
    ["全部订单", k.orders, "100%"],
    ["有效 GMV 订单", k.validOrders, pct(k.validOrders / k.orders, 1)],
    ["已签收订单", k.deliveredOrders, pct(k.deliveredOrders / k.orders, 1)],
    ["进入评分分析", state.delivery.descriptive.n, pct(state.delivery.descriptive.n / k.orders, 1)],
  ];
  $("#orderFunnel").innerHTML = stages.map(([name, v, p]) => `<div class="bar-row"><div class="bar-label">${name}</div><div class="bar-track"><div class="bar-fill" style="width:${(v / k.orders) * 100}%;background:linear-gradient(90deg,var(--navy-3),var(--navy))"></div></div><div class="bar-value">${int(v)} <span>${p}</span></div></div>`).join("") +
    `<div class="bar-row"><div class="bar-label" style="color:var(--orange)">其中：迟到订单</div><div class="bar-track"><div class="bar-fill" style="width:${(k.lateOrders / k.orders) * 100}%;background:var(--orange)"></div></div><div class="bar-value" style="color:var(--orange)">${int(k.lateOrders)} <span>${pct(k.lateRate)}</span></div></div>`;
  $("#reviewPills").innerHTML = `<div class="pill"><div class="v">${pct(k.highReviewRate, 1)}</div><div class="k">好评率（4–5 星）</div></div><div class="pill warn"><div class="v">${pct(k.lowReviewRate, 1)}</div><div class="k">低分率（1–2 星）</div></div><div class="pill"><div class="v">${num(k.avgDeliveryDays, 1)} 天</div><div class="k">平均签收（承诺 ${num(k.avgEstimatedDays, 1)} 天）</div></div><div class="pill"><div class="v">${pct(k.canceledRate, 2)}</div><div class="k">取消率</div></div>`;

  const regQ = "重点治理（规模大·迟到高）";
  const regN = state.meta.seller.quadrants[regQ] || 0;
  const regShare = state.meta.seller.quadrantGmvShare[regQ] || 0;
  const reg = state.delivery.regression;
  const top10 = state.risk.topk.find((t) => Math.abs(t.k - 0.10) < 1e-9);
  const top20 = state.risk.topk.find((t) => Math.abs(t.k - 0.20) < 1e-9);
  $("#overviewFacts").innerHTML = `
    <div class="fact"><div class="n">${num(reg.review_score.coef, 2)}<small>分 / 迟到单</small></div><h4>迟到一单，评分掉 1.7 分</h4><p>控制品类、州、价格、运费、承诺时效、月份等之后仍成立（95% CI ${num(reg.review_score.ci_low, 2)} ~ ${num(reg.review_score.ci_high, 2)}）；1–2 星概率 +${num(reg.low_review.coef * 100, 1)}pp。倾向分层复核：${num(state.delivery.propensityStrata.review_score.estimate, 2)} 分。</p></div>
    <div class="fact"><div class="n">${pct(top20.capture_rate, 1)}<small>top-20% 捕获</small></div><h4>只盯两成订单，拦住三成迟到</h4><p>模型 AUC ${num(state.risk.model.auc, 3)} vs 卖家历史基线 ${num(state.risk.baseline.auc, 3)}；top-10% 捕获 ${pct(top10.capture_rate, 1)}、lift ${num(top10.lift, 2)}。适合做人工排查优先级，不适合自动拒单。</p></div>
    <div class="fact"><div class="n">${regN}<small>家 / 占 GMV ${pct(regShare, 1)}</small></div><h4>${regN} 家卖家值得先做履约治理</h4><p>在 ≥20 单的 ${state.sellers.activeCount} 家活跃卖家中，高规模（GMV P75+）且高迟到（迟到率 P75+）的卖家只有 ${regN} 家，却贡献了活跃卖家 GMV 的 ${pct(regShare, 1)}。</p></div>`;
}

/* ---------- structure ---------- */
function barRows(items, opts) {
  const max = Math.max(...items.map((d) => d.v));
  return items.map((d) => `<div class="bar-row"><div class="bar-label" data-tip="${esc(d.tip || d.label)}">${esc(d.label)}</div><div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, (d.v / max) * 100)}%;background:${d.color || "linear-gradient(90deg,var(--navy-3),var(--navy))"}"></div></div><div class="bar-value">${esc(d.text)}${d.sub ? `<span>${esc(d.sub)}</span>` : ""}</div></div>`).join("");
}
function renderStructure() {
  const st = state.structure;
  const cats = st.categories.filter((c) => c.main_category !== "其他").sort((a, b) => b.gmv - a.gmv).slice(0, 15);
  const other = st.categories.find((c) => c.main_category === "其他");
  const catItems = cats.map((c) => ({ label: c.main_category.length > 26 ? c.main_category.slice(0, 25) + "…" : c.main_category, v: c.gmv, text: money(c.gmv), sub: `迟到 ${pct(c.late_rate, 1)} · ${num(c.avg_review, 2)} 分`, color: c.late_rate > 0.12 ? "linear-gradient(90deg,#f0a27f,var(--orange))" : undefined, tip: `${c.main_category}<br>订单 ${int(c.orders)} · GMV ${money(c.gmv)}<br>迟到率 ${pct(c.late_rate)} · 平均评分 ${num(c.avg_review, 2)} · 低分率 ${pct(c.low_review_rate)}` }));
  if (other) catItems.push({ label: "其他品类", v: other.gmv, text: money(other.gmv), sub: `迟到 ${pct(other.late_rate, 1)}`, color: "#b9c0c5" });
  $("#categoryChart").innerHTML = `<div class="bar-list">${barRows(catItems)}</div><p class="small-note">Top 5 品类贡献 GMV 的 ${pct(st.topCategoryConcentration.top5, 1)}，Top 10 贡献 ${pct(st.topCategoryConcentration.top10, 1)}；橙色条 = 迟到率高于 12% 的品类。</p>`;

  const states = st.states.filter((x) => x.customer_state !== "其他").slice(0, 15);
  $("#stateChart").innerHTML = `<div class="bar-list">${barRows(states.map((x, i) => ({ label: `${x.customer_state}${i === 0 ? " · 圣保罗" : i === 1 ? " · 里约" : i === 2 ? " · 米纳斯" : ""}`, v: x.orders, text: int(x.orders), sub: `迟到 ${pct(x.late_rate, 1)} · ${num(x.avg_review, 2)} 分`, tip: `${x.customer_state}<br>订单 ${int(x.orders)} · GMV ${money(x.gmv)}<br>迟到率 ${pct(x.late_rate)} · 平均评分 ${num(x.avg_review, 2)}` })))}</div><p class="small-note">按客户州统计，仅列订单量 Top 15；州与卖家州之间的距离在回归中以“是否同州”与双州固定效应近似控制。</p>`;

  // seller scatter
  const sl = state.sellers, rows = sl.sellers;
  const W = 620, H = 410, L = 54, R = 18, T = 20, B = 42;
  const xs = rows.map((r) => Math.log10(r.gmv));
  const xmin = Math.floor(Math.min(...xs, Math.log10(sl.thresholds.gmv_q75)) * 2) / 2, xmax = Math.ceil(Math.max(...xs) * 2) / 2;
  const ymax = Math.min(0.45, Math.max(0.2, Math.ceil(Math.max(...rows.map((r) => r.late_rate)) * 10) / 10));
  const x = (v) => L + ((Math.log10(v) - xmin) / (xmax - xmin)) * (W - L - R);
  const y = (v) => T + (1 - Math.min(v, ymax) / ymax) * (H - T - B);
  const gq = x(sl.thresholds.gmv_q75), lq = y(sl.thresholds.late_q75);
  const colors = { "重点治理（规模大·迟到高）": "#e2642e", "标杆（规模大·迟到低）": "#2c7a57", "观察（规模小·迟到高）": "#b88a2f", "其他（规模小·迟到低）": "#9fb1bb" };
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="卖家规模与迟到率">`;
  s += `<rect x="${gq}" y="${T}" width="${W - R - gq}" height="${lq - T}" fill="rgba(226,100,46,.06)"/>`;
  s += `<rect x="${L}" y="${T}" width="${gq - L}" height="${lq - T}" fill="rgba(44,122,87,.05)"/>`;
  for (let t = Math.ceil(xmin * 2) / 2; t <= xmax + 1e-9; t += 0.5) {
    const px = L + ((t - xmin) / (xmax - xmin)) * (W - L - R);
    s += `<line x1="${px}" x2="${px}" y1="${T}" y2="${H - B}" class="grid-line"/><text x="${px}" y="${H - B + 16}" text-anchor="middle" class="axis-text">R$${Math.round(Math.pow(10, t) / 1000)}k</text>`;
  }
  for (let i = 0; i <= 4; i++) {
    const v = (ymax * i) / 4, py = y(v);
    s += `<line x1="${L}" x2="${W - R}" y1="${py}" y2="${py}" class="grid-line"/><text x="${L - 8}" y="${py + 3}" text-anchor="end" class="axis-text">${(v * 100).toFixed(0)}%</text>`;
  }
  s += `<line x1="${gq}" x2="${gq}" y1="${T}" y2="${H - B}" stroke="rgba(226,100,46,.5)" stroke-dasharray="4 4"/><line x1="${L}" x2="${W - R}" y1="${lq}" y2="${lq}" stroke="rgba(226,100,46,.5)" stroke-dasharray="4 4"/>`;
  s += `<text x="${gq - 6}" y="${T + 12}" text-anchor="end" class="axis-text" fill="var(--orange)">规模线 GMV ≥ ${money(sl.thresholds.gmv_q75)}</text>`;
  s += `<text x="${W - R - 4}" y="${lq - 6}" text-anchor="end" class="axis-text" fill="var(--orange)">迟到线 ${pct(sl.thresholds.late_q75, 1)}</text>`;
  s += `<line x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}" class="axis-line"/><line x1="${L}" x2="${L}" y1="${T}" y2="${H - B}" class="axis-line"/>`;
  s += `<text x="${(L + W - R) / 2}" y="${H - 6}" text-anchor="middle" class="axis-title">卖家 GMV（对数刻度）</text><text x="14" y="${(T + H - B) / 2}" text-anchor="middle" class="axis-title" transform="rotate(-90 14 ${(T + H - B) / 2})">迟到率</text>`;
  [...rows].sort((a, b) => (a.quadrant === "其他（规模小·迟到低）" ? 1 : 0) - (b.quadrant === "其他（规模小·迟到低）" ? 1 : 0)).forEach((r) => {
    const rpx = Math.max(2.4, Math.min(10, 2.2 + Math.sqrt(r.orders) * 0.28));
    const t = `<b>${esc(r.seller_id.slice(0, 10))}…</b> · ${esc(r.seller_state || "?")}<br>${r.orders} 单 · GMV ${money(r.gmv)}<br>迟到率 ${pct(r.late_rate, 1)} · 平均评分 ${num(r.avg_review, 2)}<br>${esc(r.quadrant)}`;
    s += `<circle cx="${x(r.gmv)}" cy="${y(r.late_rate)}" r="${rpx}" fill="${colors[r.quadrant] || "#9fb1bb"}" fill-opacity=".78" stroke="#fffdf8" stroke-width="1" data-tip="${t}"/>`;
  });
  s += `</svg>`;
  $("#sellerScatter").innerHTML = s;
  $("#sellerLegend").innerHTML = Object.entries(colors).map(([k, v]) => `<span><i style="background:${v}"></i>${esc(k)}（${state.meta.seller.quadrants[k] || 0}）</span>`).join("");

  const regs = rows.filter((r) => r.quadrant === "重点治理（规模大·迟到高）").slice(0, 10);
  $("#sellerTable").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>卖家</th><th>州</th><th>订单</th><th>GMV</th><th>迟到率</th><th>评分</th></tr></thead><tbody>${regs.map((r) => `<tr><td>${esc(r.seller_id.slice(0, 12))}…</td><td>${esc(r.seller_state)}</td><td>${r.orders}</td><td>${money(r.gmv)}</td><td><b style="color:var(--orange)">${pct(r.late_rate, 1)}</b></td><td>${num(r.avg_review, 2)}</td></tr>`).join("")}</tbody></table></div>`;
  const regQ = "重点治理（规模大·迟到高）";
  $("#sellerNote").textContent = `高规模 × 高迟到：${state.meta.seller.quadrants[regQ] || 0} 家，占活跃卖家 GMV ${pct(state.meta.seller.quadrantGmvShare[regQ] || 0, 1)}；高规模 × 低迟到（标杆）${state.meta.seller.quadrants["标杆（规模大·迟到低）"] || 0} 家。气泡展示全部 ${state.sellers.activeCount} 家活跃卖家（≥20 单）。`;
}

/* ---------- users ---------- */
function renderUsers() {
  const u = state.users;
  const cohorts = u.cohorts || [];
  const maxOff = Math.max(...u.retention.map((r) => r.offset));
  const lookup = new Map(u.retention.map((r) => [`${r.cohort_month}|${r.offset}`, r]));
  const maxRet = Math.max(...u.retention.filter((r) => r.offset >= 1).map((r) => r.retention));
  let html = `<div class="table-scroll"><table class="heat-table"><thead><tr><th></th>${Array.from({ length: maxOff + 1 }, (_, i) => `<th>M${i}</th>`).join("")}</tr></thead><tbody>`;
  cohorts.forEach((c) => {
    html += `<tr><td class="rowhead">${c}</td>`;
    for (let off = 0; off <= maxOff; off++) {
      const cell = lookup.get(`${c}|${off}`);
      if (!cell) { html += `<td class="empty">·</td>`; continue; }
      const ratio = off === 0 ? 1 : Math.min(1, cell.retention / (maxRet || 1));
      const bg = off === 0 ? "rgba(20,58,86,.08)" : `rgba(226,100,46,${0.08 + ratio * 0.78})`;
      const color = off >= 1 && ratio > 0.55 ? "#fff" : "#263b46";
      html += `<td style="background:${bg};color:${color}" data-tip="<b>${c} 首购队列</b>（${cell.cohort_size} 人）<br>第 ${off} 月仍活跃：${cell.active_customers} 人<br>留存率 ${pct(cell.retention, 2)}">${off === 0 ? "100%" : pct(cell.retention, 1)}</td>`;
    }
    html += `</tr>`;
  });
  html += `</tbody></table></div>`;
  $("#cohortHeatmap").innerHTML = html;

  const segs = [...u.rfm].sort((a, b) => b.gmv - a.gmv);
  $("#rfmTable").innerHTML = `<div class="pills" style="margin:0 0 10px"><div class="pill"><div class="v">${pct(u.repeatRate, 2)}</div><div class="k">复购客户占比 · ${int(u.repeatCustomers)} 人</div></div><div class="pill"><div class="v">${int(u.customers)}</div><div class="k">唯一客户总数（RFM 覆盖 94,990 位有有效订单客户）</div></div></div><div class="table-scroll"><table class="table"><thead><tr><th>分层</th><th>客户</th><th>客户占比</th><th>GMV 占比</th><th>人均订单</th><th>人均 GMV</th></tr></thead><tbody>${segs.map((s) => `<tr><td><b>${esc(s.segment)}</b></td><td>${int(s.customers)}</td><td>${pct(s.share, 1)}</td><td>${pct(s.gmv_share, 1)}</td><td>${num(s.avg_orders, 2)}</td><td>${money(s.avg_gmv, 0)}</td></tr>`).join("")}</tbody></table></div>`;
}

/* ---------- delivery ---------- */
function renderDelivery() {
  const d = state.delivery;
  const desc = d.descriptive, reg = d.regression, ps = d.propensityStrata;
  const rows = [
    { name: "未调整描述差", v: desc.unadjusted_review_diff, lo: null, hi: null, color: "#9fb1bb" },
    { name: "OLS 调整（10 类控制）", v: reg.review_score.coef, lo: reg.review_score.ci_low, hi: reg.review_score.ci_high, color: "#e2642e", strong: true },
    { name: "倾向得分 10 层", v: ps.review_score.estimate, lo: ps.review_score.ci_low, hi: ps.review_score.ci_high, color: "#143a56" },
  ];
  const W = 600, H = 224, L = 170, R = 44, T = 24, B = 32;
  const lo = -1.82, hi = -1.52;
  const x = (v) => L + ((v - lo) / (hi - lo)) * (W - L - R);
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="迟到评分效应">`;
  for (let i = 0; i <= 5; i++) { const v = lo + ((hi - lo) * i) / 5; s += `<line x1="${x(v)}" x2="${x(v)}" y1="${T - 6}" y2="${H - B}" class="grid-line"/><text x="${x(v)}" y="${H - B + 16}" text-anchor="middle" class="axis-text">${v.toFixed(2)}</text>`; }
  rows.forEach((r, i) => {
    const yy = T + 26 + i * 48;
    s += `<text x="${L - 10}" y="${yy + 4}" text-anchor="end" font-size="12" font-weight="${r.strong ? 700 : 500}" fill="var(--ink)">${r.name}</text>`;
    if (r.lo != null) s += `<line x1="${x(r.lo)}" x2="${x(r.hi)}" y1="${yy}" y2="${yy}" stroke="${r.color}" stroke-width="4" stroke-linecap="round" opacity=".45"/>`;
    s += `<circle cx="${x(r.v)}" cy="${yy}" r="${r.strong ? 7 : 5.5}" fill="${r.color}" stroke="#fffdf8" stroke-width="1.6" data-tip="${r.name}<br>评分差 ${num(r.v, 2)} 分${r.lo != null ? `<br>95% CI [${num(r.lo, 2)}, ${num(r.hi, 2)}]` : ""}"/>`;
    s += `<text x="${x(r.v) - 12}" y="${yy - 12}" text-anchor="end" font-size="11.5" font-weight="700" fill="${r.color}">${num(r.v, 2)}</text>`;
  });
  s += `<text x="${(L + W - R) / 2}" y="${H - 4}" text-anchor="middle" class="axis-title">评分差（分，0 不在图内）</text></svg>`;
  $("#effectChart").innerHTML = s;
  $("#effectCards").innerHTML = `<div class="pill warn"><div class="v">${num(reg.review_score.coef, 2)} 分</div><div class="k">OLS 调整 · 95% CI [${num(reg.review_score.ci_low, 2)}, ${num(reg.review_score.ci_high, 2)}]</div></div><div class="pill"><div class="v">${num(ps.review_score.estimate, 2)} 分</div><div class="k">倾向分层复核 · 95% CI [${num(ps.review_score.ci_low, 2)}, ${num(ps.review_score.ci_high, 2)}]</div></div><div class="pill warn"><div class="v">+${num(reg.low_review.coef * 100, 1)}pp</div><div class="k">1–2 星概率（OLS，n=${int(reg.low_review.n)}）</div></div><div class="pill"><div class="v">+${num(ps.low_review.estimate * 100, 1)}pp</div><div class="k">1–2 星概率（倾向分层）</div></div>`;
  $("#deliveryNote").textContent = d.note;

  $("#deliveryProfile").innerHTML = `
    <div class="profile"><h4>准时订单 · ${pct(1 - desc.late_share, 1)}</h4><div class="v">${num(desc.on_time.avg_review, 2)}</div><div class="d">平均评分 · ${int(desc.on_time_n)} 单</div><div class="mini"><span>低分率</span><b>${pct(desc.on_time.low_review_rate, 1)}</b></div><div class="mini"><span>平均签收</span><b>${num(desc.on_time.avg_delivery_days, 1)} 天</b></div></div>
    <div class="profile late"><h4>迟到订单 · ${pct(desc.late_share, 1)}</h4><div class="v" style="color:#a23e11">${num(desc.late.avg_review, 2)}</div><div class="d">平均评分 · ${int(desc.late_n)} 单</div><div class="mini"><span>低分率</span><b>${pct(desc.late.low_review_rate, 1)}</b></div><div class="mini"><span>平均签收</span><b>${num(desc.late.avg_delivery_days, 1)} 天</b></div><div class="mini"><span>平均迟到</span><b>${num(desc.late.avg_late_days, 1)} 天</b></div></div>
    <div class="profile" style="grid-column:1/-1"><h4>一句话</h4><div class="d">迟到订单的评分平均低 ${num(desc.unadjusted_review_diff, 2)} 分，低分率高出 ${num(desc.unadjusted_low_review_diff * 100, 1)} 个百分点；控制 10 类因素后差距只缩小到 ${num(reg.review_score.coef, 2)} 分。</div></div>`;

  const cats = d.byCategory.slice(0, 12);
  const maxLate = Math.max(...cats.map((c) => c.late_rate));
  $("#catExperience").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>品类</th><th>订单</th><th>迟到率</th><th>评分</th><th>低分率</th></tr></thead><tbody>${cats.map((c) => `<tr><td>${esc(c.category.length > 24 ? c.category.slice(0, 23) + "…" : c.category)}</td><td>${int(c.orders)}</td><td><span class="mini-bar"><span style="width:${Math.max(4, (c.late_rate / maxLate) * 70)}px"></span></span> <b>${pct(c.late_rate, 1)}</b></td><td>${num(c.avg_review, 2)}</td><td>${pct(c.low_review_rate, 1)}</td></tr>`).join("")}</tbody></table></div><p class="small-note">按订单量 Top 12 品类；迷你条长度表示该行迟到率相对最高品类的比例。</p>`;
  const states = d.byState.slice(0, 12);
  $("#stateExperience").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>客户州</th><th>订单</th><th>迟到率</th><th>平均签收</th><th>评分</th></tr></thead><tbody>${states.map((x) => `<tr><td>${esc(x.customer_state)}</td><td>${int(x.orders)}</td><td><b>${pct(x.late_rate, 1)}</b></td><td>${num(x.avg_delivery_days, 1)} 天</td><td>${num(x.avg_review, 2)}</td></tr>`).join("")}</tbody></table></div><p class="small-note">按订单量 Top 12 客户州；迟到率高的州应结合距离、承运商与承诺时效进一步拆解。</p>`;
}

/* ---------- risk ---------- */
const FEAT_CN = { customer_state: "客户州", purchase_month_idx: "下单月份", estimated_days: "承诺时长", seller_hist_late_rate: "卖家历史迟到率", main_category: "品类", log_freight: "运费（log）", seller_hist_orders: "卖家历史单量", max_weight_g: "商品重量", main_seller_state: "卖家州", log_price: "价格（log）", freight_share: "运费占比", item_count: "件数", max_installments: "分期数", purchase_weekday: "下单星期", purchase_hour: "下单小时", photos_qty: "图片数", seller_count: "卖家数", same_state: "是否同州", primary_payment_type: "支付方式" };
function renderRisk() {
  const r = state.risk;
  const top10 = r.topk.find((t) => Math.abs(t.k - 0.10) < 1e-9), top20 = r.topk.find((t) => Math.abs(t.k - 0.20) < 1e-9);
  // model vs baseline
  const W = 520, H = 210, L = 48, R = 16, T = 22, B = 40;
  const groups = [{ n: "AUC", a: r.model.auc, b: r.baseline.auc, max: 0.8 }, { n: "PR-AUC", a: r.model.pr_auc, b: r.baseline.pr_auc, max: 0.16 }];
  let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="模型与基线对比">`;
  groups.forEach((g, gi) => {
    const cx = L + 130 + gi * 230;
    const y = (v) => H - B - (v / g.max) * (H - T - B);
    s += `<line x1="${cx}" x2="${cx + 170}" y1="${H - B}" y2="${H - B}" class="axis-line"/>`;
    s += `<rect x="${cx}" y="${y(g.a)}" width="52" height="${H - B - y(g.a)}" rx="4" fill="var(--orange)" data-tip="${g.n} · 模型 ${num(g.a, g.n === "AUC" ? 3 : 4)}"/>`;
    s += `<rect x="${cx + 68}" y="${y(g.b)}" width="52" height="${H - B - y(g.b)}" rx="4" fill="#aebbc1" data-tip="${g.n} · 基线 ${num(g.b, g.n === "AUC" ? 3 : 4)}"/>`;
    s += `<text x="${cx + 26}" y="${y(g.a) - 6}" text-anchor="middle" font-size="11" font-weight="700" fill="var(--orange)">${num(g.a, g.n === "AUC" ? 3 : 4)}</text><text x="${cx + 94}" y="${y(g.b) - 6}" text-anchor="middle" font-size="11" fill="var(--muted)">${num(g.b, g.n === "AUC" ? 3 : 4)}</text>`;
    s += `<text x="${cx + 60}" y="${H - 12}" text-anchor="middle" class="axis-title">${g.n}</text>`;
  });
  s += `</svg>`;
  $("#modelCompare").innerHTML = s + `<div class="legend"><span><i style="background:var(--orange)"></i>LightGBM 风险模型</span><span><i style="background:#aebbc1"></i>卖家历史迟到率基线</span></div>`;
  $("#riskCards").innerHTML = `<div class="pill"><div class="v">${num(r.model.auc, 3)}</div><div class="k">AUC · 测试集</div></div><div class="pill"><div class="v">${num(r.model.pr_auc, 3)}</div><div class="k">PR-AUC</div></div><div class="pill"><div class="v">${num(top10.lift, 2)}×</div><div class="k">top-10% lift</div></div><div class="pill warn"><div class="v">${pct(top20.capture_rate, 1)}</div><div class="k">top-20% 迟到捕获率</div></div>`;

  // top-k chart
  const W2 = 560, H2 = 210, L2 = 44, R2 = 16, T2 = 22, B2 = 36;
  const ks = r.topk, maxC = Math.max(...ks.map((x) => x.capture_rate));
  let sc = `<svg viewBox="0 0 ${W2} ${H2}" role="img" aria-label="top-K 捕获率">`;
  for (let i = 0; i <= 4; i++) { const v = (maxC * i) / 4, yy = H2 - B2 - (v / maxC) * (H2 - T2 - B2); sc += `<line x1="${L2}" x2="${W2 - R2}" y1="${yy}" y2="${yy}" class="grid-line"/><text x="${L2 - 7}" y="${yy + 3}" text-anchor="end" class="axis-text">${(v * 100).toFixed(0)}%</text>`; }
  ks.forEach((x, i) => {
    const bw = 62, gap = 22, xx = L2 + 34 + i * (bw + gap), hh = (x.capture_rate / maxC) * (H2 - T2 - B2);
    sc += `<rect x="${xx}" y="${H2 - B2 - hh}" width="${bw}" height="${hh}" rx="4" fill="${i === ks.length - 1 ? "var(--orange)" : "var(--navy-2)"}" data-tip="top-${(x.k * 100).toFixed(0)}%<br>排查 ${int(x.selected)} 单，捕获 ${int(x.late_captured)}/${int(x.total_late)} 迟到单<br>覆盖率 ${pct(x.capture_rate, 1)} · precision ${pct(x.precision, 1)} · lift ${num(x.lift, 2)}"/>`;
    sc += `<text x="${xx + bw / 2}" y="${H2 - B2 - hh - 6}" text-anchor="middle" font-size="11" font-weight="700" fill="var(--ink)">${pct(x.capture_rate, 1)}</text><text x="${xx + bw / 2}" y="${H2 - 14}" text-anchor="middle" class="axis-text">top-${(x.k * 100).toFixed(0)}% · lift ${num(x.lift, 2)}</text>`;
  });
  sc += `</svg>`;
  $("#topkChart").innerHTML = sc;
  $("#topkTable").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>排查比例</th><th>排查订单</th><th>捕获迟到</th><th>覆盖率</th><th>precision</th><th>lift</th></tr></thead><tbody>${ks.map((x) => `<tr><td><b>top-${(x.k * 100).toFixed(0)}%</b></td><td>${int(x.selected)}</td><td>${int(x.late_captured)} / ${int(x.total_late)}</td><td><b>${pct(x.capture_rate, 1)}</b></td><td>${pct(x.precision, 1)}</td><td>${num(x.lift, 2)}</td></tr>`).join("")}</tbody></table></div><p class="small-note">top-K 覆盖率 = 在预测风险最高的 K% 订单中发现的迟到单 / 测试集全部迟到单。AUC ${num(r.model.auc, 3)}，属于弱到中等排序能力。</p>`;

  // deciles
  const W3 = 520, H3 = 280, L3 = 46, R3 = 18, T3 = 20, B3 = 38;
  const dec = r.deciles, maxY = Math.max(...dec.map((x) => Math.max(x.actual_late_rate, x.mean_pred))) * 1.15;
  const bw3 = (W3 - L3 - R3) / dec.length;
  const yd = (v) => H3 - B3 - (v / maxY) * (H3 - T3 - B3);
  let sd = `<svg viewBox="0 0 ${W3} ${H3}" role="img" aria-label="风险十分位">`;
  for (let i = 0; i <= 4; i++) { const v = (maxY * i) / 4; sd += `<line x1="${L3}" x2="${W3 - R3}" y1="${yd(v)}" y2="${yd(v)}" class="grid-line"/><text x="${L3 - 7}" y="${yd(v) + 3}" text-anchor="end" class="axis-text">${(v * 100).toFixed(0)}%</text>`; }
  dec.forEach((x, i) => {
    const xx = L3 + i * bw3 + bw3 * 0.22, hh = H3 - B3 - yd(x.actual_late_rate);
    sd += `<rect x="${xx}" y="${yd(x.actual_late_rate)}" width="${bw3 * 0.56}" height="${hh}" rx="3" fill="${i === 0 ? "var(--orange)" : "var(--navy-2)"}" data-tip="第 ${x.risk_decile} 组（1 = 最高风险）<br>预测均值 ${pct(x.mean_pred, 1)} · 实际迟到率 ${pct(x.actual_late_rate, 1)}<br>${int(x.orders)} 单 · 迟到 ${int(x.late_orders)} 单"/>`;
    sd += `<text x="${xx + bw3 * 0.28}" y="${H3 - B3 + 16}" text-anchor="middle" class="axis-text">D${x.risk_decile}</text>`;
  });
  const linePts = dec.map((x, i) => `${L3 + i * bw3 + bw3 / 2},${yd(x.mean_pred)}`).join(" ");
  sd += `<polyline points="${linePts}" fill="none" stroke="var(--orange)" stroke-width="1.8" stroke-dasharray="4 4"/><text x="${W3 - R3}" y="${T3 + 2}" text-anchor="end" font-size="10.5" fill="var(--muted)">虚线 = 预测均值</text><line x1="${L3}" x2="${W3 - R3}" y1="${H3 - B3}" y2="${H3 - B3}" class="axis-line"/></svg>`;
  $("#decileChart").innerHTML = sd + `<p class="small-note">最高风险十分位实际迟到率 ${pct(dec[0].actual_late_rate, 1)}，最低十分位 ${pct(dec[dec.length - 1].actual_late_rate, 1)}：排序有区分度，但不是精确概率。</p>`;

  // importance
  const imp = r.importance.slice(0, 8);
  $("#importanceChart").innerHTML = `<div class="bar-list">${barRows(imp.map((x) => ({ label: FEAT_CN[x.feature] || x.feature, v: x.gain_share, text: pct(x.gain_share, 1), tip: `${x.feature}（${FEAT_CN[x.feature] || x.feature}）<br>gain share ${pct(x.gain_share, 1)}` })))}</div>`;

  // playbook
  const plays = [
    ["信号 01", "预测风险进入 top-10% 的订单", "发货前人工检查；若发现承诺时效不合理，主动通知买家新的预计时效并保留证据。", ["履约运营 / 客服", "迟到率 · 取消率 · 咨询量"]],
    ["信号 02", "卖家连续两周迟到率 ≥ P75 且订单 ≥ 20", "与卖家复盘备货、承运商与承诺时效；必要时下调承诺时效或调整搜索加权。", ["商家运营", "卖家迟到率 · 低分率 · GMV"]],
    ["信号 03", "某品类迟到率或低分率显著高于整体", "复核品类运费模板、包装与易损性，调整承诺时长并观察 4 周。", ["品类运营", "品类迟到率 · 评分 · 退款率"]],
    ["信号 04", "模型 AUC 或 top-20% 捕获率连续下滑", "检查特征漂移与数据质量；重新训练并更新阈值。", ["数据运营", "AUC · PR-AUC · 捕获率"]],
  ];
  $("#actionPlaybook").innerHTML = plays.map(([sig, title, body, [owner, metric]]) => `<div class="play"><div class="sig">${sig}</div><h4>${title}</h4><p>${body}</p><div class="meta"><span class="tag">${owner}</span><span class="tag">${metric}</span></div></div>`).join("");

  // watchlist
  const ws = r.watchlistSummary;
  $("#watchSub").textContent = `${ws.month} · ${int(ws.orders)} 单 · 迟到 ${int(ws.late_orders)} 单（${pct(ws.late_rate, 1)}）· top-100 捕获 ${int(ws.top100_late_captured)} 单（${pct(ws.top100_capture_rate, 1)}）`;
  $("#watchlist").innerHTML = `<div class="table-scroll"><table class="table"><thead><tr><th>订单</th><th>下单日</th><th>客户州</th><th>卖家州</th><th>品类</th><th>GMV</th><th>承诺</th><th>风险分</th><th>实际</th></tr></thead><tbody>${r.watchlist.slice(0, 20).map((w) => `<tr><td>${esc(w.order_id.slice(0, 10))}…</td><td>${w.purchase_date}</td><td>${esc(w.customer_state || "—")}</td><td>${esc(w.seller_state || "—")}</td><td>${esc((w.category || "—").slice(0, 22))}</td><td>${w.gmv == null ? "—" : money(w.gmv)}</td><td>${w.estimated_days == null ? "—" : num(w.estimated_days, 0) + " 天"}</td><td><b style="color:var(--orange)">${pct(w.risk, 1)}</b></td><td>${w.actual_late ? '<span class="tag hot">迟到</span>' : '<span class="tag">准时</span>'}</td></tr>`).join("")}</tbody></table></div>`;
}

/* ---------- method ---------- */
function renderMethod() {
  const m = state.meta, k = m.kpi;
  $("#methodContent").innerHTML = `
    <div class="method-grid">
      <div class="method-card"><h4>指标口径</h4><ul>
        <li><b>有效 GMV</b>：${esc(m.method.gmv)}</li>
        <li><b>迟到</b>：${esc(m.method.late)}</li>
        <li><b>评价</b>：${esc(m.method.review)}</li>
        <li><b>复购</b>：${esc(m.method.repeat)}</li>
        <li><b>卖家象限</b>：${esc(m.method.seller)}</li>
        <li><b>风险模型</b>：${esc(m.method.risk)}</li>
        <li><b>迟到与评价</b>：${esc(m.method.causal)}</li>
      </ul></div>
      <div class="method-card"><h4>数据质量与对账</h4><ul>
        <li>订单 ${int(k.orders)} 行，唯一 order_id；明细与订单主表的 GMV 求和逐分对账一致（R$ ${num(15843553.24, 2)}）。</li>
        <li>已签收订单 ${int(k.deliveredOrders)}；迟到率重算一致（${pct(k.lateRate)}）。</li>
        <li>已签收订单的评价覆盖率 ${pct(0.9933, 2)}；同一订单多条评价取最新一条（原始 99,224 条 → 98,673 个订单）。</li>
        <li>训练/测试按时间切分：训练 ${int(state.risk.split.train_rows)} 单（2018-04-01 前），测试 ${int(state.risk.split.test_rows)} 单（之后）。</li>
      </ul></div>
      <div class="method-card"><h4>数据来源与许可</h4>
        <p>Olist 巴西电商公开数据（Brazilian E-Commerce Public Dataset by Olist），2016-09 至 2018-10，约 9.9 万订单 / 11.3 万明细。本仓库通过 Hugging Face 镜像 <code>thxlxooo/olist-brazil-ecommerce-data</code> 固定 revision <code>${esc((state.revision || "df10f41e"))}</code> 获取。</p>
        <p style="margin-top:8px">许可：CC BY-NC-SA 4.0（上游条款）。仅作非商业研究/作品展示；原始 CSV 不入库，处理后的 Parquet 与聚合 JSON 用于复现。</p>
      </div>
      <div class="method-card"><h4>边界与诚实提示</h4><ul>
        <li>巴西市场、2016–2018 年、平台型卖家数据；不能直接外推到中国电商或当下市场。</li>
        <li>迟到效应是观察性关联：控制变量与倾向分层能缩小偏差，但无法消除未观测混杂。</li>
        <li>风险模型 AUC ≈ 0.64，只适合排序排查优先级，不能自动拒单/自动赔付。</li>
        <li>复购率天然很低（${pct(k.repeatRate)}）；队列与 RFM 用于描述少量复购客户，不做“高留存”夸大。</li>
        <li>没有 geolocation 距离字段；以客户州/卖家州固定效应与“是否同州”近似控制距离与区域差异。</li>
      </ul></div>
    </div>`;
}

async function init() {
  try {
    const files = ["meta", "monthly", "structure", "sellers", "users", "delivery", "risk"];
    const res = await Promise.all(files.map((f) => fetch(`data/${f}.json`).then((r) => { if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); })));
    const [meta, monthly, structure, sellers, users, delivery, risk] = res;
    Object.assign(state, { meta, monthly, structure, sellers, users, delivery, risk });
  } catch (err) {
    $("#workspace").innerHTML = `<div class="card"><h3>数据加载失败</h3><p class="small-note">请通过 HTTP 服务器打开页面。错误：${esc(err.message)}</p></div>`;
    return;
  }
  renderHero(); renderOverview(); renderStructure(); renderUsers(); renderDelivery(); renderRisk(); renderMethod();
  $$("[data-tab]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.tab)));
  $$("[data-goto]").forEach((b) => b.addEventListener("click", () => switchTab(b.dataset.goto)));
  const hash = location.hash.replace("#", "");
  if (TABS[hash] && hash !== "overview") switchTab(hash, false);
}
init();
