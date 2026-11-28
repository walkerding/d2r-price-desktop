# -*- coding: utf-8 -*-
"""Build a standalone HTML checklist for reviewing equipment value."""
from __future__ import annotations

import html
import json
from pathlib import Path

SOURCE = Path(r"D:\Codex Project\.codex-temp\value-review.json")
DB_SOURCE = Path(r"E:\DSH\d2r-price\data\dictionaries\final_items_v3.json")
LIVE_SOURCE = Path(
    r"D:\Codex Project\d2r-price-desktop\runtime\live-coverage.json"
)
OUTPUT = Path(
    r"D:\Codex Project\outputs\d2r-value-review\D2R暗金装备价值勾选.html"
)


def category_for(slot: str) -> str:
    if slot == "武器":
        return "武器"
    if slot.startswith("头盔"):
        return "头盔"
    if slot.startswith("副手"):
        return "副手"
    if slot in {"UGC", "ULC", "USC"}:
        return "咒符"
    if slot == "镶嵌物":
        return "珠宝"
    return slot


def subtype_for(row: dict) -> str:
    slot = row["slot"]
    if slot == "武器":
        return row.get("subtype") or "其他武器"
    if slot.startswith("头盔"):
        if "野蛮人" in slot:
            return "野蛮人专属"
        if "德鲁伊" in slot:
            return "德鲁伊专属"
        return "通用头盔"
    if slot.startswith("副手"):
        return {
            "副手（盾牌）": "通用盾牌",
            "副手（死灵专用）": "死灵专属",
            "副手（术士专用）": "术士专属",
            "副手（圣骑士专用）": "圣骑士专属",
        }.get(slot, slot)
    if slot == "UGC":
        return "超大护身符"
    if slot == "ULC":
        return "大型护身符"
    if slot == "USC":
        return "小型护身符"
    return category_for(slot)


def main() -> int:
    rows = json.loads(SOURCE.read_text(encoding="utf-8"))
    database = {
        item["slug"]: item
        for item in json.loads(DB_SOURCE.read_text(encoding="utf-8"))["items"]
    }
    tier_labels = {
        "high": "高价值",
        "common": "常用/日用",
        "valuable": "有价值",
        "other": "其他/无价值",
    }
    try:
        live = json.loads(LIVE_SOURCE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        live = {}

    data = []
    default_marks = {}
    for index, row in enumerate(rows, start=1):
        state = live.get(row["slug"], {})
        groups = state.get("groups") or {}
        assigned_tier = tier_labels.get(
            database[row["slug"]].get("value_tier"),
            "",
        )
        if assigned_tier:
            default_marks[row["slug"]] = assigned_tier
        data.append({
            "id": index,
            "slug": row["slug"],
            "name": row["name"],
            "nameEn": row["name_en"],
            "slot": row["slot"],
            "category": category_for(row["slot"]),
            "subtype": subtype_for(row),
            "grade": row["grade"],
            "suggested": assigned_tier or row["suggested_tier"],
            "reason": (
                "你的初筛结果"
                if assigned_tier
                else row["reason"]
            ),
            "samples": int(row["sample_count"] or 0),
            "structured": int(row["structured_count"] or 0),
            "live": bool(state),
            "livePool": int(state.get("pool_size") or 0),
            "liveMatched": int(groups.get("matched") or 0),
            "patch": row.get("patch_revision") or "",
        })

    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    default_marks_json = json.dumps(
        default_marks,
        ensure_ascii=False,
        separators=(",", ":"),
    )
    document = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>D2R 暗金装备价值勾选</title>
<style>
:root {{
  --paper:#f4f1e9; --panel:#fffdf8; --ink:#24231f; --muted:#6d675c;
  --line:#d6cec0; --brand:#7b2f20; --brand2:#5f2a20;
  --gold:#f3dfb5; --blue:#dceaf7; --green:#e4efdc; --grey:#e8e5df;
}}
* {{ box-sizing:border-box; }}
html,body {{ margin:0; height:100%; }}
body {{
  background:var(--paper); color:var(--ink); font-family:"Microsoft YaHei",
  "Noto Sans SC",sans-serif; font-size:14px;
}}
button,input,select,textarea {{ font:inherit; }}
.app {{ height:100%; display:grid; grid-template-rows:auto 1fr auto; }}
.top {{
  display:flex; align-items:center; gap:16px; padding:12px 18px;
  background:var(--panel); border-bottom:1px solid var(--line);
}}
h1 {{ margin:0; color:var(--brand); font-size:21px; }}
.top-note {{ color:var(--muted); font-size:12px; flex:1; }}
.workspace {{ min-height:0; display:grid; grid-template-columns:300px 1fr; }}
aside {{
  min-height:0; overflow:auto; background:var(--panel);
  border-right:1px solid var(--line); padding:12px;
}}
.side-tools {{ display:flex; gap:6px; margin-bottom:10px; }}
.side-tools input {{ min-width:0; flex:1; }}
input[type=search],select,textarea {{
  border:1px solid #bdb4a5; border-radius:5px; background:white;
  color:var(--ink); padding:7px 9px;
}}
.tree {{ display:flex; flex-direction:column; gap:3px; }}
.tree-root {{
  padding:7px 9px; font-weight:700; border-radius:5px; background:#eee8dd;
}}
.tree-group {{ margin-top:4px; }}
.tree-group-title {{
  display:flex; width:100%; justify-content:space-between;
  border:0; background:transparent; padding:7px 8px; cursor:pointer;
  font-weight:700; color:var(--brand2); text-align:left;
}}
.tree-children {{ display:none; margin-left:8px; border-left:1px solid var(--line); }}
.tree-group.open .tree-children {{ display:block; }}
.tier-group > .tree-group-title {{ border-radius:5px; margin-top:4px; }}
.tier-high > .tree-group-title {{ background:#f3dfb5; }}
.tier-common > .tree-group-title {{ background:#dceaf7; }}
.tier-valuable > .tree-group-title {{ background:#e4efdc; }}
.tier-other > .tree-group-title {{ background:#e8e5df; }}
.category-group {{ margin:2px 0 2px 8px; }}
.category-title {{
  display:flex; width:100%; justify-content:space-between; gap:8px;
  border:0; background:transparent; text-align:left; padding:6px 8px;
  cursor:pointer; border-radius:4px; color:var(--ink);
}}
.category-title:hover,.category-title.active {{
  background:#efe5d7; color:var(--brand);
}}
.category-children {{ display:none; margin-left:8px; border-left:1px solid var(--line); }}
.category-group.open .category-children {{ display:block; }}
.tree-leaf {{
  display:flex; width:100%; justify-content:space-between; gap:8px;
  border:0; background:transparent; text-align:left; padding:6px 10px;
  cursor:pointer; border-radius:4px; color:var(--ink);
}}
.tree-leaf:hover,.tree-leaf.active {{ background:#efe5d7; color:var(--brand); }}
.count {{ color:var(--muted); font-variant-numeric:tabular-nums; }}
main {{ min-width:0; min-height:0; display:flex; flex-direction:column; }}
.content-head {{
  padding:10px 16px; display:flex; align-items:center; gap:10px;
  border-bottom:1px solid var(--line); background:#faf7f0;
}}
.content-title {{ font-size:16px; font-weight:700; color:var(--brand2); }}
.content-meta {{ color:var(--muted); font-size:12px; }}
.spacer {{ flex:1; }}
.toolbar {{ display:flex; gap:7px; align-items:center; flex-wrap:wrap; }}
.toolbar select {{ padding:5px 8px; }}
.toolbar label {{ display:flex; gap:4px; align-items:center; font-size:12px; }}
.list {{ min-height:0; overflow:auto; padding:10px 14px 18px; }}
.item {{
  display:grid; grid-template-columns:26px minmax(220px,1.1fr) minmax(220px,1fr) auto;
  gap:8px; align-items:center; padding:8px 10px; margin-bottom:5px;
  background:var(--panel); border:1px solid var(--line); border-radius:6px;
}}
.item:hover {{ border-color:#b99a7e; }}
.section-label {{
  margin:12px 0 6px; padding:5px 10px; border-radius:4px;
  font-weight:700; color:var(--brand2); background:#eee8dd;
}}
.section-label.high {{ background:var(--gold); }}
.section-label.common {{ background:var(--blue); }}
.section-label.valuable {{ background:var(--green); }}
.section-label.low {{ background:#ece7dd; }}
.other-group {{
  margin-top:10px; border:1px solid var(--line); border-radius:6px;
  background:#faf7f0; padding:4px 8px 8px;
}}
.other-group > summary {{
  cursor:pointer; padding:8px 4px; font-weight:700; color:var(--brand2);
}}
.other-item-section {{ margin-top:8px; }}
.item input {{ width:18px; height:18px; accent-color:var(--brand); }}
.item-name {{ font-weight:700; }}
.item-en {{ color:var(--muted); font-size:12px; margin-top:2px; }}
.suggest {{
  display:inline-block; border-radius:999px; padding:2px 7px; font-size:11px;
  background:var(--grey); margin-top:3px;
}}
.suggest.重点候选 {{ background:var(--gold); }}
.suggest.常用候选 {{ background:var(--blue); }}
.meta {{ color:var(--muted); font-size:12px; line-height:1.55; }}
.tier {{ font-size:12px; font-weight:700; color:var(--brand); white-space:nowrap; }}
.empty {{ color:var(--muted); text-align:center; padding:60px 20px; }}
.footer {{
  background:var(--panel); border-top:1px solid var(--line);
  padding:10px 16px; display:grid; gap:8px;
}}
.mark-row {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; }}
.mark-row strong {{ color:var(--brand2); }}
.btn {{
  border:1px solid #bdb4a5; border-radius:5px; background:white;
  color:var(--ink); padding:6px 12px; cursor:pointer;
}}
.btn:hover {{ background:#f1e9dc; }}
.btn.primary {{ background:var(--brand); border-color:var(--brand); color:white; }}
.btn.primary:hover {{ background:var(--brand2); }}
.btn.danger {{ color:#8b2d20; }}
.output {{ display:none; gap:8px; }}
.output.visible {{ display:flex; flex-direction:column; }}
.output-head {{ display:flex; gap:8px; align-items:center; }}
textarea {{
  width:100%; min-height:150px; resize:vertical; line-height:1.45;
  font-family:Consolas,"Cascadia Mono",monospace; font-size:12px;
}}
.status {{ color:var(--muted); font-size:12px; }}
@media (max-width:900px) {{
  .workspace {{ grid-template-columns:230px 1fr; }}
  .item {{ grid-template-columns:24px 1fr auto; }}
  .meta {{ display:none; }}
  .top-note {{ display:none; }}
}}
@media (max-width:650px) {{
  .workspace {{ grid-template-columns:1fr; }}
  aside {{ max-height:260px; border-right:0; border-bottom:1px solid var(--line); }}
}}
</style>
</head>
<body>
<div class="app">
  <header class="top">
    <h1>D2R 暗金装备价值勾选</h1>
    <div class="top-note">勾选装备后在底部标记价值档位；导出后可直接复制回聊天。</div>
    <div id="globalStats" class="status"></div>
  </header>
  <div class="workspace">
    <aside>
      <div class="side-tools">
        <input id="search" type="search" placeholder="搜索装备或英文名">
      </div>
      <nav id="tree" class="tree" aria-label="装备分类"></nav>
    </aside>
    <main>
      <div class="content-head">
        <div>
          <div id="title" class="content-title">全部装备</div>
          <div id="meta" class="content-meta"></div>
        </div>
        <div class="spacer"></div>
        <div class="toolbar">
          <label><input id="onlyUnmarked" type="checkbox"> 只看未判定</label>
          <button id="selectVisible" class="btn">全选当前</button>
          <button id="clearSelection" class="btn">清空勾选</button>
        </div>
      </div>
      <div id="list" class="list"></div>
    </main>
  </div>
  <footer class="footer">
    <div class="mark-row">
      <strong>已勾选 <span id="selectedCount">0</span> 件</strong>
      <select id="tierSelect" aria-label="价值档位">
        <option value="高价值">高价值</option>
        <option value="常用/日用">常用/日用</option>
        <option value="有价值">有价值</option>
        <option value="低价值">低价值</option>
        <option value="其他/无价值">其他/无价值</option>
      </select>
      <button id="applyTier" class="btn primary">标记选中</button>
      <button id="clearTier" class="btn danger">清除选中标记</button>
      <div class="spacer"></div>
      <button id="exportButton" class="btn primary">导出清单</button>
    </div>
    <div id="output" class="output">
      <div class="output-head">
        <strong>TXT 输出</strong>
        <button id="copyButton" class="btn">一键复制</button>
        <button id="downloadButton" class="btn">下载 TXT</button>
        <span id="outputStatus" class="status"></span>
      </div>
      <textarea id="resultText" readonly></textarea>
    </div>
  </footer>
</div>
<script>
const ITEMS = {payload};
const DEFAULT_MARKS = {default_marks_json};
const TIERS = ["高价值","常用/日用","有价值","低价值","其他/无价值"];
const TIER_ORDER = ["高价值","常用/日用","有价值","低价值","其他/无价值","未判定（已勾选）"];
const state = {{
  category: "",
  subtype: "",
  search: "",
  onlyUnmarked: false,
  selected: new Set(),
  marks: {{}}
}};
try {{
  const saved = JSON.parse(localStorage.getItem("d2r-value-review") || "{{}}");
  state.marks = saved.marks && typeof saved.marks === "object"
    ? saved.marks
    : Object.assign({{}}, DEFAULT_MARKS);
}} catch (_) {{}}

const by = (id) => document.getElementById(id);
const save = () => {{
  localStorage.setItem("d2r-value-review", JSON.stringify({{
    marks: state.marks
  }}));
}};
const itemTier = (item) => state.marks[item.slug] || "";
const categoryItems = () => ITEMS.filter(item =>
  (!state.category || item.category === state.category) &&
  (!state.subtype || item.subtype === state.subtype)
);
const visibleItems = () => categoryItems().filter(item => {{
  if (state.onlyUnmarked && itemTier(item)) return false;
  if (!state.search) return true;
  const hay = `${{item.name}} ${{item.nameEn}} ${{item.slug}} ${{item.subtype}}`.toLowerCase();
  return hay.includes(state.search);
}});

function buildTree() {{
  const tree = by("tree");
  tree.innerHTML = "";
  const all = document.createElement("button");
  all.className = "tree-root tree-leaf" + (!state.category ? " active" : "");
  all.innerHTML = `<span>全部装备</span><span class="count">${{ITEMS.length}}</span>`;
  all.onclick = () => setFilter("", "");
  tree.appendChild(all);

  const groups = new Map();
  for (const item of ITEMS) {{
    if (!groups.has(item.category)) groups.set(item.category, new Map());
    const subtypes = groups.get(item.category);
    subtypes.set(item.subtype, (subtypes.get(item.subtype) || 0) + 1);
  }}
  for (const [category, subtypes] of groups) {{
    const group = document.createElement("div");
    group.className = "tree-group";
    const total = [...subtypes.values()].reduce((a,b)=>a+b,0);
    const head = document.createElement("button");
    head.className = "tree-group-title";
    head.innerHTML =
      `<span>▸ ${{category}}</span><span class="count">${{total}}</span>`;
    head.onclick = () => group.classList.toggle("open");
    group.appendChild(head);
    const box = document.createElement("div");
    box.className = "tree-children";
    for (const [subtype, count] of subtypes) {{
      const leaf = document.createElement("button");
      leaf.className = "tree-leaf" +
        (state.category === category && state.subtype === subtype
          ? " active" : "");
      leaf.innerHTML = `<span>${{subtype}}</span><span class="count">${{count}}</span>`;
      leaf.onclick = () => setFilter(category, subtype);
      box.appendChild(leaf);
    }}
    if (subtypes.size === 1 && [...subtypes.keys()][0] === category) {{
      head.onclick = () => setFilter(category, "");
    }}
    group.appendChild(box);
    if (state.category === category) group.classList.add("open");
    tree.appendChild(group);
  }}
}}

function setFilter(category, subtype) {{
  state.category = category;
  state.subtype = subtype;
  state.selected.clear();
  save();
  buildTree();
  render();
}}

function createItemRow(item) {{
  const row = document.createElement("label");
  row.className = "item";
  const tier = itemTier(item);
  const live = item.live
    ? `联机 ${{item.livePool}} 条 / 匹配 ${{item.liveMatched}}`
    : "尚未联机抽查";
  row.innerHTML = `
    <input type="checkbox" data-slug="${{item.slug}}" ${{state.selected.has(item.slug) ? "checked" : ""}}>
    <div>
      <div class="item-name">${{escapeHtml(item.name)}}</div>
      <div class="item-en">${{escapeHtml(item.nameEn)}} · ${{escapeHtml(item.grade)}}</div>
      <span class="suggest ${{item.suggested}}">建议：${{item.suggested}}</span>
    </div>
    <div class="meta">${{escapeHtml(item.subtype)}}<br>样本 ${{item.samples}} · 结构化 ${{item.structured}}<br>${{live}}</div>
    <div class="tier">${{tier ? escapeHtml(tier) : "未判定"}}</div>`;
  row.querySelector("input").addEventListener("change", event => {{
    if (event.target.checked) state.selected.add(item.slug);
    else state.selected.delete(item.slug);
    save();
    updateCounts();
  }});
  return row;
}}

function render() {{
  const tierRank = new Map(TIER_ORDER.map((tier, index) => [tier, index]));
  const items = visibleItems().slice().sort((left, right) => {{
    const leftTier = itemTier(left) || "未判定（已勾选）";
    const rightTier = itemTier(right) || "未判定（已勾选）";
    return (tierRank.get(leftTier) ?? 99) - (tierRank.get(rightTier) ?? 99)
      || left.name.localeCompare(right.name, "zh-CN");
  }});
  const title = state.subtype || state.category || "全部装备";
  by("title").textContent = title;
  const marked = categoryItems().filter(itemTier).length;
  by("meta").textContent = `当前 ${{items.length}} 件 · 当前分类已判定 ${{marked}}/${{categoryItems().length}} 件`;
  by("onlyUnmarked").checked = state.onlyUnmarked;
  const list = by("list");
  list.innerHTML = "";
  if (!items.length) {{
    list.innerHTML = '<div class="empty">没有符合条件的装备。</div>';
  }} else {{
    const buckets = new Map();
    for (const item of items) {{
      const tier = itemTier(item) || "未判定（已勾选）";
      if (!buckets.has(tier)) buckets.set(tier, []);
      buckets.get(tier).push(item);
    }}
    for (const tier of ["高价值","常用/日用","有价值"]) {{
      const rows = buckets.get(tier) || [];
      if (!rows.length) continue;
      const label = document.createElement("div");
      label.className = "section-label " + (
        tier === "高价值" ? "high" :
        tier === "常用/日用" ? "common" : "valuable"
      );
      label.textContent = tier;
      list.appendChild(label);
      for (const item of rows) list.appendChild(createItemRow(item));
    }}
    const unmarkedRows = buckets.get("未判定（已勾选）") || [];
    if (unmarkedRows.length) {{
      const label = document.createElement("div");
      label.className = "section-label";
      label.textContent = "未判定";
      list.appendChild(label);
      for (const item of unmarkedRows) list.appendChild(createItemRow(item));
    }}
    const otherRows = [
      ...(buckets.get("低价值") || []),
      ...(buckets.get("其他/无价值") || []),
    ];
    if (otherRows.length) {{
      const details = document.createElement("details");
      details.className = "other-group";
      const summary = document.createElement("summary");
      summary.textContent = `其他（${{otherRows.length}}）`;
      details.appendChild(summary);
      for (const tier of ["低价值","其他/无价值"]) {{
        const rows = buckets.get(tier) || [];
        if (!rows.length) continue;
        const section = document.createElement("div");
        section.className = "other-item-section";
        const label = document.createElement("div");
        label.className = "section-label low";
        label.textContent = tier;
        section.appendChild(label);
        for (const item of rows) section.appendChild(createItemRow(item));
        details.appendChild(section);
      }}
      list.appendChild(details);
    }}
  }}
  updateCounts();
}}

function escapeHtml(value) {{
  return String(value).replace(/[&<>"']/g, ch => ({{
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"
  }})[ch]);
}}

function updateCounts() {{
  by("selectedCount").textContent = state.selected.size;
  const decided = ITEMS.filter(itemTier).length;
  by("globalStats").textContent = `已判定 ${{decided}} / ${{ITEMS.length}}`;
}}

by("search").addEventListener("input", event => {{
  state.search = event.target.value.trim().toLowerCase();
  state.selected.clear();
  save();
  render();
}});
by("onlyUnmarked").addEventListener("change", event => {{
  state.onlyUnmarked = event.target.checked;
  state.selected.clear();
  save();
  render();
}});
by("selectVisible").onclick = () => {{
  for (const item of visibleItems()) state.selected.add(item.slug);
  save(); render();
}};
by("clearSelection").onclick = () => {{
  state.selected.clear(); save(); render();
}};
by("applyTier").onclick = () => {{
  const tier = by("tierSelect").value;
  const selected = [...state.selected];
  if (!selected.length) {{
    by("outputStatus").textContent = "请先勾选需要标记的装备。";
    return;
  }}
  for (const slug of selected) state.marks[slug] = tier;
  state.selected.clear();
  save();
  render();
  by("outputStatus").textContent =
    `已标记 ${{selected.length}} 件为“${{tier}}”，勾选已自动清空。`;
}};
by("clearTier").onclick = () => {{
  for (const slug of state.selected) delete state.marks[slug];
  state.selected.clear();
  save(); render();
}};
by("exportButton").onclick = () => {{
  const groups = new Map(TIER_ORDER.map(tier => [tier, []]));
  for (const item of ITEMS) {{
    const tier = itemTier(item);
    if (tier) groups.get(tier).push(item);
    else if (state.selected.has(item.slug)) groups.get("未判定（已勾选）").push(item);
  }}
  const lines = ["D2R 暗金装备价值判定", ""];
  for (const tier of TIER_ORDER) {{
    const rows = groups.get(tier);
    if (!rows.length) continue;
    lines.push(`【${{tier}}】`);
    for (const item of rows) lines.push(`- ${{item.name}} [${{item.slug}}]`);
    lines.push("");
  }}
  const text = lines.join("\\n").trim();
  by("resultText").value = text || "尚未标记或勾选任何装备。";
  by("output").classList.add("visible");
  by("outputStatus").textContent = text
    ? "已生成，可复制或下载。"
    : "请先勾选装备并标记价值档位。";
}};
by("copyButton").onclick = async () => {{
  const field = by("resultText");
  try {{
    await navigator.clipboard.writeText(field.value);
    by("outputStatus").textContent = "已复制到剪贴板。";
  }} catch (_) {{
    field.select(); document.execCommand("copy");
    by("outputStatus").textContent = "已尝试复制，请按 Ctrl+C。";
  }}
}};
by("downloadButton").onclick = () => {{
  const blob = new Blob([by("resultText").value], {{type:"text/plain;charset=utf-8"}});
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = "D2R暗金装备价值判定.txt";
  link.click();
  URL.revokeObjectURL(link.href);
}};

buildTree();
render();
</script>
</body>
</html>
"""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(document, encoding="utf-8")
    print(f"output={OUTPUT}")
    print(f"items={len(data)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
