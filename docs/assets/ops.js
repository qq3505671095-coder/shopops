(() => {
  "use strict";

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const state = {
    meta: null,
    schema: [],
    rows: [],
    rowById: new Map(),
    sellers: null,
    sellerMap: new Map(),
    sellerSets: {},
    detailsCache: new Map(),
    detailsLoading: new Map(),
    reviewData: null,
    diagnostics: null,
    view: "queue",
    reviewTab: "health",
    selectedOrderId: null,
    selectedSellerId: null,
    currentDetail: null,
    showOutcome: false,
    triage: loadTriage(),
    page: 1,
    pageSize: 50,
    sellerPage: 1,
    sellerPageSize: 50,
    sellerQuery: "",
    sellerState: "all",
    sellerSort: "testOrders",
    filters: {
      month: "all",
      capacityPct: 20,
      state: "all",
      category: "all",
      seller: "all",
      query: "",
      status: "all",
    },
  };

  const TRIAGE_LABEL = {
    todo: "待核查",
    contacted: "已联系卖家",
    ignored: "无需处理",
  };

  const fmtInt = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Math.round(Number(value)).toLocaleString("en-US");
  };
  const fmtNum = (value, digits = 2) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toFixed(digits);
  };
  const fmtPct = (value, digits = 1) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return `${(Number(value) * 100).toFixed(digits)}%`;
  };
  const fmtMoney = (value, digits = 0) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return `R$ ${Number(value).toLocaleString("en-US", {
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    })}`;
  };
  const fmtScore = (value) => {
    if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
    return Number(value).toFixed(3);
  };
  const fmtDate = (value) => {
    if (!value) return "—";
    return String(value).slice(0, 10);
  };
  const fmtDateTime = (value) => {
    if (!value) return "—";
    return String(value).replace("T", " ").slice(0, 16);
  };
  const shortId = (value, length = 10) => {
    if (!value) return "—";
    return value.length > length ? `${value.slice(0, length)}…` : value;
  };
  const esc = (value) =>
    String(value ?? "").replace(/[&<>"']/g, (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[char]));

  function loadTriage() {
    try {
      const raw = localStorage.getItem("shopops.triage.v1");
      return raw ? JSON.parse(raw) : {};
    } catch (error) {
      return {};
    }
  }

  function saveTriage() {
    try {
      localStorage.setItem("shopops.triage.v1", JSON.stringify(state.triage));
    } catch (error) {
      // Local storage can be unavailable in private or file contexts.
    }
  }

  function getTriage(orderId) {
    return state.triage[orderId] || { status: "todo", note: "", updated: null };
  }

  function updateTriage(orderId, patch) {
    const current = getTriage(orderId);
    state.triage[orderId] = {
      ...current,
      ...patch,
      updated: new Date().toISOString(),
    };
    saveTriage();
  }

  async function fetchJson(path) {
    const response = await fetch(path, { cache: "no-store" });
    if (!response.ok) throw new Error(`${path}: ${response.status}`);
    return response.json();
  }

  function showToast(message) {
    const node = $("#toast");
    if (!node) return;
    node.textContent = message;
    node.classList.add("show");
    clearTimeout(showToast.timer);
    showToast.timer = setTimeout(() => node.classList.remove("show"), 2400);
  }

  function decodeRows(rawRows, meta) {
    return rawRows.map((row) => {
      const [
        id,
        month,
        purchaseDate,
        customerStateIndex,
        sellerStateIndex,
        sellerIndex,
        categoryIndex,
        gmv,
        estimatedDays,
        late,
        reviewScore,
        risk,
        itemCount,
        sellerCount,
      ] = row;
      return {
        id,
        month,
        purchaseDate,
        customerState: meta.states[customerStateIndex] ?? "—",
        sellerState: meta.states[sellerStateIndex] ?? "—",
        sellerIndex,
        sellerId: meta.sellerIds[sellerIndex] ?? "—",
        category: meta.categories[categoryIndex] ?? "—",
        gmv,
        estimatedDays,
        late,
        reviewScore,
        risk,
        itemCount,
        sellerCount,
      };
    });
  }

  function populateFilters() {
    const meta = state.meta;
    $("#filterMonth").innerHTML = [
      '<option value="all">全部 2018-04—2018-08</option>',
      ...meta.window.months.map((month) => `<option value="${esc(month)}">${esc(month)}</option>`),
    ].join("");
    $("#filterState").innerHTML = [
      '<option value="all">全部客户州</option>',
      ...meta.states.map((code) => `<option value="${esc(code)}">${esc(code)}</option>`),
    ].join("");
    $("#filterCategory").innerHTML = [
      '<option value="all">全部品类</option>',
      ...meta.categories.map((name) => `<option value="${esc(name)}">${esc(name)}</option>`),
    ].join("");
    $("#filterSeller").innerHTML = [
      '<option value="all">全部卖家</option>',
      ...meta.sellerIds.map((id) => `<option value="${esc(id)}">${esc(shortId(id, 14))}</option>`),
    ].join("");
  }

  function syncControls() {
    $("#filterMonth").value = state.filters.month;
    $("#filterState").value = state.filters.state;
    $("#filterCategory").value = state.filters.category;
    $("#filterSeller").value = state.filters.seller;
    $("#queueSearch").value = state.filters.query;
    $("#statusFilter").value = state.filters.status;
    $("#capacityPct").value = state.filters.capacityPct;
    $("#showOutcome").checked = state.showOutcome;
    $$("#capacityPresets button").forEach((button) => {
      button.classList.toggle("active", Number(button.dataset.capacity) === Number(state.filters.capacityPct));
    });
  }

  function resetFilters() {
    state.filters = {
      month: "all",
      capacityPct: 20,
      state: "all",
      category: "all",
      seller: "all",
      query: "",
      status: "all",
    };
    state.page = 1;
    syncControls();
    renderQueue();
  }

  function getFilteredPool() {
    const query = state.filters.query.trim().toLowerCase();
    const sellerSet = state.filters.seller !== "all" ? state.sellerSets[state.filters.seller] : null;
    return state.rows
      .filter((row) => {
        if (state.filters.month !== "all" && row.month !== state.filters.month) return false;
        if (state.filters.state !== "all" && row.customerState !== state.filters.state) return false;
        if (state.filters.category !== "all" && row.category !== state.filters.category) return false;
        if (state.filters.seller !== "all") {
          if (sellerSet) {
            if (!sellerSet.has(row.id)) return false;
          } else if (row.sellerId !== state.filters.seller) {
            return false;
          }
        }
        if (state.filters.status !== "all" && getTriage(row.id).status !== state.filters.status) return false;
        if (query) {
          const haystack = `${row.id} ${row.sellerId} ${row.category} ${row.customerState} ${row.sellerState}`.toLowerCase();
          if (!haystack.includes(query)) return false;
        }
        return true;
      })
      .sort((a, b) => Number(b.risk) - Number(a.risk) || a.id.localeCompare(b.id));
  }

  function queueMetrics(pool) {
    const capacityPct = Number(state.filters.capacityPct) || 20;
    const capacityN = pool.length ? Math.max(1, Math.round((pool.length * capacityPct) / 100)) : 0;
    const queue = pool.slice(0, capacityN);
    const totalLate = pool.reduce((total, row) => total + Number(row.late || 0), 0);
    const captured = queue.reduce((total, row) => total + Number(row.late || 0), 0);
    const precision = capacityN ? captured / capacityN : null;
    const lateRate = pool.length ? totalLate / pool.length : null;
    const lift = precision !== null && lateRate ? precision / lateRate : null;
    const threshold = queue.length ? Number(queue[queue.length - 1].risk) : null;
    return { capacityPct, capacityN, queue, totalLate, captured, precision, lateRate, lift, threshold };
  }

  function summaryItem(label, value, note) {
    return `<div class="summary-item"><span class="s-label">${esc(label)}</span><span class="s-value">${esc(value)}</span><span class="s-note">${esc(note)}</span></div>`;
  }

  function renderQueue() {
    if (!state.meta) return;
    const pool = getFilteredPool();
    const metrics = queueMetrics(pool);
    state.pool = pool;
    state.queue = metrics.queue;
    state.metrics = metrics;

    const capacityPct = metrics.capacityPct;
    $("#capacityHint").textContent = `${fmtInt(metrics.capacityN)} 单`;
    $$("#capacityPresets button").forEach((button) => {
      button.classList.toggle("active", Number(button.dataset.capacity) === Number(capacityPct));
    });

    const monthLabel = state.filters.month === "all" ? "2018-04—2018-08" : state.filters.month;
    $("#queueContext").textContent = `${monthLabel}，按排序分从高到低，点击订单查看时间线、商品与卖家`;
    $("#queueCount").textContent = `${fmtInt(metrics.queue.length)} 单`;

    $("#queueSummary").innerHTML = [
      summaryItem("当前窗口", fmtInt(pool.length), "筛选后的历史订单"),
      summaryItem("本次排查", fmtInt(metrics.capacityN), `人工容量 ${capacityPct}%`),
      summaryItem(
        "回放迟到捕获",
        `${fmtInt(metrics.captured)} / ${fmtInt(metrics.totalLate)}`,
        `${fmtPct(metrics.captured / Math.max(metrics.totalLate, 1))}，占窗口全部迟到`
      ),
      summaryItem(
        "回放精确率",
        fmtPct(metrics.precision),
        `Lift ${fmtNum(metrics.lift, 2)}，阈值 ${fmtScore(metrics.threshold)}`
      ),
    ].join("");

    renderHealthStrip(pool);
    renderQueueTable();
    renderPager("#queuePager", metrics.queue.length, state.page, state.pageSize, "queue");
  }

  function renderHealthStrip(pool) {
    const month = state.filters.month;
    const block =
      month === "all"
        ? state.meta.health.overall
        : state.meta.health.monthly.find((row) => row.month === month) || state.meta.health.overall;
    const aug = state.meta.health.monthly.find((row) => row.month === "2018-08");
    const isWarn =
      month === "all" ||
      (block.auc !== null && block.auc < 0.58) ||
      (block.top20Lift !== null && block.top20Lift < 1);
    let text;
    if (month === "all") {
      text = `全窗口 AUC <strong>${fmtNum(block.auc, 3)}</strong>，top-20% 捕获 <strong>${fmtPct(block.top20Capture)}</strong>。按月看，2018-08 AUC <strong>${fmtNum(aug.auc, 3)}</strong>、低于卖家基线 <strong>${fmtNum(aug.baselineAuc, 3)}</strong>，Lift <strong>${fmtNum(aug.top20Lift, 2)}</strong> 已低于随机。`;
    } else if (isWarn) {
      text = `${esc(month)}：AUC <strong>${fmtNum(block.auc, 3)}</strong>（基线 ${fmtNum(block.baselineAuc, 3)}），top-20% 捕获 <strong>${fmtPct(block.top20Capture)}</strong>，Lift <strong>${fmtNum(block.top20Lift, 2)}</strong>。这个月的队列不建议直接使用。`;
    } else {
      text = `${esc(month)}：AUC <strong>${fmtNum(block.auc, 3)}</strong>（基线 ${fmtNum(block.baselineAuc, 3)}），top-20% 捕获 <strong>${fmtPct(block.top20Capture)}</strong>，Lift <strong>${fmtNum(block.top20Lift, 2)}</strong>。`;
    }
    $("#healthStrip").className = `health-strip${isWarn ? " warn" : ""}`;
    $("#healthStrip").innerHTML = `<span>${text}</span><button type="button" data-open-review>查看月度健康</button>`;
  }

  function renderQueueTable() {
    const queue = state.queue || [];
    const table = $("#queueTable");
    const empty = $("#queueEmpty");
    table.hidden = queue.length === 0;
    empty.hidden = queue.length > 0;
    $$(".outcome-col").forEach((cell) => {
      cell.hidden = !state.showOutcome;
    });
    if (!queue.length) {
      $("#queueBody").innerHTML = "";
      return;
    }
    const maxPage = Math.max(1, Math.ceil(queue.length / state.pageSize));
    if (state.page > maxPage) state.page = maxPage;
    const start = (state.page - 1) * state.pageSize;
    const pageRows = queue.slice(start, start + state.pageSize);
    $("#queueBody").innerHTML = pageRows
      .map((row, index) => {
        const triage = getTriage(row.id);
        const selected = state.selectedOrderId === row.id;
        const outcome = state.showOutcome
          ? `<td class="outcome-col"><span class="tag ${row.late ? "late" : "ontime"}">${row.late ? "迟到" : "准时"}</span></td>`
          : "";
        return `<tr data-order-id="${esc(row.id)}" class="${selected ? "selected" : ""}">
          <td class="col-rank">${start + index + 1}</td>
          <td class="order-cell"><strong>${esc(shortId(row.id, 12))}</strong><small>${esc(fmtDate(row.purchaseDate))}</small></td>
          <td class="route">${esc(row.customerState)} → ${esc(row.sellerState)}</td>
          <td class="cat-cell" title="${esc(row.category)}">${esc(row.category)}</td>
          <td class="seller-cell">${esc(shortId(row.sellerId, 12))}</td>
          <td class="num">${esc(fmtMoney(row.gmv))}</td>
          <td class="num">${esc(fmtNum(row.estimatedDays, 0))}d</td>
          <td class="num score ${Number(row.risk) >= 0.4 ? "high" : ""}">${esc(fmtScore(row.risk))}</td>
          ${outcome}
          <td><span class="status-pill ${esc(triage.status)}">${esc(TRIAGE_LABEL[triage.status] || triage.status)}</span></td>
        </tr>`;
      })
      .join("");
  }

  function renderPager(selector, total, page, pageSize, key) {
    const node = $(selector);
    if (!node) return;
    const maxPage = Math.max(1, Math.ceil(total / pageSize));
    const safePage = Math.min(Math.max(1, page), maxPage);
    node.innerHTML = `<span class="page-info">${total ? `第 ${safePage} / ${maxPage} 页` : "无结果"}</span>
      <button type="button" data-page-action="prev" ${safePage <= 1 ? "disabled" : ""}>上一页</button>
      <button type="button" data-page-action="next" ${safePage >= maxPage ? "disabled" : ""}>下一页</button>`;
    node.dataset.pagerKey = key;
  }

  function openDrawer(selector) {
    const panel = $(selector);
    if (panel) panel.classList.add("open");
    $("#drawerBackdrop").hidden = false;
  }

  function closeDrawers() {
    $("#detailPanel").classList.remove("open");
    $("#sellerDetail").classList.remove("open");
    $("#filterRail").classList.remove("open");
    $("#drawerBackdrop").hidden = true;
  }

  async function loadDetails(dayKey) {
    if (state.detailsCache.has(dayKey)) return state.detailsCache.get(dayKey);
    if (!state.detailsLoading.has(dayKey)) {
      state.detailsLoading.set(
        dayKey,
        fetchJson(`data/workbench/details/${dayKey}.json`).then((data) => {
          state.detailsCache.set(dayKey, data);
          return data;
        })
      );
    }
    return state.detailsLoading.get(dayKey);
  }

  async function selectOrder(orderId) {
    state.selectedOrderId = orderId;
    renderQueue();
    const row = state.rowById.get(orderId);
    if (!row) return;
    if (window.matchMedia("(max-width: 1120px)").matches) openDrawer("#detailPanel");
    $("#detailEmpty").hidden = true;
    $("#detailContent").hidden = false;
    $("#detailContent").innerHTML = '<div class="detail-loading">加载订单详情…</div>';
    try {
      const dayKey = String(row.purchaseDate).slice(0, 10);
      const details = await loadDetails(dayKey);
      const detail = details[orderId];
      if (!detail) throw new Error("order detail missing");
      state.currentDetail = { row, detail };
      renderDetail(row, detail);
    } catch (error) {
      $("#detailContent").innerHTML = '<div class="detail-loading">订单详情加载失败，请稍后重试。</div>';
      console.error(error);
    }
  }

  function timelineStep(label, date, cls = "") {
    return `<li class="${cls}"><span class="dot"></span><div><span class="t-label">${esc(label)}</span><span class="t-date">${esc(fmtDateTime(date))}</span></div></li>`;
  }

  function riskDrivers(row, detail) {
    const stats = state.meta.driverStats;
    const drivers = [];
    if (detail.sellerHistLateRate !== null && detail.sellerHistLateRate !== undefined) {
      drivers.push(["卖家历史迟到率（下单时点）", fmtPct(detail.sellerHistLateRate)]);
    }
    const stateRate = stats.stateLateRate[row.customerState];
    if (stateRate !== undefined) drivers.push([`训练期客户州 ${row.customerState} 迟到率`, fmtPct(stateRate)]);
    const categoryRate = stats.categoryLateRate[row.category];
    if (categoryRate !== undefined) drivers.push([`训练期品类迟到率`, fmtPct(categoryRate)]);
    if (detail.estimatedDays !== null && detail.estimatedDays !== undefined) {
      drivers.push(["承诺时长", `${fmtNum(detail.estimatedDays, 0)} 天`]);
    }
    if (detail.freightShare !== null && detail.freightShare !== undefined && detail.freightShare >= 0.2) {
      drivers.push(["运费 / GMV", fmtPct(detail.freightShare)]);
    }
    return drivers;
  }

  function renderDetail(row, detail) {
    const triage = getTriage(row.id);
    const drivers = riskDrivers(row, detail);
    const items = detail.items || [];
    const itemsHtml = items.length
      ? `<table class="mini-table">
          <thead><tr><th>商品</th><th>卖家</th><th>价格</th><th class="num">小计</th></tr></thead>
          <tbody>${items
            .map(
              (item) => `<tr>
                <td><span class="id">${esc(shortId(item[0], 10))}</span><br><span class="note">${esc(item[2])}</span></td>
                <td><button class="seller-link" type="button" data-seller-id="${esc(item[1])}">${esc(shortId(item[1], 10))}</button></td>
                <td>${esc(fmtMoney(item[3], 2))}</td>
                <td class="num">${esc(fmtMoney(item[5], 2))}</td>
              </tr>`
            )
            .join("")}</tbody>
        </table>`
      : '<p class="note">没有商品明细。</p>';
    const seller = detail.seller || {};
    const outcomeClass = detail.actualLate ? "late" : "";
    $("#detailContent").innerHTML = `
      <div class="detail-header">
        <div class="detail-header-top">
          <div>
            <h2>订单详情</h2>
            <span class="order-id">${esc(row.id)}</span>
          </div>
          <button class="detail-close" type="button" data-close-detail aria-label="关闭订单详情">×</button>
        </div>
        <div class="detail-score-row">
          <div><div class="detail-score">${esc(fmtScore(row.risk))}</div><div class="detail-score-label">0–1 原始排序分，不是迟到概率</div></div>
          <span class="status-pill ${esc(triage.status)}">${esc(TRIAGE_LABEL[triage.status] || triage.status)}</span>
        </div>
      </div>

      <div class="detail-section">
        <h3>履约时间线</h3>
        <ol class="timeline">
          ${timelineStep("下单", detail.purchase, "done")}
          ${timelineStep("审核通过", detail.approved, detail.approved ? "done" : "")}
          ${timelineStep("承运商揽收", detail.carrier, detail.carrier ? "done" : "")}
          ${timelineStep("承诺送达", detail.estimated, "done")}
          ${timelineStep("实际签收", detail.delivered, detail.actualLate ? "late" : "done")}
        </ol>
      </div>

      <div class="detail-section">
        <h3>订单事实</h3>
        <div class="detail-grid">
          <dl class="detail-kv"><dt>路线</dt><dd>${esc(row.customerState)} → ${esc(row.sellerState)}</dd></dl>
          <dl class="detail-kv"><dt>品类</dt><dd>${esc(row.category)}</dd></dl>
          <dl class="detail-kv"><dt>GMV</dt><dd>${esc(fmtMoney(row.gmv, 2))}</dd></dl>
          <dl class="detail-kv"><dt>承诺 / 实际</dt><dd>${esc(fmtNum(detail.estimatedDays, 0))} 天 / ${esc(fmtNum(detail.deliveryDays, 1))} 天</dd></dl>
          <dl class="detail-kv"><dt>件数 / 卖家数</dt><dd>${esc(row.itemCount)} / ${esc(row.sellerCount)}</dd></dl>
          <dl class="detail-kv"><dt>评价</dt><dd>${detail.reviewScore === null ? "暂无" : `${esc(detail.reviewScore)} 星`}</dd></dl>
          <dl class="detail-kv"><dt>支付</dt><dd>${esc(detail.paymentType || "—")}，${esc(detail.installments || 1)} 期</dd></dl>
          <dl class="detail-kv"><dt>客户城市</dt><dd>${esc(detail.customerCity || "—")}</dd></dl>
        </div>
      </div>

      <div class="detail-section">
        <h3>排序特征提示（不是迟到原因）</h3>
        <div class="driver-list">
          ${drivers
            .map(
              ([label, value]) =>
                `<div class="driver"><span>${esc(label)}</span><strong>${esc(value)}</strong></div>`
            )
            .join("") || '<p class="note">没有可展示的特征提示。</p>'}
        </div>
      </div>

      <div class="detail-section">
        <h3>商品明细</h3>
        ${itemsHtml}
      </div>

      <div class="detail-section">
        <h3>主卖家</h3>
        <div class="detail-grid">
          <dl class="detail-kv"><dt>卖家 ID</dt><dd><button class="seller-link" type="button" data-seller-id="${esc(detail.sellerId)}">${esc(shortId(detail.sellerId, 16))}</button></dd></dl>
          <dl class="detail-kv"><dt>卖家州</dt><dd>${esc(detail.sellerState)}</dd></dl>
          <dl class="detail-kv"><dt>历史订单</dt><dd>${esc(fmtInt(seller.orders))}</dd></dl>
          <dl class="detail-kv"><dt>历史迟到率</dt><dd>${esc(fmtPct(seller.lateRate))}</dd></dl>
          <dl class="detail-kv"><dt>平均评分</dt><dd>${esc(fmtNum(seller.avgReview, 2))}</dd></dl>
          <dl class="detail-kv"><dt>分层</dt><dd>${esc(seller.quadrant || "未分层")}</dd></dl>
        </div>
        <button class="btn" type="button" data-seller-id="${esc(detail.sellerId)}" style="margin-top:10px">打开卖家档案</button>
      </div>

      <div class="detail-section">
        <h3>本地排查记录</h3>
        <div class="triage-buttons">
          ${["todo", "contacted", "ignored"]
            .map(
              (status) =>
                `<button type="button" data-triage-status="${status}" class="${triage.status === status ? "active" : ""}">${esc(TRIAGE_LABEL[status])}</button>`
            )
            .join("")}
        </div>
        <textarea class="triage-note" placeholder="记录核查结论、联系对象或下一步。只保存在当前浏览器。">${esc(triage.note || "")}</textarea>
        <div class="save-hint">本地保存，不写回 Olist，也不代表真实干预效果。</div>
      </div>

      <div class="detail-section">
        <h3>回放核对（不参与排序）</h3>
        <div class="outcome-box ${outcomeClass}">
          <strong>${detail.actualLate ? "实际迟到" : "实际准时"}</strong>
          <p>${detail.actualLate ? `晚于承诺 ${esc(fmtNum(detail.lateDays, 1))} 天。` : "未晚于承诺送达日期。"} 该结果只用于历史回放核对，运营时不可见。</p>
        </div>
      </div>`;
  }

  function bindDetailEvents() {
    $("#detailContent").addEventListener("click", (event) => {
      const statusButton = event.target.closest("[data-triage-status]");
      if (statusButton) {
        if (!state.selectedOrderId) return;
        updateTriage(state.selectedOrderId, { status: statusButton.dataset.triageStatus });
        if (state.currentDetail) renderDetail(state.currentDetail.row, state.currentDetail.detail);
        renderQueue();
        return;
      }
      const sellerButton = event.target.closest("[data-seller-id]");
      if (sellerButton) {
        openSeller(sellerButton.dataset.sellerId);
        return;
      }
      if (event.target.closest("[data-close-detail]")) closeDrawers();
    });
    $("#detailContent").addEventListener("input", (event) => {
      if (!event.target.matches(".triage-note") || !state.selectedOrderId) return;
      updateTriage(state.selectedOrderId, { note: event.target.value });
      const hint = $(".save-hint", $("#detailContent"));
      if (hint) hint.textContent = "已保存到当前浏览器，不写回 Olist";
    });
  }

  async function ensureSellers() {
    if (state.sellers) return;
    const data = await fetchJson("data/workbench-sellers.json");
    state.sellers = data.sellers;
    state.sellerMap = new Map(state.sellers.map((seller) => [seller.sellerId, seller]));
    state.sellerSets = {};
    for (const seller of state.sellers) {
      state.sellerSets[seller.sellerId] = new Set(seller.orderIds || []);
    }
    const states = Array.from(new Set(state.sellers.map((seller) => seller.sellerState).filter(Boolean))).sort();
    $("#sellerState").innerHTML = [
      '<option value="all">全部卖家州</option>',
      ...states.map((code) => `<option value="${esc(code)}">${esc(code)}</option>`),
    ].join("");
    $("#sellerState").value = state.sellerState;
  }

  function filteredSellers() {
    const query = state.sellerQuery.trim().toLowerCase();
    const sellers = (state.sellers || []).filter((seller) => {
      if (state.sellerState !== "all" && seller.sellerState !== state.sellerState) return false;
      if (!query) return true;
      const cats = (seller.categories || []).map((item) => item[0]).join(" ");
      return `${seller.sellerId} ${seller.sellerState} ${cats}`.toLowerCase().includes(query);
    });
    const key = state.sellerSort;
    return sellers.sort((a, b) => {
      const av = a[key];
      const bv = b[key];
      if (av === null || av === undefined) return 1;
      if (bv === null || bv === undefined) return -1;
      if (typeof av === "number" && typeof bv === "number") return bv - av || a.sellerId.localeCompare(b.sellerId);
      return String(av).localeCompare(String(bv));
    });
  }

  function renderSellers() {
    if (!state.sellers) return;
    const filtered = filteredSellers();
    const maxPage = Math.max(1, Math.ceil(filtered.length / state.sellerPageSize));
    if (state.sellerPage > maxPage) state.sellerPage = maxPage;
    const start = (state.sellerPage - 1) * state.sellerPageSize;
    const pageRows = filtered.slice(start, start + state.sellerPageSize);
    $("#sellerEmpty").hidden = filtered.length > 0;
    $("#sellerBody").innerHTML = pageRows
      .map((seller) => {
        const selected = state.selectedSellerId === seller.sellerId;
        const quadrantClass = String(seller.quadrant || "").includes("重点治理") ? "warn" : "neutral";
        return `<tr data-seller-row="${esc(seller.sellerId)}" class="${selected ? "selected" : ""}">
          <td title="${esc(seller.sellerId)}">${esc(shortId(seller.sellerId, 18))}</td>
          <td>${esc(seller.sellerState || "—")}</td>
          <td class="num">${esc(fmtInt(seller.testOrders))}</td>
          <td class="num">${esc(fmtPct(seller.testLateRate))}</td>
          <td class="num">${esc(fmtNum(seller.avgReview, 2))}</td>
          <td class="num">${esc(fmtInt(seller.orders))}</td>
          <td><span class="tag ${quadrantClass}">${esc(seller.quadrant || "未分层")}</span></td>
        </tr>`;
      })
      .join("");
    renderPager("#sellerPager", filtered.length, state.sellerPage, state.sellerPageSize, "seller");
  }

  function renderSellerDetail(sellerId) {
    const seller = state.sellerMap.get(sellerId);
    if (!seller) return;
    const overallLate = state.meta.overall.lateRate;
    const monthlyRows = seller.monthly || [];
    const categories = seller.categories || [];
    const maxCategoryGmv = Math.max(...categories.map((item) => Number(item[1] || 0)), 1);
    const sellerOrders = (seller.orderIds || [])
      .map((id) => state.rowById.get(id))
      .filter(Boolean)
      .sort((a, b) => Number(b.risk) - Number(a.risk));
    const topOrders = sellerOrders.slice(0, 10);
    $("#sellerDetail").innerHTML = `
      <div class="detail-header">
        <div class="detail-header-top">
          <div>
            <h2>${esc(seller.sellerId)}</h2>
            <span class="order-id">${esc(seller.sellerState || "—")}，${esc(seller.quadrant || "未分层")}</span>
          </div>
          <button class="detail-close" type="button" data-close-seller aria-label="关闭卖家档案">×</button>
        </div>
        <div class="detail-score-row">
          <div><div class="detail-score">${esc(fmtPct(seller.testLateRate))}</div><div class="detail-score-label">窗口迟到率，全窗口 ${esc(fmtPct(overallLate))}</div></div>
          <button class="btn" type="button" data-queue-seller="${esc(seller.sellerId)}">筛到排查台</button>
        </div>
      </div>
      <div class="detail-section">
        <h3>规模与履约</h3>
        <div class="seller-stat-grid">
          <div class="seller-stat"><span>窗口订单</span><strong>${esc(fmtInt(seller.testOrders))}</strong><small>卖家归属订单</small></div>
          <div class="seller-stat"><span>窗口 GMV</span><strong>${esc(fmtMoney(seller.testGmv))}</strong><small>卖家归属明细</small></div>
          <div class="seller-stat"><span>历史已签收</span><strong>${esc(fmtInt(seller.orders))}</strong><small>全部历史已签收订单</small></div>
          <div class="seller-stat"><span>历史 GMV</span><strong>${esc(fmtMoney(seller.gmv))}</strong><small>已签收明细归属</small></div>
          <div class="seller-stat"><span>平均评分</span><strong>${esc(fmtNum(seller.avgReview, 2))}</strong><small>历史已签收订单</small></div>
          <div class="seller-stat"><span>平均签收</span><strong>${esc(fmtNum(seller.avgDeliveryDays, 1))} 天</strong><small>历史已签收订单</small></div>
        </div>
      </div>
      <div class="detail-section">
        <h3>窗口内月度变化</h3>
        ${
          monthlyRows.length
            ? `<table class="mini-table"><thead><tr><th>月份</th><th class="num">订单</th><th class="num">迟到率</th><th class="num">平均排序分</th></tr></thead><tbody>${monthlyRows
                .map(
                  (row) =>
                    `<tr><td>${esc(row[0])}</td><td class="num">${esc(fmtInt(row[1]))}</td><td class="num">${esc(fmtPct(row[2]))}</td><td class="num">${esc(fmtScore(row[3]))}</td></tr>`
                )
                .join("")}</tbody></table>`
            : '<p class="note">窗口内没有订单。</p>'
        }
      </div>
      <div class="detail-section">
        <h3>主要品类</h3>
        ${
          categories.length
            ? `<div class="bar-list">${categories
                .map(
                  (item) =>
                    `<div class="bar-row"><span title="${esc(item[0])}">${esc(shortId(item[0], 16))}</span><div class="bar-track"><div class="bar-fill" style="width:${Math.max(2, (Number(item[1]) / maxCategoryGmv) * 100)}%"></div></div><span class="num">${esc(fmtMoney(item[1]))}</span></div>`
                )
                .join("")}</div>`
            : '<p class="note">没有品类数据。</p>'
        }
      </div>
      <div class="detail-section">
        <h3>该卖家的待查订单（按排序分）</h3>
        ${
          topOrders.length
            ? `<table class="mini-table"><thead><tr><th>订单</th><th class="num">排序分</th><th>排查</th><th></th></tr></thead><tbody>${topOrders
                .map((row) => {
                  const triage = getTriage(row.id);
                  return `<tr><td><span class="id">${esc(shortId(row.id, 12))}</span><br><span class="note">${esc(fmtDate(row.purchaseDate))}</span></td><td class="num">${esc(fmtScore(row.risk))}</td><td><span class="status-pill ${esc(triage.status)}">${esc(TRIAGE_LABEL[triage.status] || triage.status)}</span></td><td><button class="seller-link" type="button" data-focus-order="${esc(row.id)}">查看</button></td></tr>`;
                })
                .join("")}</tbody></table>`
            : '<p class="note">该卖家在时间外窗口内没有订单。</p>'
        }
        <p class="note" style="margin-top:9px">卖家档案按已签收订单明细归属统计；同一订单有多个卖家时会分别计入，因此卖家 GMV 不可直接相加为平台 GMV。</p>
      </div>`;
  }

  async function openSeller(sellerId) {
    await ensureSellers();
    state.selectedSellerId = sellerId;
    setView("sellers", false);
    renderSellers();
    renderSellerDetail(sellerId);
    if (window.matchMedia("(max-width: 1120px)").matches) openDrawer("#sellerDetail");
  }

  function focusOrder(orderId) {
    const row = state.rowById.get(orderId);
    if (!row) return;
    state.filters = {
      month: "all",
      capacityPct: 20,
      state: "all",
      category: "all",
      seller: "all",
      query: row.id,
      status: "all",
    };
    state.page = 1;
    syncControls();
    setView("queue", false);
    selectOrder(orderId);
  }

  function filterQueueBySeller(sellerId) {
    state.filters = {
      month: "all",
      capacityPct: 20,
      state: "all",
      category: "all",
      seller: sellerId,
      query: "",
      status: "all",
    };
    state.page = 1;
    syncControls();
    setView("queue", false);
    renderQueue();
  }

  async function ensureReviewData() {
    if (state.reviewData) return state.reviewData;
    const [meta, monthly, users, delivery, risk, diagnostics] = await Promise.all([
      fetchJson("data/meta.json"),
      fetchJson("data/monthly.json"),
      fetchJson("data/users.json"),
      fetchJson("data/delivery.json"),
      fetchJson("data/risk.json"),
      fetchJson("data/risk_diagnostics.json").catch(() => null),
    ]);
    state.diagnostics = diagnostics;
    state.reviewData = { meta, monthly, users, delivery, risk };
    return state.reviewData;
  }

  function lineChart(labels, series, options = {}) {
    const width = 760;
    const height = 230;
    const pad = { left: 44, right: 18, top: 18, bottom: 34 };
    const values = series.flatMap((item) => item.values).filter((value) => value !== null && value !== undefined);
    const min = options.min ?? Math.floor((Math.min(...values) - 0.04) * 10) / 10;
    const max = options.max ?? Math.ceil((Math.max(...values) + 0.04) * 10) / 10;
    const x = (index) => pad.left + (labels.length <= 1 ? 0 : (index / (labels.length - 1)) * (width - pad.left - pad.right));
    const y = (value) => pad.top + (1 - (value - min) / Math.max(max - min, 0.0001)) * (height - pad.top - pad.bottom);
    const grid = [];
    for (let i = 0; i <= 4; i += 1) {
      const value = min + ((max - min) * i) / 4;
      const yy = y(value);
      grid.push(`<line x1="${pad.left}" y1="${yy}" x2="${width - pad.right}" y2="${yy}" stroke="#e2e9ef" stroke-width="1"/>`);
      grid.push(`<text x="${pad.left - 7}" y="${yy + 3.5}" text-anchor="end" font-size="10" fill="#7a8996">${value.toFixed(1)}</text>`);
    }
    const xLabels = labels
      .map(
        (label, index) =>
          `<text x="${x(index)}" y="${height - 11}" text-anchor="middle" font-size="10" fill="#7a8996">${esc(label)}</text>`
      )
      .join("");
    const paths = series
      .map((item) => {
        const points = item.values
          .map((value, index) => (value === null || value === undefined ? null : `${x(index)},${y(value)}`))
          .filter(Boolean)
          .join(" ");
        const dots = item.values
          .map((value, index) =>
            value === null || value === undefined
              ? ""
              : `<circle cx="${x(index)}" cy="${y(value)}" r="3.4" fill="${item.color}" stroke="#fff" stroke-width="1.2"/>`
          )
          .join("");
        return `<polyline points="${points}" fill="none" stroke="${item.color}" stroke-width="${item.width || 2}" stroke-dasharray="${item.dash || ""}" stroke-linecap="round" stroke-linejoin="round"/>${dots}`;
      })
      .join("");
    return `<div class="chart-wrap"><svg viewBox="0 0 ${width} ${height}" role="img" aria-label="${esc(options.label || "趋势图")}">
      ${grid.join("")}
      ${xLabels}
      ${paths}
    </svg></div>`;
  }

  function renderReview() {
    if (!state.reviewData) return;
    const host = $("#reviewContent");
    if (state.reviewTab === "health") {
      const monthly = state.meta.health.monthly;
      const overall = state.meta.health.overall;
      const aug = monthly.find((row) => row.month === "2018-08");
      const labels = monthly.map((row) => row.month.slice(5));
      const chart = lineChart(
        labels,
        [
          { name: "模型 AUC", values: monthly.map((row) => row.auc), color: "#103d56", width: 2.2 },
          { name: "卖家历史基线", values: monthly.map((row) => row.baselineAuc), color: "#8d9ba6", width: 1.6, dash: "5 4" },
        ],
        { min: 0.4, max: 0.8, label: "按月模型 AUC 与卖家历史基线" }
      );
      const tableRows = monthly
        .map((row) => {
          const bad = row.auc !== null && row.baselineAuc !== null && row.auc < row.baselineAuc;
          return `<tr>
            <td>${esc(row.month)}</td>
            <td class="num">${esc(fmtInt(row.orders))}</td>
            <td class="num">${esc(fmtPct(row.lateRate))}</td>
            <td class="num ${bad ? "bad" : ""}">${esc(fmtNum(row.auc, 3))}</td>
            <td class="num">${esc(fmtNum(row.baselineAuc, 3))}</td>
            <td class="num">${esc(fmtNum(row.prAuc, 3))}</td>
            <td class="num">${esc(fmtPct(row.top20Capture))}</td>
            <td class="num">${esc(fmtPct(row.top20Precision))}</td>
            <td class="num">${esc(fmtNum(row.top20Lift, 2))}</td>
          </tr>`;
        })
        .join("");
      const diagHtml = renderDiagnosticsBlocks();
      host.innerHTML = `
        <div class="insight-line warn"><strong>全窗口 AUC ${esc(fmtNum(overall.auc, 3))} 掩盖了月份差异。</strong> 2018-08 AUC 为 ${esc(fmtNum(aug.auc, 3))}，低于卖家历史基线 ${esc(fmtNum(aug.baselineAuc, 3))}；top-20% 捕获 ${esc(fmtPct(aug.top20Capture))}，Lift ${esc(fmtNum(aug.top20Lift, 2))}。模型需要按月监控，不能把一次时间外验证当成长期有效。</div>
        <div class="section-block">
          <div class="section-block-head"><h2>按月排序能力</h2><p>实线为 LightGBM 排序分 AUC，虚线为只用卖家历史迟到率的基线。</p></div>
          <div class="section-block-body">${chart}<div class="note" style="margin-top:5px">AUC 0.5 等于随机排序；越高越好。</div></div>
        </div>
        <div class="section-block">
          <div class="section-block-head"><h2>容量—效果与月度拆分</h2><p>top-20% 为窗口内排序分最高的 20% 订单；捕获率是发现的迟到单占全部迟到单的比例。</p></div>
          <div class="section-block-body" style="overflow-x:auto">
            <table class="review-table">
              <thead><tr><th>月份</th><th class="num">订单</th><th class="num">迟到率</th><th class="num">AUC</th><th class="num">基线 AUC</th><th class="num">PR-AUC</th><th class="num">top-20% 捕获</th><th class="num">精确率</th><th class="num">Lift</th></tr></thead>
              <tbody>${tableRows}
                <tr class="overall-row"><td>全窗口</td><td class="num">${esc(fmtInt(overall.orders))}</td><td class="num">${esc(fmtPct(overall.lateRate))}</td><td class="num">${esc(fmtNum(overall.auc, 3))}</td><td class="num">${esc(fmtNum(overall.baselineAuc, 3))}</td><td class="num">${esc(fmtNum(overall.prAuc, 3))}</td><td class="num">${esc(fmtPct(overall.top20Capture))}</td><td class="num">${esc(fmtPct(overall.top20Precision))}</td><td class="num">${esc(fmtNum(overall.top20Lift, 2))}</td></tr>
              </tbody>
            </table>
          </div>
        </div>${diagHtml}`;
    } else if (state.reviewTab === "business") {
      const kpi = state.reviewData.meta.kpi;
      const reg = state.reviewData.delivery.regression;
      const complete = state.reviewData.monthly.filter((row) => Number(row.is_complete) === 1);
      const quadrants = state.meta.sellerQuadrants || {};
      const quadrantShares = state.meta.sellerQuadrantGmvShare || {};
      const sellerThresholds = state.meta.sellerThresholds || {};
      const monthRows = complete
        .slice(-12)
        .map(
          (row) =>
            `<tr><td>${esc(row.month)}</td><td class="num">${esc(fmtInt(row.orders))}</td><td class="num">${esc(fmtMoney(row.gmv))}</td><td class="num">${esc(fmtPct(row.late_rate))}</td><td class="num">${esc(fmtNum(row.avg_review, 2))}</td></tr>`
        )
        .join("");
      const quadrantRows = Object.keys(quadrants)
        .map(
          (key) =>
            `<tr><td>${esc(key)}</td><td class="num">${esc(fmtInt(quadrants[key]))}</td><td class="num">${esc(fmtPct(quadrantShares[key]))}</td></tr>`
        )
        .join("");
      host.innerHTML = `
        <div class="section-block">
          <div class="section-block-head"><h2>经营背景</h2><p>Olist 2016-09 至 2018-10 公开订单；这里只作履约排查的背景，不替代订单级判断。</p></div>
          <div class="section-block-body">
            <div class="metric-row">
              <div class="metric"><span>有效 GMV</span><strong>${esc(fmtMoney(kpi.gmv / 1e6, 2))}M</strong><small>R$，${esc(fmtInt(kpi.validOrders))} 笔有效订单</small></div>
              <div class="metric"><span>已签收 / 迟到率</span><strong>${esc(fmtPct(kpi.lateRate))}</strong><small>${esc(fmtInt(kpi.lateOrders))} / ${esc(fmtInt(kpi.deliveredOrders))} 已签收</small></div>
              <div class="metric"><span>平均评分</span><strong>${esc(fmtNum(kpi.avgReview, 2))}</strong><small>1–2 星率 ${esc(fmtPct(kpi.lowReviewRate))}</small></div>
              <div class="metric"><span>复购率</span><strong>${esc(fmtPct(kpi.repeatRate))}</strong><small>${esc(fmtInt(kpi.repeatCustomers))} 位复购客户</small></div>
            </div>
            <div class="insight-line" style="margin-top:13px">控制客户州、卖家州、同州、品类、价格、运费、承诺时长、件数、分期和月份后，迟到与评分 <strong>${esc(fmtNum(reg.review_score.coef, 2))} 分</strong>相关（95% CI [${esc(fmtNum(reg.review_score.ci_low, 2))}, ${esc(fmtNum(reg.review_score.ci_high, 2))}]），与 1–2 星概率 <strong>+${esc(fmtNum(reg.low_review.coef * 100, 1))}pp</strong>相关。这是条件关联，不是因果效应。</div>
          </div>
        </div>
        <div class="two-col">
          <div class="section-block">
            <div class="section-block-head"><h2>最近 12 个完整月</h2><p>GMV 与迟到率按月查看。</p></div>
            <div class="section-block-body" style="overflow-x:auto"><table class="review-table"><thead><tr><th>月份</th><th class="num">订单</th><th class="num">GMV</th><th class="num">迟到率</th><th class="num">评分</th></tr></thead><tbody>${monthRows}</tbody></table></div>
          </div>
          <div class="section-block">
            <div class="section-block-head"><h2>卖家分层（已签收明细归属）</h2><p>${esc(sellerThresholds.scope || "全部卖家；按已签收订单明细归属统计")}。活跃卖家：历史已签收卖家-订单对 ≥ ${esc(fmtInt(sellerThresholds.minOrders))}；规模与迟到率均取 P75。当前 ${esc(fmtInt(sellerThresholds.activeSellers))} 家活跃卖家。</p></div>
            <div class="section-block-body"><table class="review-table"><thead><tr><th>象限</th><th class="num">卖家数</th><th class="num">GMV 占比</th></tr></thead><tbody>${quadrantRows}</tbody></table><p class="note" style="margin-top:10px">同一订单有多个卖家时会分别计入；象限是排查线索，不是对卖家的因果判定。</p></div>
          </div>
        </div>`;
    } else {
      const users = state.reviewData.users;
      const rfmRows = users.rfm
        .map(
          (row) =>
            `<tr><td>${esc(row.segment)}</td><td class="num">${esc(fmtInt(row.customers))}</td><td class="num">${esc(fmtPct(row.share))}</td><td class="num">${esc(fmtNum(row.avg_orders, 2))}</td><td class="num">${esc(fmtMoney(row.avg_gmv))}</td><td class="num">${esc(fmtPct(row.gmv_share))}</td></tr>`
        )
        .join("");
      host.innerHTML = `
        <div class="insight-line">Olist 是低复购市场：复购客户 <strong>${esc(fmtInt(users.repeatCustomers))} / ${esc(fmtInt(users.customers))}</strong>（<strong>${esc(fmtPct(users.repeatRate))}</strong>）。队列留存和 RFM 用于识别少量复购与高客单新客，不适合包装成高留存或大规模会员运营。</div>
        <div class="section-block">
          <div class="section-block-head"><h2>RFM 分层</h2><p>R / F / M 各按五分位；绝大多数客户只购买一次，F 分集中在低分段。</p></div>
          <div class="section-block-body" style="overflow-x:auto"><table class="review-table"><thead><tr><th>分群</th><th class="num">客户</th><th class="num">占比</th><th class="num">平均订单</th><th class="num">平均 GMV</th><th class="num">GMV 占比</th></tr></thead><tbody>${rfmRows}</tbody></table></div>
        </div>
        <div class="section-block">
          <div class="section-block-head"><h2>首购月队列</h2><p>按首购月分组，观察后续月份的复购客户占比；单元格很小是数据事实，不是计算错误。</p></div>
          <div class="section-block-body"><p class="note">共 ${esc(fmtInt(users.cohorts.length))} 个首购月队列、${esc(fmtInt(users.retention.length))} 条队列-月份观测。由于复购率仅 ${esc(fmtPct(users.repeatRate))}，这里不展开热力图，避免把小样本波动当成经营结论。</p></div>
        </div>`;
    }
  }

  function renderMethod() {
    if (!state.reviewData) return;
    const meta = state.meta;
    const existing = state.reviewData.meta;
    const quality = existing.dataQuality || {};
    const dq = meta.dataQuality;
    $("#methodContent").innerHTML = `
      <div class="method-block">
        <h2>这个工具做什么</h2>
        <p>${esc(meta.purpose)}</p>
        <p>排查台把 2018-04 至 2018-08 的时间外订单按 0–1 原始排序分排成队列，人工容量决定截取前多少单；你可以切换时间、客户州、品类和卖家，查看订单时间线、商品明细和卖家历史，在浏览器本地记录排查状态并导出 CSV。</p>
      </div>
      <div class="method-block">
        <h2>排查口径</h2>
        <ul>
          <li><strong>人工容量</strong>：当前筛选窗口内实际能检查的订单比例；队列按排序分从高到低截取。</li>
          <li><strong>迟到</strong>：已签收订单的实际签收时间晚于承诺送达时间；迟到率分母是已签收且承诺时间完整的订单。</li>
          <li><strong>排序分</strong>：LightGBM 在下单时点给出的 0–1 未校准输出，只用于排序，不解释为个体迟到概率。</li>
          <li><strong>迟到捕获</strong>：队列中实际迟到的订单数 / 当前窗口全部迟到订单数。</li>
          <li><strong>精确率</strong>：队列中实际迟到的订单数 / 队列订单数；误报是人工成本的一部分。</li>
          <li><strong>本地排查状态</strong>：待核查 / 已联系卖家 / 无需处理，仅保存在当前浏览器，不写回 Olist。</li>
        </ul>
      </div>
      <div class="method-block">
        <h2>不做什么</h2>
        <ul>
          <li>不自动拒单、不自动赔付、不自动处罚卖家；排序只决定人工先看谁。</li>
          <li>不把总体 AUC 当成长期有效；2018-08 的 AUC 已降到 0.500，复盘页按月展示。</li>
          <li>不把迟到与评价的条件关联写成因果效应；公开历史数据没有随机干预。</li>
          <li>不伪造实时队列；当前页面是 Olist 历史回放，不是今日业务系统。</li>
        </ul>
      </div>
      <div class="method-block">
        <h2>数据质量与来源</h2>
        <table class="data-quality-table">
          <tbody>
            <tr><td>时间外队列订单</td><td>${esc(fmtInt(dq.queueRows))}</td></tr>
            <tr><td>队列内迟到订单</td><td>${esc(fmtInt(dq.queueLate))}（${esc(fmtPct(dq.queueLateRate))}）</td></tr>
            <tr><td>预测迟到标签与订单表一致</td><td>${dq.lateMatchesOrders ? "是" : "否"}</td></tr>
            <tr><td>时间外窗口内卖家 / 品类 / 州</td><td>${esc(fmtInt(dq.sellerCount))} / ${esc(fmtInt(dq.categoryCount))} / ${esc(fmtInt(dq.stateCount))}</td></tr>
            <tr><td>窗口内卖家-订单对 / 多卖家额外归属</td><td>${esc(fmtInt(dq.sellerOrderPairs))} / ${esc(fmtInt(dq.multiSellerOrderPairs))}</td></tr>
            <tr><td>订单详情分片数 / 最大分片</td><td>${esc(fmtInt(dq.detailFiles))} / ${esc(fmtNum(dq.detailMaxKb, 1))} KB</td></tr>
            <tr><td>全量订单 / 明细</td><td>${esc(fmtInt(quality.orders_rows))} / ${esc(fmtInt(quality.items_rows))}</td></tr>
            <tr><td>GMV 与明细重算一致</td><td>${quality.gmv_reconciles_items ? "是" : "否"}</td></tr>
            <tr><td>已签收订单评价覆盖率</td><td>${esc(fmtPct(quality.review_coverage_delivered))}</td></tr>
          </tbody>
        </table>
        <p class="note" style="margin-top:10px">数据：${esc(meta.source.upstream)}，经 Hugging Face 镜像固定 revision <code>${esc(meta.source.revision)}</code>。许可：${esc(meta.source.license)}；原始 CSV 不提交到仓库，仅作非商业研究与方法展示。</p>
      </div>
      <div class="method-block">
        <h2>复现</h2>
        <p><code>py -3 -m shopops all</code> 依次执行下载、构建、分析、SQL、报告与测试。工作台数据由 <code>shopops/workbench.py</code> 从已处理表重建，页面只读取静态 JSON；订单详情按购买日期分片，打开一笔订单只加载当天分片。</p>
      </div>`;
  }

  function setView(view, updateHash = true) {
    if (!["queue", "sellers", "review", "method"].includes(view)) return;
    state.view = view;
    $$(".nav-tab").forEach((button) => button.classList.toggle("active", button.dataset.view === view));
    $$(".view").forEach((panel) => {
      const active = panel.dataset.viewPanel === view;
      panel.hidden = !active;
      panel.classList.toggle("active", active);
    });
    if (updateHash) history.replaceState(null, "", `#${view}`);
    $("#detailPanel").classList.remove("open");
    $("#sellerDetail").classList.remove("open");
    $("#filterRail").classList.remove("open");
    $("#drawerBackdrop").hidden = true;
    if (view === "sellers") {
      ensureSellers().then(() => renderSellers()).catch((error) => {
        console.error(error);
        showToast("卖家数据加载失败");
      });
    } else if (view === "review") {
      ensureReviewData().then(() => renderReview()).catch((error) => {
        console.error(error);
        showToast("复盘数据加载失败");
      });
    } else if (view === "method") {
      ensureReviewData().then(() => renderMethod()).catch((error) => {
        console.error(error);
        showToast("方法数据加载失败");
      });
    } else if (view === "queue") {
      renderQueue();
    }
  }

  function renderDiagnosticsBlocks() {
    const diag = state.diagnostics;
    if (!diag) return "";
    const compRows = (diag.comparison || [])
      .map((c) => {
        const g = c.dual_gate || {};
        const gateTag = c.is_default
          ? '<span class="status-pill todo">现行默认</span>'
          : c.id === "baseline_seller_history"
            ? '<span class="status-pill todo">基线</span>'
            : g.passes
              ? '<span class="status-pill contacted">双门槛通过</span>'
              : '<span class="status-pill ignored">未过双门槛</span>';
        return `<tr>
          <td>${esc(c.label)}</td>
          <td class="num">${esc(fmtNum(c.overall.auc, 4))}</td>
          <td class="num">${esc(fmtPct(c.overall.top20_capture))}</td>
          <td class="num">${esc(fmtNum(c.overall.brier, 5))}</td>
          <td class="num">${esc(fmtNum(c.overall.log_loss, 5))}</td>
          <td class="num ${c.aug.auc < 0.52 ? "bad" : ""}">${esc(fmtNum(c.aug.auc, 4))}</td>
          <td class="num">${esc(fmtNum(c.aug.top20_lift, 2))}</td>
          <td>${gateTag}</td>
        </tr>`;
      })
      .join("");
    const driftRows = (diag.feature_drift_aug_vs_train || [])
      .map(
        (r) => `<tr>
          <td>${esc(r.label)} <span class="note">(${esc(r.feature)})</span></td>
          <td class="num">${esc(fmtNum(r.train_mean, 3))}</td>
          <td class="num">${esc(fmtNum(r.prev_window_mean, 3))}</td>
          <td class="num">${esc(fmtNum(r.aug_mean, 3))}</td>
          <td class="num ${Math.abs(r.smd_aug_vs_train || 0) >= 0.2 ? "bad" : ""}">${esc(fmtNum(r.smd_aug_vs_train, 3))}</td>
          <td class="num ${(r.psi_aug_vs_train || 0) >= 0.1 ? "bad" : ""}">${esc(fmtNum(r.psi_aug_vs_train, 4))}</td>
        </tr>`
      )
      .join("");
    const monthDriftRows = (diag.monthly_drift || [])
      .map(
        (m) => `<tr>
          <td>${esc(m.month)}</td>
          <td class="num">${esc(fmtPct(m.late_rate))}</td>
          <td class="num">${esc(fmtNum(m.mean_pred, 3))}</td>
          <td class="num ${m.pred_over_actual > 1.5 ? "bad" : ""}">${esc(fmtNum(m.pred_over_actual, 2))}×</td>
          <td class="num">${esc(fmtNum(m.mean_estimated_days, 1))} 天</td>
          <td class="num">${esc(fmtNum(m.mean_actual_days, 1))} 天</td>
          <td class="num">${esc(fmtPct(m.new_seller_share))}</td>
          <td class="num">${esc(fmtPct(m.same_state_share))}</td>
        </tr>`
      )
      .join("");
    return `
      <div class="section-block">
        <div class="section-block-head"><h2>滚动重训与校准对照（双门槛）</h2><p>${esc(diag.dual_gate_rule || "")}</p></div>
        <div class="section-block-body" style="overflow-x:auto">
          <div class="insight-line ${diag.switch_recommended ? "" : "warn"}" style="margin-bottom:10px">${diag.switch_recommended ? "存在候选方案同时满足双门槛；仍需新增 ADR 后再评估是否切换排查台默认排序分。" : "目前无候选方案同时满足双门槛，排查台继续保留现行默认排序分与未校准警告，以下结果仅供复盘对照。"}</div>
          <table class="review-table">
            <thead><tr><th>方案</th><th class="num">全窗口 AUC</th><th class="num">top-20% 捕获</th><th class="num">Brier</th><th class="num">Log loss</th><th class="num">2018-08 AUC</th><th class="num">2018-08 Lift</th><th>状态</th></tr></thead>
            <tbody>${compRows}</tbody>
          </table>
        </div>
      </div>
      <div class="two-col">
        <div class="section-block">
          <div class="section-block-head"><h2>月度预测与履约漂移</h2><p>对比预测均值与实际迟到率、承诺时长与实际签收时长。</p></div>
          <div class="section-block-body" style="overflow-x:auto">
            <table class="review-table">
              <thead><tr><th>月份</th><th class="num">迟到率</th><th class="num">预测均值</th><th class="num">高估倍数</th><th class="num">承诺</th><th class="num">实际</th><th class="num">新卖家</th><th class="num">同州</th></tr></thead>
              <tbody>${monthDriftRows}</tbody>
            </table>
          </div>
        </div>
        <div class="section-block">
          <div class="section-block-head"><h2>2018-08 vs 训练集特征偏移</h2><p>按 |SMD| 排序；PSI ≥ 0.1 通常提示分布明显变化。</p></div>
          <div class="section-block-body" style="overflow-x:auto">
            <table class="review-table">
              <thead><tr><th>特征</th><th class="num">训练集</th><th class="num">04–07</th><th class="num">08</th><th class="num">SMD</th><th class="num">PSI</th></tr></thead>
              <tbody>${driftRows}</tbody>
            </table>
          </div>
        </div>
      </div>`;
  }

  function downloadJson(filename, payload) {
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1200);
  }

  function exportTriageJson() {
    const entries = Object.entries(state.triage || {});
    downloadJson(`shopops-triage-${new Date().toISOString().slice(0, 10)}.json`, {
      schema: "shopops.triage.v1",
      exportedAt: new Date().toISOString(),
      window: state.meta?.window?.months || [],
      count: entries.length,
      items: state.triage || {},
    });
    showToast(`已导出 ${fmtInt(entries.length)} 条本地排查记录`);
  }

  function importTriageJson(file) {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      try {
        const parsed = JSON.parse(String(reader.result || "{}"));
        const map = parsed && typeof parsed.items === "object" && !Array.isArray(parsed.items) ? parsed.items : parsed;
        if (!map || typeof map !== "object" || Array.isArray(map)) throw new Error("JSON 结构不正确");
        let imported = 0;
        for (const [orderId, rec] of Object.entries(map)) {
          if (!state.rowById.has(orderId) || !rec || typeof rec !== "object") continue;
          const status = ["todo", "contacted", "ignored"].includes(rec.status) ? rec.status : "todo";
          const note = typeof rec.note === "string" ? rec.note.slice(0, 500) : "";
          const updated = typeof rec.updated === "string" ? rec.updated : new Date().toISOString();
          const cur = state.triage[orderId];
          if (!cur || !cur.updated || updated >= cur.updated) {
            state.triage[orderId] = { status, note, updated };
            imported += 1;
          }
        }
        saveTriage();
        renderQueue();
        if (state.selectedOrderId) selectOrder(state.selectedOrderId);
        showToast(`已合并导入 ${fmtInt(imported)} 条排查记录`);
      } catch (err) {
        showToast(`导入失败：${err.message}`);
      }
    };
    reader.readAsText(file, "utf-8");
  }

  function exportReviewSnapshot() {
    const counts = { todo: 0, contacted: 0, ignored: 0 };
    for (const row of state.rows) {
      const st = getTriage(row.id).status;
      counts[st] = (counts[st] || 0) + 1;
    }
    downloadJson(`shopops-review-snapshot-${new Date().toISOString().slice(0, 10)}.json`, {
      schema: "shopops.review_snapshot.v1",
      exportedAt: new Date().toISOString(),
      filters: { ...state.filters },
      triageSummary: counts,
      health: state.meta?.health || null,
      diagnosticsSummary: state.diagnostics
        ? {
            switchRecommended: state.diagnostics.switch_recommended,
            defaultKept: state.diagnostics.default_kept,
            rule: state.diagnostics.dual_gate_rule,
          }
        : null,
    });
    showToast("已导出复盘快照 JSON");
  }

  function exportCsv() {
    const queue = state.queue || [];
    if (!queue.length) {
      showToast("当前没有可导出的队列");
      return;
    }
    const header = [
      "rank",
      "order_id",
      "purchase_date",
      "customer_state",
      "seller_id",
      "seller_state",
      "category",
      "gmv",
      "estimated_days",
      "risk_score",
      ...(state.showOutcome ? ["actual_late"] : []),
      "triage_status",
      "triage_note",
    ];
    const lines = queue.map((row, index) => {
      const triage = getTriage(row.id);
      return [
        index + 1,
        row.id,
        row.purchaseDate,
        row.customerState,
        row.sellerId,
        row.sellerState,
        row.category,
        row.gmv,
        row.estimatedDays,
        row.risk,
        ...(state.showOutcome ? [row.late ? "late" : "on_time"] : []),
        triage.status,
        triage.note || "",
      ]
        .map((value) => `"${String(value ?? "").replace(/"/g, '""')}"`)
        .join(",");
    });
    const blob = new Blob([`\uFEFF${header.join(",")}\n${lines.join("\n")}\n`], {
      type: "text/csv;charset=utf-8",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `shopops-queue-${state.filters.month === "all" ? "2018-04_2018-08" : state.filters.month}.csv`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
    showToast(`已导出 ${fmtInt(queue.length)} 单`);
  }

  function debounce(fn, delay = 120) {
    let timer = null;
    return (...args) => {
      clearTimeout(timer);
      timer = setTimeout(() => fn(...args), delay);
    };
  }

  function bindEvents() {
    $$(".nav-tab").forEach((button) => button.addEventListener("click", () => setView(button.dataset.view)));
    $$("[data-view-link]").forEach((link) =>
      link.addEventListener("click", (event) => {
        event.preventDefault();
        setView(link.dataset.viewLink);
      })
    );
    $("#filterMonth").addEventListener("change", (event) => {
      state.filters.month = event.target.value;
      state.page = 1;
      renderQueue();
    });
    $("#filterState").addEventListener("change", (event) => {
      state.filters.state = event.target.value;
      state.page = 1;
      renderQueue();
    });
    $("#filterCategory").addEventListener("change", (event) => {
      state.filters.category = event.target.value;
      state.page = 1;
      renderQueue();
    });
    $("#filterSeller").addEventListener("change", async (event) => {
      state.filters.seller = event.target.value;
      state.page = 1;
      if (state.filters.seller !== "all") {
        try {
          await ensureSellers();
        } catch (error) {
          console.error(error);
        }
      }
      renderQueue();
    });
    $("#queueSearch").addEventListener(
      "input",
      debounce((event) => {
        state.filters.query = event.target.value;
        state.page = 1;
        renderQueue();
      })
    );
    $("#statusFilter").addEventListener("change", (event) => {
      state.filters.status = event.target.value;
      state.page = 1;
      renderQueue();
    });
    $("#capacityPresets").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-capacity]");
      if (!button) return;
      state.filters.capacityPct = Number(button.dataset.capacity);
      state.page = 1;
      syncControls();
      renderQueue();
    });
    $("#capacityPct").addEventListener("change", (event) => {
      const value = Math.min(50, Math.max(1, Number(event.target.value) || 20));
      state.filters.capacityPct = value;
      state.page = 1;
      syncControls();
      renderQueue();
    });
    $("#resetFilters").addEventListener("click", resetFilters);
    $("#exportCsv").addEventListener("click", exportCsv);
    $("#exportTriageJson")?.addEventListener("click", exportTriageJson);
    $("#importTriageJson")?.addEventListener("change", (event) => {
      importTriageJson(event.target.files?.[0]);
      event.target.value = "";
    });
    $("#exportReviewSnapshot")?.addEventListener("click", exportReviewSnapshot);
    $("#showOutcome").addEventListener("change", (event) => {
      state.showOutcome = event.target.checked;
      renderQueueTable();
    });
    $("#filterToggle").addEventListener("click", () => {
      const rail = $("#filterRail");
      rail.classList.toggle("open");
      $("#drawerBackdrop").hidden = !rail.classList.contains("open");
    });
    $("#drawerBackdrop").addEventListener("click", closeDrawers);
    $("#queueBody").addEventListener("click", (event) => {
      const row = event.target.closest("tr[data-order-id]");
      if (row) selectOrder(row.dataset.orderId);
    });
    $("#queuePager").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-page-action]");
      if (!button) return;
      if (button.dataset.pageAction === "prev") state.page = Math.max(1, state.page - 1);
      if (button.dataset.pageAction === "next") state.page += 1;
      renderQueueTable();
      renderPager("#queuePager", (state.queue || []).length, state.page, state.pageSize, "queue");
    });
    $("#healthStrip").addEventListener("click", (event) => {
      if (event.target.closest("[data-open-review]")) setView("review");
    });
    $("#sellerSearch").addEventListener(
      "input",
      debounce((event) => {
        state.sellerQuery = event.target.value;
        state.sellerPage = 1;
        renderSellers();
      })
    );
    $("#sellerState").addEventListener("change", (event) => {
      state.sellerState = event.target.value;
      state.sellerPage = 1;
      renderSellers();
    });
    $("#sellerSort").addEventListener("change", (event) => {
      state.sellerSort = event.target.value;
      state.sellerPage = 1;
      renderSellers();
    });
    $("#sellerBody").addEventListener("click", (event) => {
      const row = event.target.closest("tr[data-seller-row]");
      if (!row) return;
      state.selectedSellerId = row.dataset.sellerRow;
      renderSellers();
      renderSellerDetail(state.selectedSellerId);
      if (window.matchMedia("(max-width: 1120px)").matches) openDrawer("#sellerDetail");
    });
    $("#sellerPager").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-page-action]");
      if (!button) return;
      if (button.dataset.pageAction === "prev") state.sellerPage = Math.max(1, state.sellerPage - 1);
      if (button.dataset.pageAction === "next") state.sellerPage += 1;
      renderSellers();
    });
    $("#sellerDetail").addEventListener("click", (event) => {
      if (event.target.closest("[data-close-seller]")) {
        closeDrawers();
        return;
      }
      const focus = event.target.closest("[data-focus-order]");
      if (focus) {
        focusOrder(focus.dataset.focusOrder);
        return;
      }
      const queueSeller = event.target.closest("[data-queue-seller]");
      if (queueSeller) filterQueueBySeller(queueSeller.dataset.queueSeller);
    });
    $("#reviewTabs").addEventListener("click", (event) => {
      const button = event.target.closest("button[data-review]");
      if (!button) return;
      state.reviewTab = button.dataset.review;
      $$("#reviewTabs button").forEach((item) => item.classList.toggle("active", item === button));
      renderReview();
    });
    bindDetailEvents();
  }

  async function init() {
    bindEvents();
    try {
      const [meta, index] = await Promise.all([
        fetchJson("data/workbench-meta.json"),
        fetchJson("data/workbench-index.json"),
      ]);
      state.meta = meta;
      state.schema = index.schema;
      state.rows = decodeRows(index.rows, meta);
      state.rowById = new Map(state.rows.map((row) => [row.id, row]));
      populateFilters();
      syncControls();
      const hash = window.location.hash.replace("#", "");
      state.view = ["queue", "sellers", "review", "method"].includes(hash) ? hash : "queue";
      renderQueue();
      setView(state.view, false);
    } catch (error) {
      console.error(error);
      $("#queueContext").textContent = "数据加载失败，请刷新页面重试。";
      showToast("ShopOps 数据加载失败");
    }
  }

  init();
})();
