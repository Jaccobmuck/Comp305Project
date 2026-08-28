/* 承認ダッシュボードの画面側。
 *
 * グラフはライブラリを使わず、その場でSVGを組み立てている。
 * ローカルで開くだけの画面にCDN依存を持ち込むと、オフラインや
 * 社内ネットワークで真っ白になるため。
 */

const TOKEN = document.body.dataset.approveToken;

const COLORS = [
	"#bf0000", "#1f6feb", "#0f7b4f", "#a75800",
	"#7c3aed", "#0891b2", "#c2185b", "#4b5563",
];

const colorCache = new Map();
function colorFor(key) {
	if (!colorCache.has(key)) {
		colorCache.set(key, COLORS[colorCache.size % COLORS.length]);
	}
	return colorCache.get(key);
}

const yen = (n) => (n === null || n === undefined) ? "-" : `${Math.round(n).toLocaleString("ja-JP")}円`;
const pct = (v, d = 2) => (v === null || v === undefined) ? "-" : `${(v * 100).toFixed(d)}%`;
const num = (v, d = 2) => (v === null || v === undefined) ? "-" : v.toFixed(d);

function el(tag, attrs = {}, children = []) {
	const node = document.createElement(tag);
	for (const [k, v] of Object.entries(attrs)) {
		if (k === "class") node.className = v;
		else if (k === "html") node.innerHTML = v;
		else if (k === "text") node.textContent = v;
		else node.setAttribute(k, v);
	}
	for (const child of [].concat(children)) {
		if (child) node.append(child);
	}
	return node;
}

/* ---------- SVG グラフの下ごしらえ ---------- */

const NS = "http://www.w3.org/2000/svg";
function s(tag, attrs = {}) {
	const node = document.createElementNS(NS, tag);
	for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
	return node;
}

const W = 560, H = 280;
const PAD = { top: 14, right: 16, bottom: 34, left: 62 };
const plotW = W - PAD.left - PAD.right;
const plotH = H - PAD.top - PAD.bottom;

function frame(yMin, yMax, yFormat) {
	const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, width: W, height: H, role: "img" });
	const span = (yMax - yMin) || 1;
	const y = (v) => PAD.top + plotH - ((v - yMin) / span) * plotH;

	// 横の目盛線。5本あれば値は読めるし、線が主張しすぎない。
	for (let i = 0; i <= 4; i++) {
		const value = yMin + (span * i) / 4;
		const yy = y(value);
		svg.append(s("line", { class: "grid", x1: PAD.left, x2: W - PAD.right, y1: yy, y2: yy }));
		const label = s("text", { x: PAD.left - 8, y: yy + 4, "text-anchor": "end" });
		label.textContent = yFormat(value);
		svg.append(label);
	}
	svg.append(s("line", {
		class: "axis", x1: PAD.left, x2: PAD.left, y1: PAD.top, y2: PAD.top + plotH,
	}));
	return { svg, y };
}

function xLabels(svg, labels) {
	// ラベルが多いときは間引く。重なって読めないより、飛ばすほうがまし。
	const step = Math.ceil(labels.length / 8) || 1;
	labels.forEach((label, i) => {
		if (i % step !== 0 && i !== labels.length - 1) return;
		const x = labels.length === 1
			? PAD.left + plotW / 2
			: PAD.left + (i / (labels.length - 1)) * plotW;
		const node = s("text", { x, y: H - 12, "text-anchor": "middle" });
		node.textContent = label;
		svg.append(node);
	});
}

function lineChart({ labels, series, yFormat = (v) => v.toFixed(0), limit = null }) {
	const values = series.flatMap((line) => line.values.filter((v) => v !== null));
	if (limit) values.push(limit.value);
	if (!values.length) return null;

	let yMin = Math.min(...values), yMax = Math.max(...values);
	const pad = (yMax - yMin) * 0.1 || Math.abs(yMax) * 0.1 || 1;
	yMin = yMin > 0 ? Math.max(0, yMin - pad) : yMin - pad;
	yMax += pad;

	const { svg, y } = frame(yMin, yMax, yFormat);
	const x = (i) => labels.length === 1
		? PAD.left + plotW / 2
		: PAD.left + (i / (labels.length - 1)) * plotW;

	if (limit) {
		svg.append(s("line", {
			x1: PAD.left, x2: W - PAD.right, y1: y(limit.value), y2: y(limit.value),
			stroke: "#a75800", "stroke-width": 1.5, "stroke-dasharray": "5 4",
		}));
		const tag = s("text", { x: W - PAD.right, y: y(limit.value) - 6, "text-anchor": "end", fill: "#a75800" });
		tag.textContent = limit.label;
		svg.append(tag);
	}

	for (const line of series) {
		// null は欠測。線をつながず、区間ごとに分けて描く。
		let run = [];
		const flush = () => {
			if (run.length === 1) {
				svg.append(s("circle", { cx: run[0][0], cy: run[0][1], r: 3, fill: line.color }));
			} else if (run.length > 1) {
				svg.append(s("polyline", {
					points: run.map((p) => p.join(",")).join(" "),
					fill: "none", stroke: line.color, "stroke-width": 2,
					"stroke-linejoin": "round", "stroke-linecap": "round",
				}));
			}
			run = [];
		};
		line.values.forEach((v, i) => (v === null) ? flush() : run.push([x(i), y(v)]));
		flush();

		if (line.values.length <= 24) {
			line.values.forEach((v, i) => {
				if (v !== null) svg.append(s("circle", { cx: x(i), cy: y(v), r: 2.5, fill: line.color }));
			});
		}
	}

	xLabels(svg, labels);
	return svg;
}

function stackedBar({ labels, series, yFormat = (v) => v.toFixed(0) }) {
	const totals = labels.map((_, i) => series.reduce((sum, b) => sum + (b.values[i] || 0), 0));
	const yMax = Math.max(...totals, 1) * 1.1;
	const { svg, y } = frame(0, yMax, yFormat);

	const slot = plotW / labels.length;
	const width = Math.min(46, slot * 0.62);

	labels.forEach((_, i) => {
		const cx = PAD.left + slot * (i + 0.5);
		let base = 0;
		for (const bar of series) {
			const value = bar.values[i] || 0;
			if (!value) continue;
			const top = y(base + value);
			svg.append(s("rect", {
				x: cx - width / 2, y: top, width, height: Math.max(1, y(base) - top),
				fill: bar.color, rx: 2,
			}));
			base += value;
		}
	});

	// 積み上げ棒はカテゴリ軸なので、目盛は棒の中心に置く。
	const step = Math.ceil(labels.length / 8) || 1;
	labels.forEach((label, i) => {
		if (i % step !== 0 && i !== labels.length - 1) return;
		const node = s("text", { x: PAD.left + slot * (i + 0.5), y: H - 12, "text-anchor": "middle" });
		node.textContent = label;
		svg.append(node);
	});
	return svg;
}

function legend(entries) {
	return el("div", { class: "legend" }, entries.map(([name, color]) =>
		el("span", {}, [
			el("i", { class: "swatch", style: `background:${color}` }),
			el("span", { text: name }),
		])
	));
}

function scrollBox(table) {
	// 表は狭い画面で必ずはみ出す。ページ全体を横に流すのではなく、
	// 表だけがスクロールするようにする。
	return el("div", { class: "table-scroll" }, [table]);
}

function chartCard(title, hint, svg, legendEntries) {
	const box = el("div", { class: "panel" }, [
		el("p", { class: "chart-title", text: title }),
		el("p", { class: "chart-hint", text: hint }),
	]);
	if (svg) {
		box.append(el("div", { class: "chart-box" }, [svg]));
		if (legendEntries && legendEntries.length) box.append(legend(legendEntries));
	} else {
		box.append(el("div", { class: "empty", text: "まだデータがありません。確定するとここに溜まっていきます。" }));
	}
	return box;
}

/* ---------- 画面の描画 ---------- */

let DATA = null;

function renderProposal(data) {
	const root = document.getElementById("proposal");
	root.textContent = "";

	const p = data.plan;
	root.append(el("p", { class: "headline", text: data.brief.headline }));
	if (p.changed) {
		root.append(el("p", { class: "sub", text: "先月から積立先が変わる。積立設定の変更が必要。" }));
	} else if (data.history.length) {
		root.append(el("p", { class: "sub", text: "先月から積立先の変更なし。設定はそのままでよい。" }));
	}

	root.append(el("div", { class: "picks" }, p.allocations.map((a) =>
		el("div", { class: "pick" }, [
			el("div", { class: "name", text: a.name }),
			el("div", { class: "amount", text: yen(a.amount) }),
			el("div", { class: "chart-hint", text:
				`${a.quota === "tsumitate" ? "つみたて投資枠" : "成長投資枠"} ・ 比率 ${(a.share * 100).toFixed(1)}% ・ スコア ${a.score >= 0 ? "+" : ""}${a.score.toFixed(3)}` }),
		])
	)));

	const row = el("div", { class: "money-row" }, [
		el("span", { class: "label", text: "楽天銀行から動かす金額" }),
		el("span", { class: "value", text: yen(p.funding) }),
		el("span", { class: "method", text: p.funding_label }),
	]);
	root.append(row);
	root.append(el("ul", { class: "steps" }, p.funding_steps.map((step) => el("li", { text: step }))));

	const approveBtn = el("button", { class: "primary", id: "approve",
		text: data.approved ? "確定済み" : "このプランで確定する" });
	if (data.approved || !p.allocations.length) approveBtn.disabled = true;
	approveBtn.addEventListener("click", approve);

	root.append(el("div", { class: "actions" }, [
		approveBtn,
		el("a", { class: "btn", href: data.links.securities, target: "_blank", rel: "noopener",
			text: "楽天証券を開く（積立設定）" }),
		el("a", { class: "btn", href: data.links.bank, target: "_blank", rel: "noopener",
			text: "楽天銀行を開く（残高確認）" }),
	]));

	root.append(el("div", { class: "note", id: "approve-note", html:
		"<strong>確定ボタンは送金ボタンではない。</strong>実際の入金と買付は楽天側の自動積立が行う。" +
		"このボタンは「この配分でいく」と決めた記録を残し、年間枠の消化と履歴グラフを更新するもの。" }));
}

function renderWhy(data) {
	const root = document.getElementById("why");
	root.textContent = "";

	root.append(el("div", { class: "picks" }, data.brief.picks.map((pick) => {
		const items = pick.reasons.map((r) => el("li", { text: r }))
			.concat(pick.cautions.map((c) => el("li", { class: "caution", text: c })));
		return el("div", { class: "pick" }, [
			el("div", { class: "name", text: pick.name }),
			el("div", { class: "chart-hint", text: yen(pick.amount) }),
			el("ul", {}, items),
		]);
	})));

	if (data.brief.runner_up) {
		root.append(el("p", { class: "sub", style: "margin-top:16px", text: data.brief.runner_up }));
	}
	if (data.brief.cautions.length) {
		root.append(el("div", { class: "note" }, [
			el("strong", { text: "注意" }),
			el("ul", {}, data.brief.cautions.map((c) => el("li", { text: c }))),
		]));
	}
}

function renderCharts(data, navData) {
	const root = document.getElementById("charts");
	root.textContent = "";

	const history = data.history;
	const months = history.map((h) => h.month.slice(2));  // 26-08 の形にして横幅を稼ぐ

	// 1) 積立先の推移
	const codes = [...new Set(history.flatMap((h) => Object.keys(h.allocations)))];
	const allocSeries = codes.map((code) => ({
		name: history.find((h) => h.names[code])?.names[code] || code,
		color: colorFor(code),
		values: history.map((h) => h.allocations[code] || 0),
	}));
	root.append(chartCard(
		"積立先の推移",
		"月ごとの積立額をファンド別に積み上げたもの。色が変われば乗り換えが起きた月。",
		history.length ? stackedBar({ labels: months, series: allocSeries, yFormat: (v) => `${Math.round(v / 1000)}k` }) : null,
		allocSeries.map((x) => [x.name, x.color]),
	));

	// 2) 年間枠の消化
	const quotaSeries = [{
		name: "つみたて投資枠の年内累計",
		color: COLORS[1],
		values: history.map((h) => h.quota_used.tsumitate || 0),
	}];
	root.append(chartCard(
		"NISA年間枠の消化",
		"年内に積み立てた累計と、つみたて投資枠の年間上限120万円。年が変わると0に戻る。",
		history.length ? lineChart({
			labels: months, series: quotaSeries,
			yFormat: (v) => `${Math.round(v / 10000)}万`,
			limit: { value: data.state.limits.tsumitate, label: "年間上限 120万円" },
		}) : null,
		quotaSeries.map((x) => [x.name, x.color]),
	));

	// 3) スコアの推移
	const scoreSeries = codes.map((code) => ({
		name: history.find((h) => h.names[code])?.names[code] || code,
		color: colorFor(code),
		values: history.map((h) => (code in h.scores ? h.scores[code] : null)),
	}));
	root.append(chartCard(
		"確定時スコアの推移",
		"各月に確定した積立先のスコア。上下が激しいほど、順位が入れ替わりやすい候補構成ということ。",
		history.length ? lineChart({ labels: months, series: scoreSeries, yFormat: (v) => v.toFixed(1) }) : null,
		scoreSeries.map((x) => [x.name, x.color]),
	));

	// 4) 基準価額の推移
	if (navData && navData.funds.length) {
		const labels = navData.funds[0].points.map((p) => p.on.slice(2, 7));
		const navSeries = navData.funds.map((f) => ({
			name: f.name, color: colorFor(f.code),
			values: labels.map((_, i) => {
				const point = f.points[i];
				return point ? point.indexed : null;
			}),
		}));
		root.append(chartCard(
			"基準価額の推移（起点を100に揃えたもの）",
			"候補ファンドの値動きの比較。運用開始が遅いものは途中から線が始まる。",
			lineChart({ labels, series: navSeries, yFormat: (v) => v.toFixed(0) }),
			navSeries.map((x) => [x.name, x.color]),
		));
	}
}

function renderRanking(data) {
	const root = document.getElementById("ranking");
	root.textContent = "";
	if (!data.ranking.length) {
		root.append(el("div", { class: "empty", text: "評価できたファンドがありません。" }));
		return;
	}

	// hide は狭い画面で隠す列。順位の判断は 12か月・ボラ・最大下落 で足りる。
	const head = [
		{ label: "#" }, { label: "ファンド" }, { label: "スコア" },
		{ label: "1か月", hide: "hide-sm" }, { label: "3か月", hide: "hide-sm" },
		{ label: "6か月", hide: "hide-xs" }, { label: "12か月" },
		{ label: "年率", hide: "hide-sm" }, { label: "ボラ" },
		{ label: "最大下落", hide: "hide-xs" }, { label: "シャープ", hide: "hide-sm" },
		{ label: "信託報酬", hide: "hide-sm" },
	];
	const cls = (i) => [i >= 2 ? "num" : "", head[i].hide || ""].filter(Boolean).join(" ");
	const table = el("table", {}, [
		el("thead", {}, [el("tr", {}, head.map((h, i) =>
			el("th", { class: cls(i), text: h.label })))]),
	]);
	const body = el("tbody");
	data.ranking.forEach((r, i) => {
		const m = r.metrics;
		const values = [
			String(i + 1),
			r.name,
			`${r.score >= 0 ? "+" : ""}${r.score.toFixed(3)}`,
			pct(m.return_1m), pct(m.return_3m), pct(m.return_6m), pct(m.return_12m),
			pct(m.cagr), pct(m.volatility), pct(m.max_drawdown),
			num(m.sharpe), pct(m.expense_ratio, 3),
		];
		const cells = values.map((value, col) => {
			const extra = col === 2 ? (r.score >= 0 ? " pos" : " neg") : "";
			return el("td", { class: cls(col) + extra, text: value });
		});
		body.append(el("tr", { class: i === 0 ? "top" : "" }, cells));
	});
	table.append(body);
	root.append(scrollBox(table));

	if (data.excluded.length) {
		root.append(el("div", { class: "note" }, [
			el("strong", { text: "評価対象外" }),
			el("ul", {}, data.excluded.map((e) => el("li", { text: `${e.name}: ${e.reason}` }))),
		]));
	}
}

function renderHistory(data) {
	const root = document.getElementById("history");
	root.textContent = "";

	const used = data.state.used_by_quota.tsumitate || 0;
	const limit = data.state.limits.tsumitate;
	root.append(el("div", { class: "quota" }, [
		el("div", { class: "chart-hint",
			text: `${data.state.year || "-"}年 つみたて投資枠: ${yen(used)} / ${yen(limit)}（残り ${yen(Math.max(0, limit - used))}）` }),
		el("div", { class: "bar" }, [
			el("div", { style: `width:${Math.min(100, (used / limit) * 100).toFixed(1)}%` }),
		]),
	]));

	if (!data.history.length) {
		root.append(el("div", { class: "empty", text: "まだ確定した月はありません。" }));
		return;
	}

	const table = el("table", {}, [
		el("thead", {}, [el("tr", {}, [
			el("th", { text: "月" }), el("th", { text: "積立先" }),
			el("th", { class: "num", text: "積立額" }),
			el("th", { class: "num", text: "入金額" }),
			el("th", { text: "変更" }),
		])]),
	]);
	// 顔ぶれが変わったのか、金額だけ動いたのかを分けて出す。
	// どちらも「設定変更が必要」だが、意味はまったく違う。
	const changeLabel = (entry, previous) => {
		if (!previous) return "開始";
		const before = Object.keys(previous.allocations).sort().join(",");
		const after = Object.keys(entry.allocations).sort().join(",");
		if (before !== after) return "乗り換え";
		return entry.changed ? "金額のみ変更" : "継続";
	};

	const body = el("tbody");
	const rows = data.history.map((h, i) => [h, changeLabel(h, data.history[i - 1])]);
	rows.reverse().forEach(([h, label]) => {
		const names = Object.keys(h.allocations)
			.map((code) => `${h.names[code] || code} ${yen(h.allocations[code])}`).join(" / ");
		body.append(el("tr", {}, [
			el("td", { text: h.month }),
			el("td", { text: names || "-" }),
			el("td", { class: "num", text: yen(h.total) }),
			el("td", { class: "num", text: yen(h.funding) }),
			el("td", { text: label }),
		]));
	});
	table.append(body);
	root.append(scrollBox(table));
}

/* ---------- 通信 ---------- */

async function approve() {
	const button = document.getElementById("approve");
	const note = document.getElementById("approve-note");
	button.disabled = true;
	button.textContent = "確定中…";
	try {
		const res = await fetch("/api/approve", {
			method: "POST",
			headers: { "X-Approve-Token": TOKEN },
		});
		const payload = await res.json();
		note.className = payload.ok ? "note ok" : "note";
		note.textContent = payload.message || payload.error || "確定できなかった。";
		if (payload.ok) await load();
	} catch (err) {
		note.className = "note";
		note.textContent = `確定に失敗した: ${err}`;
		button.disabled = false;
		button.textContent = "このプランで確定する";
	}
}

async function load(refresh = false) {
	const status = document.getElementById("status");
	try {
		const res = await fetch(`/api/overview${refresh ? "?refresh=1" : ""}`);
		DATA = await res.json();
	} catch (err) {
		status.className = "badge pending";
		status.textContent = "接続できない";
		document.getElementById("proposal").innerHTML =
			`<div class="empty error">サーバに接続できない: ${err}</div>`;
		return;
	}

	document.getElementById("month").textContent = `${DATA.month} 分（基準日 ${DATA.as_of}）`;
	status.className = `badge ${DATA.approved ? "done" : "pending"}`;
	status.textContent = DATA.approved ? "確定済み" : "未確定";

	renderProposal(DATA);
	renderWhy(DATA);
	renderRanking(DATA);
	renderHistory(DATA);
	renderCharts(DATA, null);

	// 基準価額は取得に時間がかかることがあるので、画面を出してから追いかける。
	try {
		const navRes = await fetch("/api/navs");
		renderCharts(DATA, await navRes.json());
	} catch (err) {
		/* グラフ1枚が欠けるだけなので、画面は出したままにする。 */
	}
}

document.getElementById("refresh").addEventListener("click", () => load(true));
load();
