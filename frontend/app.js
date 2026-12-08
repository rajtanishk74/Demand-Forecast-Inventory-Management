/* Minimal single-page frontend for the demo. Every number on screen comes from the API. */
const API = "/api";
const $ = (s, el = document) => el.querySelector(s);
const view = $("#view");
const fmt = (n, d = 0) => (n === null || n === undefined || Number.isNaN(n)) ? "-" : Number(n).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d });
const money = n => "₹" + fmt(n, 2);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const badge = s => `<span class="badge ${esc(s)}">${esc(String(s).replace("_", " "))}</span>`;
let charts = [];
if (window.Chart) { Chart.defaults.animation = false; Chart.defaults.font.family = "Segoe UI, system-ui, sans-serif"; }

function toast(msg, kind = "") {
  const t = $("#toast"); t.textContent = msg; t.className = "toast " + kind; t.hidden = false;
  clearTimeout(t._h); t._h = setTimeout(() => (t.hidden = true), 4500);
}
async function api(path, opts = {}) {
  const isForm = opts.body instanceof FormData;
  const res = await fetch(API + path, { ...opts, headers: opts.body && !isForm ? { "Content-Type": "application/json" } : {},
    body: opts.body && !isForm ? JSON.stringify(opts.body) : opts.body });
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const d = data.detail;
    throw new Error(Array.isArray(d) ? d.map(e => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ") : (d || res.statusText));
  }
  return data;
}
function table(cols, rows, opts = {}) {
  if (!rows.length) return `<div class="empty">${opts.empty || "No records yet."}</div>`;
  const th = cols.map(c => `<th class="${c.num ? "num" : ""}">${c.label}</th>`).join("");
  const tr = rows.map(r => `<tr ${opts.rowAttr ? opts.rowAttr(r) : ""}>${cols.map(c => `<td class="${c.num ? "num" : ""}">${c.render ? c.render(r) : esc(r[c.key])}</td>`).join("")}</tr>`).join("");
  return `<div class="table-wrap"><table><thead><tr>${th}</tr></thead><tbody>${tr}</tbody></table></div>`;
}
function chart(id, cfg) { const c = new Chart($("#" + id), cfg); charts.push(c); return c; }
function destroyCharts() { charts.forEach(c => c.destroy()); charts = []; }
const C = { teal: "#0f766e", blue: "#2563eb", amber: "#d97706", red: "#b91c1c", grey: "#94a3b8", green: "#15803d" };
const baseOpts = { responsive: true, maintainAspectRatio: false, plugins: { legend: { position: "bottom" } }, scales: { y: { beginAtZero: true } } };
const productOptions = async (sel) => (await api("/products?page_size=200")).items.map(p => `<option value="${p.id}" ${sel == p.id ? "selected" : ""}>${esc(p.sku)} - ${esc(p.name)}</option>`).join("");

// ------------------------------------------------------------------ pages
const pages = {
  async dashboard() {
    const [s, trend, top, alerts, cat, act] = await Promise.all([api("/dashboard/summary"), api("/dashboard/sales-trend?granularity=daily&days=60"),
      api("/dashboard/top-products?days=30"), api("/dashboard/stock-alerts"), api("/dashboard/stock-by-category"), api("/dashboard/recent-activity")]);
    view.innerHTML = `
      <p class="muted small">Figures as of ${esc(s.as_of)} (last day of demo history). Inventory status: ${s.healthy_count} healthy, ${s.low_stock_count} low, ${s.stockout_count} stockout, ${s.excess_count} excess.</p>
      <div class="grid kpis">
        ${[["Active SKUs", fmt(s.active_products), ""], ["Units sold (last day)", fmt(s.today_units), money(s.today_revenue) + " revenue"],
           ["Revenue (7 days)", money(s.last7_revenue), "gross profit " + money(s.last7_gross_profit)], ["Inventory value", money(s.inventory_value), "at purchase cost"],
           ["Low stock / stockout", `${s.low_stock_count} / ${s.stockout_count}`, "products at risk"], ["Excess stock", fmt(s.excess_count), money(s.excess_stock_value) + " tied up"],
           ["Open purchase orders", fmt(s.open_purchase_orders), "awaiting receipt"]].map(([l, v, sub]) => `<div class="card kpi"><h3>${l}</h3><div class="value">${v}</div><div class="sub">${sub}</div></div>`).join("")}
      </div>
      <div class="grid three" style="margin-top:16px">
        <div class="card"><h3>Daily units and revenue, last 60 days</h3><div class="chart"><canvas id="c-trend"></canvas></div></div>
        <div class="card"><h3>Stock value by category</h3><div class="chart"><canvas id="c-cat"></canvas></div></div>
      </div>
      <div class="grid two" style="margin-top:16px">
        <div class="card"><h3>Top products by units, last 30 days</h3><div class="chart"><canvas id="c-top"></canvas></div></div>
        <div class="card"><h3>Stock alerts</h3>${table([{ label: "SKU", key: "sku" }, { label: "Product", key: "name" }, { label: "On hand", num: true, render: r => fmt(r.on_hand) },
          { label: "Days cover", num: true, render: r => fmt(r.days_of_cover, 1) }, { label: "Status", render: r => badge(r.status) }], alerts, { empty: "No alerts." })}</div>
      </div>
      <div class="card" style="margin-top:16px"><h3>Recent stock movements</h3>${table([{ label: "When", render: r => esc(r.created_at.replace("T", " ")) }, { label: "SKU", key: "sku" },
        { label: "Type", render: r => esc(r.movement_type.replace(/_/g, " ")) }, { label: "Qty", num: true, render: r => (r.quantity_change > 0 ? "+" : "") + fmt(r.quantity_change) }, { label: "Reference / reason", render: r => esc(r.reason || r.reference) }], act)}</div>`;
    chart("c-trend", { data: { labels: trend.map(t => t.period), datasets: [{ type: "bar", label: "Units", data: trend.map(t => t.units), backgroundColor: C.teal + "99", yAxisID: "y" },
      { type: "line", label: "Revenue", data: trend.map(t => t.revenue), borderColor: C.blue, pointRadius: 0, tension: .3, yAxisID: "y1" }] },
      options: { ...baseOpts, scales: { y: { beginAtZero: true }, y1: { position: "right", beginAtZero: true, grid: { drawOnChartArea: false } } } } });
    chart("c-cat", { type: "doughnut", data: { labels: cat.map(c => c.category), datasets: [{ data: cat.map(c => c.stock_value), backgroundColor: [C.teal, C.blue, C.amber, C.grey] }] }, options: { ...baseOpts, scales: {} } });
    chart("c-top", { type: "bar", data: { labels: top.map(t => t.name), datasets: [{ label: "Units", data: top.map(t => t.units), backgroundColor: C.blue }] }, options: { ...baseOpts, indexAxis: "y", plugins: { legend: { display: false } } } });
  },

  async products() {
    const state = { q: "", page: 1 };
    const [cats, sups] = await Promise.all([api("/categories"), api("/suppliers")]);
    const render = async () => {
      const data = await api(`/products?q=${encodeURIComponent(state.q)}&page=${state.page}&page_size=15`);
      $("#plist").innerHTML = table([{ label: "SKU", key: "sku" }, { label: "Name", render: r => esc(r.name) + (r.margin_warning ? ' <span class="badge low">price below cost</span>' : "") },
        { label: "Category", key: "category_name" }, { label: "Supplier", key: "supplier_name" }, { label: "Cost", num: true, render: r => money(r.purchase_cost) }, { label: "Price", num: true, render: r => money(r.selling_price) },
        { label: "Lead (d)", key: "lead_time_days", num: true }, { label: "On hand", num: true, render: r => fmt(r.on_hand) }, { label: "Incoming", num: true, render: r => fmt(r.incoming) },
        { label: "", render: r => `<button class="secondary small" data-deact="${r.id}">Deactivate</button>` }], data.items) +
        `<div class="pager"><button class="secondary" ${state.page <= 1 ? "disabled" : ""} id="prev">Prev</button><span>Page ${data.page} of ${Math.max(1, Math.ceil(data.total / data.page_size))} (${data.total} products)</span><button class="secondary" ${state.page * data.page_size >= data.total ? "disabled" : ""} id="next">Next</button></div>`;
      $("#prev").onclick = () => { state.page--; render(); }; $("#next").onclick = () => { state.page++; render(); };
      view.querySelectorAll("[data-deact]").forEach(b => b.onclick = async () => { if (!confirm("Deactivate this product? History is kept.")) return; try { await api(`/products/${b.dataset.deact}`, { method: "DELETE" }); toast("Product deactivated", "ok"); render(); } catch (e) { toast(e.message, "err"); } });
    };
    view.innerHTML = `<div class="grid three">
      <div class="card"><div class="toolbar"><label>Search<input id="q" placeholder="SKU or name"></label></div><div id="plist"></div></div>
      <div class="card"><h3>Add product</h3><form id="pform" class="form">
        <label>SKU<input name="sku" required></label><label>Name<input name="name" required></label>
        <label>Category<select name="category_id">${cats.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></label>
        <label>Supplier<select name="supplier_id"><option value="">-</option>${sups.map(s => `<option value="${s.id}">${esc(s.name)}</option>`).join("")}</select></label>
        <label>Unit<input name="unit" value="piece"></label><label>Pack size<input name="pack_size" type="number" min="1" value="1"></label>
        <label>Purchase cost<input name="purchase_cost" type="number" min="0" step="0.01" required></label><label>Selling price<input name="selling_price" type="number" min="0" step="0.01" required></label>
        <label>Lead time (days)<input name="lead_time_days" type="number" min="0" value="5"></label><label>Opening stock<input name="opening" type="number" min="0" value="0"></label>
        <div class="full"><button>Save product</button></div></form></div></div>`;
    $("#q").oninput = e => { state.q = e.target.value; state.page = 1; render(); };
    $("#pform").onsubmit = async e => {
      e.preventDefault(); const f = Object.fromEntries(new FormData(e.target));
      const body = { ...f, category_id: +f.category_id, supplier_id: f.supplier_id ? +f.supplier_id : null, pack_size: +f.pack_size, purchase_cost: +f.purchase_cost, selling_price: +f.selling_price, lead_time_days: +f.lead_time_days };
      delete body.opening;
      try { const p = await api("/products", { method: "POST", body });
        if (+f.opening > 0) await api("/inventory/adjustments", { method: "POST", body: { product_id: p.id, quantity_change: +f.opening, movement_type: "opening_balance", reason: "Opening stock on product creation" } });
        toast(`Product ${p.sku} created` + (p.margin_warning ? " (warning: selling price below cost)" : ""), "ok"); e.target.reset(); render(); } catch (err) { toast(err.message, "err"); }
    };
    render();
  },

  async suppliers() {
    const render = async () => { $("#slist").innerHTML = table([{ label: "Name", key: "name" }, { label: "Contact", key: "contact_person" }, { label: "Phone", key: "phone" }, { label: "Email", key: "email" }, { label: "Lead time (d)", key: "lead_time_days", num: true }, { label: "Active", render: r => r.is_active ? badge("ok") : badge("cancelled") }], await api("/suppliers")); };
    view.innerHTML = `<div class="grid three"><div class="card" id="slist"></div><div class="card"><h3>Add supplier</h3><form id="sform" class="form">
      <label>Name<input name="name" required></label><label>Contact person<input name="contact_person"></label><label>Phone<input name="phone"></label><label>Email<input name="email" type="email"></label>
      <label>Lead time (days)<input name="lead_time_days" type="number" min="0" value="5"></label><label class="full">Address<input name="address"></label><div class="full"><button>Save supplier</button></div></form></div></div>`;
    $("#sform").onsubmit = async e => { e.preventDefault(); const f = Object.fromEntries(new FormData(e.target)); f.lead_time_days = +f.lead_time_days; for (const k of ["contact_person", "phone", "email", "address"]) if (!f[k]) f[k] = null;
      try { await api("/suppliers", { method: "POST", body: f }); toast("Supplier saved", "ok"); e.target.reset(); render(); } catch (err) { toast(err.message, "err"); } };
    render();
  },

  async sales() {
    const opts = await productOptions();
    const line = () => `<div class="row"><select name="product_id">${opts}</select><input name="quantity" type="number" min="0.01" step="any" placeholder="Qty" required><input name="unit_price" type="number" min="0" step="0.01" placeholder="Price (default)"><input name="discount" type="number" min="0" step="0.01" placeholder="Discount" value="0"><button type="button" class="secondary rm">x</button></div>`;
    let page = 1;
    const render = async () => {
      const d = await api(`/sales?page=${page}&page_size=12`);
      $("#list").innerHTML = table([{ label: "Txn", key: "transaction_number" }, { label: "Date", render: r => esc(r.sold_at.replace("T", " ")) }, { label: "Source", key: "source" }, { label: "Lines", num: true, render: r => r.items.length },
        { label: "Items", render: r => r.items.slice(0, 3).map(i => `${esc(i.sku)} x${fmt(i.quantity)}`).join(", ") + (r.items.length > 3 ? ` +${r.items.length - 3} more` : "") }, { label: "Total", num: true, render: r => money(r.total_amount) }], d.items) +
        `<div class="pager"><button class="secondary" id="prev" ${page <= 1 ? "disabled" : ""}>Prev</button><span>${d.total} sales</span><button class="secondary" id="next" ${page * 12 >= d.total ? "disabled" : ""}>Next</button> <a class="link" href="/api/reports/sales.csv?days=90">Export last 90 days CSV</a></div>`;
      $("#prev").onclick = () => { page--; render(); }; $("#next").onclick = () => { page++; render(); };
    };
    view.innerHTML = `<div class="grid three"><div class="card" id="list"></div><div class="card"><h3>Record a sale</h3><form id="sform">
      <div class="lines" id="lines">${line()}</div><button type="button" class="secondary" id="add">+ line</button>
      <div class="form" style="margin-top:10px"><label>Customer reference<input name="customer_reference"></label><label>Date/time (optional)<input name="sold_at" type="datetime-local"></label></div>
      <p class="small muted">Totals are computed on the server. A sale that would make stock negative is rejected and nothing is written.</p><button>Commit sale</button></form></div></div>`;
    $("#add").onclick = () => $("#lines").insertAdjacentHTML("beforeend", line());
    $("#lines").onclick = e => { if (e.target.classList.contains("rm") && $("#lines").children.length > 1) e.target.parentElement.remove(); };
    $("#sform").onsubmit = async e => {
      e.preventDefault();
      const items = [...$("#lines").children].map(r => ({ product_id: +r.querySelector("[name=product_id]").value, quantity: +r.querySelector("[name=quantity]").value,
        unit_price: r.querySelector("[name=unit_price]").value === "" ? null : +r.querySelector("[name=unit_price]").value, discount: +r.querySelector("[name=discount]").value || 0 }));
      const body = { items, customer_reference: e.target.customer_reference.value || null, sold_at: e.target.sold_at.value || null };
      try { const s = await api("/sales", { method: "POST", body }); toast(`${s.transaction_number} committed, total ${money(s.total_amount)}`, "ok"); e.target.reset(); $("#lines").innerHTML = line(); page = 1; render(); } catch (err) { toast(err.message, "err"); }
    };
    render();
  },

  async purchases() {
    const [opts, sups] = await Promise.all([productOptions(), api("/suppliers")]);
    const line = () => `<div class="row"><select name="product_id">${opts}</select><input name="ordered_quantity" type="number" min="1" step="any" placeholder="Qty" required><input name="unit_cost" type="number" min="0" step="0.01" placeholder="Cost (default)"><span></span><button type="button" class="secondary rm">x</button></div>`;
    const render = async () => {
      const pos = await api("/purchase-orders");
      $("#list").innerHTML = pos.length ? pos.map(po => `<div class="card" style="margin-bottom:10px"><div style="display:flex;gap:10px;align-items:center;flex-wrap:wrap"><strong>${esc(po.purchase_number)}</strong> ${badge(po.status)} <span class="muted small">${esc(po.supplier_name)} | ordered ${esc(po.ordered_at.slice(0, 10))} | expected ${esc(po.expected_delivery_at || "-")}</span>
          <span style="flex:1"></span>${["ordered", "partially_received"].includes(po.status) ? `<button class="small" data-recv="${po.id}">Receive outstanding</button>` : ""}${po.status === "ordered" ? `<button class="secondary small" data-cancel="${po.id}">Cancel</button>` : ""}</div>
          ${table([{ label: "SKU", key: "sku" }, { label: "Product", key: "product_name" }, { label: "Ordered", key: "ordered_quantity", num: true }, { label: "Received", key: "received_quantity", num: true }, { label: "Outstanding", num: true, render: i => fmt(i.ordered_quantity - i.received_quantity) }, { label: "Unit cost", num: true, render: i => money(i.unit_cost) }], po.items)}</div>`).join("") : '<div class="empty">No purchase orders.</div>';
      view.querySelectorAll("[data-recv]").forEach(b => b.onclick = async () => {
        const po = pos.find(p => p.id == b.dataset.recv);
        const items = []; for (const i of po.items) { const out = i.ordered_quantity - i.received_quantity; if (out <= 0) continue; const q = prompt(`Receive how many of ${i.sku} (${out} outstanding)?`, out); if (q === null) return; if (+q > 0) items.push({ product_id: i.product_id, quantity: +q }); }
        if (!items.length) return; try { await api(`/purchase-orders/${po.id}/receive`, { method: "POST", body: { items } }); toast("Goods received, stock updated", "ok"); render(); } catch (err) { toast(err.message, "err"); } });
      view.querySelectorAll("[data-cancel]").forEach(b => b.onclick = async () => { if (!confirm("Cancel this order?")) return; try { await api(`/purchase-orders/${b.dataset.cancel}/cancel`, { method: "POST" }); render(); } catch (err) { toast(err.message, "err"); } });
    };
    view.innerHTML = `<div class="grid three"><div id="list"></div><div class="card"><h3>Create purchase order</h3><form id="pform">
      <div class="form"><label>Supplier<select name="supplier_id">${sups.map(s => `<option value="${s.id}">${esc(s.name)} (${s.lead_time_days} d)</option>`).join("")}</select></label><label>Expected delivery<input name="expected_delivery_at" type="date"></label></div>
      <div class="lines" id="lines" style="margin-top:10px">${line()}</div><button type="button" class="secondary" id="add">+ line</button>
      <p class="small muted">Stock increases only when goods are received, never when the order is created.</p><button>Create order</button></form></div></div>`;
    $("#add").onclick = () => $("#lines").insertAdjacentHTML("beforeend", line());
    $("#lines").onclick = e => { if (e.target.classList.contains("rm") && $("#lines").children.length > 1) e.target.parentElement.remove(); };
    $("#pform").onsubmit = async e => { e.preventDefault();
      const items = [...$("#lines").children].map(r => ({ product_id: +r.querySelector("[name=product_id]").value, ordered_quantity: +r.querySelector("[name=ordered_quantity]").value, unit_cost: r.querySelector("[name=unit_cost]").value === "" ? null : +r.querySelector("[name=unit_cost]").value }));
      try { const po = await api("/purchase-orders", { method: "POST", body: { supplier_id: +e.target.supplier_id.value, expected_delivery_at: e.target.expected_delivery_at.value || null, items } }); toast(`${po.purchase_number} created`, "ok"); e.target.reset(); $("#lines").innerHTML = line(); render(); } catch (err) { toast(err.message, "err"); } };
    render();
  },

  async inventory() {
    const opts = await productOptions();
    const render = async () => {
      const rows = await api("/inventory");
      $("#list").innerHTML = table([{ label: "SKU", key: "sku" }, { label: "Product", key: "name" }, { label: "Category", key: "category" }, { label: "On hand", num: true, render: r => fmt(r.on_hand) }, { label: "Incoming", num: true, render: r => fmt(r.incoming) },
        { label: "Avg daily demand", num: true, render: r => fmt(r.avg_daily_demand, 1) }, { label: "Days cover", num: true, render: r => fmt(r.days_of_cover, 1) }, { label: "Stock value", num: true, render: r => money(r.stock_value) }, { label: "Status", render: r => badge(r.status) }],
        rows, { rowAttr: r => `class="clickable" data-pid="${r.product_id}" title="Show ledger"` }) + `<p class="small"><a class="link" href="/api/reports/inventory.csv">Export inventory CSV</a></p>`;
      view.querySelectorAll("[data-pid]").forEach(tr => tr.onclick = async () => {
        const led = await api(`/inventory/${tr.dataset.pid}/ledger?limit=40`); const r = rows.find(x => x.product_id == tr.dataset.pid);
        $("#ledger").innerHTML = `<h3>Ledger: ${esc(r.sku)} ${esc(r.name)} (last 40 movements)</h3>` + table([{ label: "When", render: m => esc(m.created_at.replace("T", " ")) }, { label: "Type", render: m => esc(m.movement_type.replace(/_/g, " ")) }, { label: "Change", num: true, render: m => (m.quantity_change > 0 ? "+" : "") + fmt(m.quantity_change) }, { label: "Reference", render: m => esc(`${m.reference_type || ""} ${m.reference_id || ""}`) }, { label: "Reason", key: "reason" }, { label: "By", key: "created_by" }], led); });
    };
    view.innerHTML = `<div class="grid three"><div><div class="card" id="list"></div><div class="card" id="ledger" style="margin-top:16px"><h3>Ledger</h3><div class="empty">Click a product row to see its stock ledger.</div></div></div>
      <div class="card"><h3>Manual adjustment</h3><form id="aform" class="form"><label class="full">Product<select name="product_id">${opts}</select></label>
      <label>Type<select name="movement_type"><option value="adjustment">Adjustment (count correction)</option><option value="customer_return">Customer return</option><option value="supplier_return">Supplier return</option><option value="write_off">Damage / expiry write-off</option><option value="opening_balance">Opening balance</option></select></label>
      <label>Quantity change (+/-)<input name="quantity_change" type="number" step="any" required></label><label class="full">Reason (required)<textarea name="reason" rows="2" required minlength="3"></textarea></label><div class="full"><button>Post movement</button></div></form></div></div>`;
    $("#aform").onsubmit = async e => { e.preventDefault(); const f = Object.fromEntries(new FormData(e.target)); if (!confirm(`Post ${f.quantity_change} units as ${f.movement_type}?`)) return;
      try { await api("/inventory/adjustments", { method: "POST", body: { ...f, product_id: +f.product_id, quantity_change: +f.quantity_change } }); toast("Movement posted", "ok"); e.target.reset(); render(); } catch (err) { toast(err.message, "err"); } };
    render();
  },

  async forecast() {
    const opts = await productOptions(3);
    view.innerHTML = `<div class="card"><div class="toolbar"><label>Product<select id="pid">${opts}</select></label><label>Horizon<select id="h"><option value="7">7 days</option><option value="15" selected>15 days</option><option value="30">30 days</option></select></label><button id="go">Generate forecast</button></div>
      <div id="out"><div class="empty">Choose a product and horizon.</div></div></div><div class="card" style="margin-top:16px"><h3>Model comparison (chronological 28-day holdout, all products)</h3><div id="runs"></div></div>`;
    const runs = await api("/forecasts/model-runs");
    $("#runs").innerHTML = table([{ label: "Model", render: r => esc(r.model_name) + (r.is_selected ? ' <span class="badge ok">selected</span>' : "") }, { label: "Version", key: "model_version" }, { label: "Trained", render: r => esc(r.trained_at.replace("T", " ")) }, { label: "Train end", key: "training_data_end_date" },
      { label: "MAE", num: true, render: r => fmt(r.overall_metrics.mae, 2) }, { label: "RMSE", num: true, render: r => fmt(r.overall_metrics.rmse, 2) }, { label: "WAPE %", num: true, render: r => r.overall_metrics.wape === null ? "n/a" : fmt(r.overall_metrics.wape, 1) }, { label: "n", num: true, render: r => r.overall_metrics.n }], runs,
      { empty: "No model runs yet. Run: python scripts/train_models.py" });
    const run = async () => {
      $("#out").innerHTML = '<div class="empty">Generating...</div>'; destroyCharts();
      try {
        const f = await api("/forecasts/generate", { method: "POST", body: { product_id: +$("#pid").value, horizon: +$("#h").value } });
        const pm = f.validation_metrics && f.validation_metrics.product;
        $("#out").innerHTML = `${f.warning ? `<div class="warnbox">${esc(f.warning)}</div>` : ""}
          <div class="pill-row small"><span class="badge info">${esc(f.model_name)}</span><span>version ${esc(f.model_version)}</span><span>history ${f.history_days} days</span><span>training data to ${esc(f.training_data_end_date || "n/a")}</span><span>generated ${esc(f.generated_at.replace("T", " "))}</span>
          <span><strong>${fmt(f.total_predicted_units)}</strong> units over ${f.horizon} days</span></div>
          <div class="chart tall" style="margin-top:12px"><canvas id="c-fc"></canvas></div>
          <p class="small muted">${f.validation_metrics ? `Holdout metrics (${f.validation_metrics.holdout_days} days, never seen in training): all products MAE ${fmt(f.validation_metrics.overall.mae, 2)}, RMSE ${fmt(f.validation_metrics.overall.rmse, 2)}, WAPE ${f.validation_metrics.overall.wape === null ? "n/a" : fmt(f.validation_metrics.overall.wape, 1) + "%"}` : "No validation metrics for a baseline fallback."}
          ${pm ? ` | this product MAE ${fmt(pm.mae, 2)}, RMSE ${fmt(pm.rmse, 2)}, WAPE ${pm.wape === null ? "n/a" : fmt(pm.wape, 1) + "%"}` : ""}. Forecasts are estimates, not guarantees; no prediction intervals are shown because none are implemented.</p>
          ${table([{ label: "Date", key: "forecast_date" }, { label: "Predicted units", num: true, render: p => fmt(p.predicted_units, 1) }], f.points)}`;
        const labels = [...f.history.map(h => h.day), ...f.points.map(p => p.forecast_date)];
        chart("c-fc", { type: "line", data: { labels, datasets: [{ label: "Actual units (last 60 days)", data: [...f.history.map(h => h.units), ...f.points.map(() => null)], borderColor: C.blue, pointRadius: 1.5, tension: .2 },
          { label: "Forecast", data: [...f.history.map(() => null), ...f.points.map(p => p.predicted_units)], borderColor: C.amber, backgroundColor: C.amber + "33", borderDash: [6, 4], fill: true, pointRadius: 2, tension: .2 }] }, options: baseOpts });
      } catch (err) { $("#out").innerHTML = `<div class="empty error">${esc(err.message)}</div>`; }
    };
    $("#go").onclick = run; run();
  },

  async recommendations() {
    const rows = await api("/inventory/recommendations");
    const actionable = rows.filter(r => r.status !== "ok");
    view.innerHTML = `<p class="muted small">Recommendations only: nothing is ordered automatically. Inventory position = on hand + incoming. Sorted by priority, then order value. <a class="link" href="/api/reports/recommendations.csv">Export CSV</a></p>
      <div class="grid kpis"><div class="card kpi"><h3>Products needing action</h3><div class="value">${actionable.length}</div><div class="sub">of ${rows.length} active</div></div><div class="card kpi"><h3>Stockouts</h3><div class="value">${rows.filter(r => r.status === "stockout").length}</div></div>
      <div class="card kpi"><h3>Suggested order value</h3><div class="value">${money(actionable.reduce((a, r) => a + r.order_value, 0))}</div><div class="sub">at purchase cost</div></div></div>
      <div class="card" style="margin-top:16px">${table([{ label: "#", key: "priority", num: true }, { label: "SKU", key: "sku" }, { label: "Product", key: "name" }, { label: "Supplier", key: "supplier" }, { label: "Status", render: r => badge(r.status) }, { label: "On hand", num: true, render: r => fmt(r.on_hand) }, { label: "Incoming", num: true, render: r => fmt(r.incoming) },
        { label: "Avg/day", num: true, render: r => fmt(r.avg_daily_demand, 1) }, { label: "Lead demand", num: true, render: r => fmt(r.forecast_demand_lead_time) }, { label: "Safety stock", num: true, render: r => fmt(r.safety_stock) }, { label: "ROP", num: true, render: r => fmt(r.reorder_point) }, { label: "EOQ", num: true, render: r => fmt(r.eoq) },
        { label: "Suggested qty", num: true, render: r => `<strong>${fmt(r.suggested_order_quantity)}</strong>` }, { label: "Value", num: true, render: r => money(r.order_value) },
        { label: "Why", render: r => `<details><summary>explain</summary><div class="expl">${["safety_stock_formula", "reorder_point_formula", "target_stock_formula", "order_quantity_formula", "eoq_formula"].map(k => esc(r.explanation[k])).join("\n")}\nDemand source: ${esc(r.forecast_source)} | window ${r.explanation.avg_daily_demand}/day avg, sd ${r.explanation.demand_std}\nAssumptions: ${esc(r.explanation.assumptions.join("; "))}</div></details>` }], rows)}</div>`;
  },

  async analytics() {
    const [prod, cat, weekly, inv] = await Promise.all([api("/analytics/profit?level=product&days=90"), api("/analytics/profit?level=category&days=90"), api("/dashboard/sales-trend?granularity=weekly"), api("/inventory")]);
    view.innerHTML = `<div class="grid two"><div class="card"><h3>Weekly revenue and gross profit</h3><div class="chart"><canvas id="c-w"></canvas></div></div><div class="card"><h3>Gross profit by category, last 90 days</h3><div class="chart"><canvas id="c-c"></canvas></div></div></div>
      <div class="card" style="margin-top:16px"><h3>Product profitability, last 90 days (gross profit = revenue - COGS at recorded purchase cost; operating expenses are not included)</h3>
      ${table([{ label: "SKU", key: "sku" }, { label: "Product", key: "name" }, { label: "Category", key: "category" }, { label: "Units", num: true, render: r => fmt(r.units) }, { label: "Revenue", num: true, render: r => money(r.revenue) }, { label: "COGS", num: true, render: r => money(r.cogs) }, { label: "Gross profit", num: true, render: r => money(r.gross_profit) }, { label: "Margin %", num: true, render: r => fmt(r.gross_margin_pct, 1) }], prod)}</div>
      <div class="card" style="margin-top:16px"><h3>Slow-moving and excess stock</h3>${table([{ label: "SKU", key: "sku" }, { label: "Product", key: "name" }, { label: "On hand", num: true, render: r => fmt(r.on_hand) }, { label: "Days of cover", num: true, render: r => fmt(r.days_of_cover, 1) }, { label: "Stock value", num: true, render: r => money(r.stock_value) }, { label: "Status", render: r => badge(r.status) }], inv.filter(r => r.status === "excess" || (r.days_of_cover || 0) > 45).sort((a, b) => b.stock_value - a.stock_value), { empty: "No excess stock." })}</div>`;
    chart("c-w", { type: "line", data: { labels: weekly.map(w => w.period), datasets: [{ label: "Revenue", data: weekly.map(w => w.revenue), borderColor: C.blue, pointRadius: 0, tension: .3 }, { label: "Gross profit", data: weekly.map(w => w.gross_profit), borderColor: C.green, pointRadius: 0, tension: .3 }] }, options: baseOpts });
    chart("c-c", { type: "bar", data: { labels: cat.map(c => c.category), datasets: [{ label: "Revenue", data: cat.map(c => c.revenue), backgroundColor: C.grey }, { label: "Gross profit", data: cat.map(c => c.gross_profit), backgroundColor: C.teal }] }, options: baseOpts });
  },

  async import() {
    view.innerHTML = `<div class="grid two"><div class="card"><h3>Import historical sales (CSV)</h3><p class="small">Columns: <code>date</code> (YYYY-MM-DD), <code>sku</code>, <code>quantity</code>, optional <code>unit_price</code>, <code>promotion</code>, <code>store</code>. <a class="link" href="/api/imports/sales/template">Download template</a>.
      Duplicate rule: the same date + SKU may appear only once, in the file or in earlier imports. Invalid rows are listed, never silently dropped. Historical rows do not enforce the stock check.</p>
      <div class="dropzone"><input type="file" id="file" accept=".csv"></div><div class="toolbar" style="margin-top:10px"><button id="preview" class="secondary">Preview</button><button id="commit" disabled>Commit import</button></div></div>
      <div class="card" id="result"><h3>Result</h3><div class="empty">Upload a file and preview it.</div></div></div>`;
    const send = async (path) => { const f = $("#file").files[0]; if (!f) { toast("Choose a CSV file first", "err"); throw new Error("no file"); } const fd = new FormData(); fd.append("file", f); return api(path, { method: "POST", body: fd }); };
    $("#preview").onclick = async () => { try { const r = await send("/imports/sales/preview"); $("#commit").disabled = r.valid_rows === 0;
      $("#result").innerHTML = `<h3>Preview: ${r.valid_rows} valid rows, ${r.error_rows} rows with errors</h3>${r.errors.length ? `<h4 class="error">Errors</h4>` + table([{ label: "Row", key: "row", num: true }, { label: "Error", key: "error" }], r.errors) : ""}<h4>First valid rows</h4>${table([{ label: "Row", key: "row", num: true }, { label: "Date", key: "date" }, { label: "SKU", key: "sku" }, { label: "Qty", key: "quantity", num: true }, { label: "Price", num: true, render: x => money(x.unit_price) }], r.preview)}`; } catch (err) { if (err.message !== "no file") toast(err.message, "err"); } };
    $("#commit").onclick = async () => { if (!confirm("Commit the valid rows as historical sales?")) return; try { const r = await send("/imports/sales/commit"); toast(`Imported ${r.imported_rows} rows into ${r.sales_created} sales; ${r.error_rows} rows skipped`, "ok"); $("#commit").disabled = true; } catch (err) { if (err.message !== "no file") toast(err.message, "err"); } };
  },

  async settings() {
    const s = await api("/settings");
    view.innerHTML = `<div class="card" style="max-width:720px"><h3>Planning parameters (used by every recommendation)</h3><form id="f" class="form">
      <label>Cycle service level (0.5-0.999)<input name="service_level" type="number" step="0.001" min="0.5" max="0.999" value="${s.service_level}"></label>
      <label>Ordering cost per order<input name="ordering_cost" type="number" step="0.01" min="0" value="${s.ordering_cost}"></label>
      <label>Annual holding cost rate (fraction of cost)<input name="holding_cost_rate" type="number" step="0.01" min="0.01" max="2" value="${s.holding_cost_rate}"></label>
      <label>Review period (days)<input name="review_period_days" type="number" min="1" max="90" value="${s.review_period_days}"></label>
      <label>Demand window (days)<input name="demand_window_days" type="number" min="7" max="365" value="${s.demand_window_days}"></label>
      <label>Excess cover threshold (days)<input name="excess_cover_days" type="number" min="7" max="365" value="${s.excess_cover_days}"></label>
      <div class="full"><button>Save</button></div></form>
      <p class="small muted">No service level is universally correct; 0.95 maps to z = 1.645. EOQ and safety stock assume stable demand and fixed lead time.</p></div>`;
    $("#f").onsubmit = async e => { e.preventDefault(); const f = Object.fromEntries(new FormData(e.target)); for (const k in f) f[k] = +f[k]; try { await api("/settings", { method: "PUT", body: f }); toast("Settings saved", "ok"); } catch (err) { toast(err.message, "err"); } };
  },
};

// ------------------------------------------------------------------ router
const titles = { dashboard: "Dashboard", products: "Products", suppliers: "Suppliers", sales: "Sales", purchases: "Purchase Orders", inventory: "Inventory", forecast: "Demand Forecast", recommendations: "Reorder Recommendations", analytics: "Analytics & Reports", import: "Data Import", settings: "Settings" };
async function route() {
  const page = (location.hash || "#dashboard").slice(1);
  if (!pages[page]) { location.hash = "#dashboard"; return; }
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("active", a.dataset.page === page));
  $("#page-title").textContent = titles[page];
  destroyCharts(); view.innerHTML = '<div class="empty">Loading...</div>';
  try { await pages[page](); } catch (err) { view.innerHTML = `<div class="empty error">Could not load this page: ${esc(err.message)}</div>`; }
}
window.addEventListener("hashchange", route);
route();
