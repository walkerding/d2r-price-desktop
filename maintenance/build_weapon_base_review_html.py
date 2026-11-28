# -*- coding: utf-8 -*-
"""Build a standalone checklist for selecting useful white weapon bases."""
from __future__ import annotations

import html
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import white_weapon_bases


OUTPUT = (
    ROOT.parent
    / "outputs"
    / "weapon-base-review"
    / "D2R白色武器底材勾选.html"
)
EXCLUDED_KINDS = set(white_weapon_bases.EXCLUDED_KINDS)
PROCESSED_KINDS = {"弓", "长柄武器"}
SKILL_KINDS = {"匕首", "权杖", "爪子", "手杖"}
REVIEW_KINDS = [
    kind
    for kind in white_weapon_bases.KIND_ORDER
    if kind not in PROCESSED_KINDS and kind not in EXCLUDED_KINDS
]


def build_data() -> list[dict]:
    rows = []
    for kind in REVIEW_KINDS:
        for base in white_weapon_bases.BY_KIND[kind]:
            rows.append({
                "id": base["slug"],
                "name": base["name"],
                "nameEn": base["name_en"],
                "nameTw": base["name_tw"],
                "kind": kind,
                "grade": base["grade"],
                "strength": base["required_strength"],
                "dexterity": base["required_dexterity"],
                "maxSockets": base["max_sockets"],
                "skill": kind in SKILL_KINDS,
            })
    return rows


def build_document(data: list[dict]) -> str:
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    kinds = json.dumps(REVIEW_KINDS, ensure_ascii=False, separators=(",", ":"))
    processed = json.dumps(
        sorted(PROCESSED_KINDS),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    excluded = json.dumps(
        sorted(EXCLUDED_KINDS),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    skill_kinds = json.dumps(
        sorted(SKILL_KINDS),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    title = "D2R 白色武器底材勾选"
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<style>
:root {{
  --paper:#f4f1e9; --panel:#fffdf8; --ink:#24231f; --muted:#6d675c;
  --line:#d6cec0; --brand:#7b2f20; --brand2:#5f2a20;
  --normal:#eef3e6; --exceptional:#dceaf7; --elite:#f3dfb5;
  --skill:#f5efda; --selected:#e4efdc;
}}
* {{ box-sizing:border-box; }}
html,body {{ margin:0; min-height:100%; }}
body {{
  background:var(--paper); color:var(--ink);
  font-family:"Microsoft YaHei","Noto Sans SC",sans-serif; font-size:14px;
}}
button,input,select,textarea {{ font:inherit; }}
.app {{ min-height:100vh; display:grid; grid-template-rows:auto 1fr auto; }}
.top {{
  display:flex; align-items:center; gap:16px; padding:13px 18px;
  background:var(--panel); border-bottom:1px solid var(--line);
}}
h1 {{ margin:0; color:var(--brand); font-size:21px; }}
.top-note {{ color:var(--muted); font-size:12px; flex:1; }}
.workspace {{ min-height:0; display:grid; grid-template-columns:290px 1fr; }}
aside {{
  overflow:auto; background:var(--panel); border-right:1px solid var(--line);
  padding:12px; position:sticky; top:0; height:calc(100vh - 126px);
}}
.side-search {{ width:100%; margin-bottom:9px; }}
.grade-row {{ display:grid; grid-template-columns:repeat(2,1fr); gap:6px; margin-bottom:10px; }}
.grade-btn {{
  border:1px solid var(--line); background:white; border-radius:5px;
  padding:6px 8px; cursor:pointer;
}}
.grade-btn.active {{ background:var(--brand); color:white; border-color:var(--brand); }}
.tree {{ display:flex; flex-direction:column; gap:4px; }}
.tree-btn {{
  width:100%; display:flex; justify-content:space-between; gap:8px;
  border:0; background:transparent; text-align:left; padding:7px 8px;
  border-radius:5px; cursor:pointer; color:var(--ink);
}}
.tree-btn:hover,.tree-btn.active {{ background:#efe5d7; color:var(--brand); }}
.tree-root {{ font-weight:700; background:#eee8dd; }}
.count {{ color:var(--muted); font-variant-numeric:tabular-nums; }}
main {{ min-width:0; padding:0 15px 18px; }}
.content-head {{
  display:flex; gap:10px; align-items:center; flex-wrap:wrap;
  padding:11px 2px; border-bottom:1px solid var(--line);
  position:sticky; top:0; z-index:3; background:var(--paper);
}}
.content-title {{ font-weight:700; font-size:17px; color:var(--brand2); }}
.content-meta {{ color:var(--muted); font-size:12px; }}
.spacer {{ flex:1; }}
input[type=search],select,textarea {{
  background:white; border:1px solid #bdb4a5; border-radius:5px;
  padding:7px 9px; color:var(--ink);
}}
.btn {{
  border:1px solid #bdb4a5; background:white; color:var(--ink);
  border-radius:5px; padding:6px 11px; cursor:pointer;
}}
.btn:hover {{ background:#f1e9dc; }}
.btn.primary {{ background:var(--brand); border-color:var(--brand); color:white; }}
.btn.primary:hover {{ background:var(--brand2); }}
.list {{ padding-top:10px; }}
.kind-section {{ margin:15px 0 20px; }}
.kind-title {{
  display:flex; gap:8px; align-items:center; padding:7px 10px;
  background:#eee8dd; color:var(--brand2); border-radius:5px;
  font-weight:700;
}}
.kind-title .skill-note {{
  font-size:11px; font-weight:400; color:#7a5f2b; background:var(--skill);
  border-radius:999px; padding:2px 7px;
}}
.items {{ display:grid; gap:5px; margin-top:6px; }}
.item {{
  display:grid; grid-template-columns:25px minmax(200px,1.2fr) 100px 170px auto;
  gap:9px; align-items:center; background:var(--panel);
  border:1px solid var(--line); border-radius:6px; padding:8px 10px;
  cursor:pointer;
}}
.item:hover {{ border-color:#b99a7e; }}
.item.checked {{ background:var(--selected); border-color:#9cb88a; }}
.item input {{ width:18px; height:18px; accent-color:var(--brand); }}
.name {{ font-weight:700; }}
.name-en {{ color:var(--muted); font-size:11px; margin-top:2px; }}
.badge {{
  display:inline-block; border-radius:999px; padding:2px 7px;
  font-size:11px; white-space:nowrap;
}}
.grade-普通 {{ background:var(--normal); }}
.grade-扩展 {{ background:var(--exceptional); }}
.grade-精华 {{ background:var(--elite); }}
.skill-badge {{ background:var(--skill); color:#7a5f2b; }}
.meta {{ color:var(--muted); font-size:12px; line-height:1.5; }}
.footer {{
  position:sticky; bottom:0; z-index:5; background:var(--panel);
  border-top:1px solid var(--line); padding:10px 16px;
  display:grid; gap:8px;
}}
.footer-row {{ display:flex; gap:8px; align-items:center; flex-wrap:wrap; }}
.status {{ color:var(--muted); font-size:12px; }}
.output {{ display:none; gap:8px; }}
.output.visible {{ display:flex; flex-direction:column; }}
textarea {{ width:100%; min-height:160px; resize:vertical; font-family:Consolas,monospace; font-size:12px; }}
.empty {{ color:var(--muted); text-align:center; padding:50px; }}
@media(max-width:900px) {{
  .workspace {{ grid-template-columns:220px 1fr; }}
  .item {{ grid-template-columns:24px 1fr auto; }}
  .item .meta {{ display:none; }}
}}
@media(max-width:620px) {{
  .workspace {{ grid-template-columns:1fr; }}
  aside {{ position:static; height:auto; max-height:300px; border-right:0; border-bottom:1px solid var(--line); }}
}}
</style>
</head>
<body>
<div class="app">
  <header class="top">
    <h1>{title}</h1>
    <div class="top-note">
      弓和长柄武器已单独处理，不重复列入。勾选你认为值得接入查询的底材；
      未勾选的将来统一归入“其他”。
    </div>
    <div id="stats" class="status"></div>
  </header>
  <div class="workspace">
    <aside>
      <input id="search" class="side-search" type="search" placeholder="搜索中文名或英文名">
      <div class="grade-row" id="grades">
        <button class="grade-btn active" data-grade="">全部品质</button>
        <button class="grade-btn" data-grade="普通">普通</button>
        <button class="grade-btn" data-grade="扩展">扩展</button>
        <button class="grade-btn" data-grade="精华">精华</button>
      </div>
      <nav id="tree" class="tree"></nav>
    </aside>
    <main>
      <div class="content-head">
        <div id="title" class="content-title">全部待选底材</div>
        <div id="meta" class="content-meta"></div>
        <div class="spacer"></div>
        <button id="selectVisible" class="btn">勾选当前列表</button>
        <button id="clearVisible" class="btn">取消当前列表</button>
      </div>
      <div id="list" class="list"></div>
    </main>
  </div>
  <footer class="footer">
    <div class="footer-row">
      <strong>已勾选 <span id="selectedCount">0</span> 类底材</strong>
      <span class="status">技能型：{html.escape("、".join(sorted(SKILL_KINDS)))}；其他：{html.escape("、".join(sorted(EXCLUDED_KINDS)))}已排除。</span>
      <div class="spacer"></div>
      <button id="exportButton" class="btn primary">导出勾选清单</button>
    </div>
    <div id="output" class="output">
      <div class="footer-row">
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
const KINDS = {kinds};
const PROCESSED = {processed};
const SKILL_KINDS = new Set({skill_kinds});
const state = {{
  category: "",
  grade: "",
  search: "",
  selected: new Set()
}};
try {{
  const saved = JSON.parse(localStorage.getItem("d2r-weapon-base-review-v1") || "{{}}");
  if (Array.isArray(saved.selected)) state.selected = new Set(saved.selected);
}} catch (_) {{}}
const by = id => document.getElementById(id);
const save = () => localStorage.setItem(
  "d2r-weapon-base-review-v1",
  JSON.stringify({{selected:[...state.selected]}})
);
const filtered = () => ITEMS.filter(item =>
  (!state.category || item.kind === state.category) &&
  (!state.grade || item.grade === state.grade) &&
  (!state.search || (
    item.name + " " + item.nameEn + " " + item.nameTw + " " + item.kind
  ).toLowerCase().includes(state.search))
);

function buildTree() {{
  const tree = by("tree");
  tree.innerHTML = "";
  const all = document.createElement("button");
  all.className = "tree-btn tree-root" + (!state.category ? " active" : "");
  all.innerHTML = `<span>全部待选底材</span><span class="count">${{ITEMS.length}}</span>`;
  all.onclick = () => {{ state.category=""; buildTree(); render(); }};
  tree.appendChild(all);
  for (const kind of KINDS) {{
    const count = ITEMS.filter(item => item.kind === kind).length;
    const btn = document.createElement("button");
    btn.className = "tree-btn" + (state.category === kind ? " active" : "");
    btn.innerHTML = `<span>${{escapeHtml(kind)}}${{SKILL_KINDS.has(kind) ? " · 技能" : ""}}</span><span class="count">${{count}}</span>`;
    btn.onclick = () => {{ state.category=kind; buildTree(); render(); }};
    tree.appendChild(btn);
  }}
}}

function escapeHtml(value) {{
  return String(value).replace(/[&<>"']/g, ch => ({{
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#039;"
  }})[ch]);
}}

function itemRow(item) {{
  const label = document.createElement("label");
  label.className = "item" + (state.selected.has(item.id) ? " checked" : "");
  label.innerHTML = `
    <input type="checkbox" ${{state.selected.has(item.id) ? "checked" : ""}}>
    <div>
      <div class="name">${{escapeHtml(item.name)}}</div>
      <div class="name-en">${{escapeHtml(item.nameEn)}}</div>
    </div>
    <div><span class="badge grade-${{item.grade}}">${{item.grade}}</span></div>
    <div class="meta">力量 ${{item.strength}} / 敏捷 ${{item.dexterity}}<br>最大 ${{item.maxSockets}} 孔</div>
    <div>${{item.skill ? '<span class="badge skill-badge">可能出职业技能</span>' : ""}}</div>`;
  label.querySelector("input").addEventListener("change", event => {{
    if (event.target.checked) state.selected.add(item.id);
    else state.selected.delete(item.id);
    label.classList.toggle("checked", event.target.checked);
    save();
    updateCounts();
  }});
  return label;
}}

function render() {{
  const items = filtered();
  by("title").textContent = state.category || "全部待选底材";
  by("meta").textContent = `${{items.length}} 类 · 已勾选 ${{state.selected.size}} 类`;
  const list = by("list");
  list.innerHTML = "";
  if (!items.length) {{
    list.innerHTML = '<div class="empty">没有符合条件的底材。</div>';
  }} else {{
    const groups = new Map();
    for (const item of items) {{
      if (!groups.has(item.kind)) groups.set(item.kind, []);
      groups.get(item.kind).push(item);
    }}
    for (const [kind, rows] of groups) {{
      const section = document.createElement("section");
      section.className = "kind-section";
      section.innerHTML = `<div class="kind-title"><span>${{escapeHtml(kind)}}</span><span class="count">${{rows.length}} 类</span>${{SKILL_KINDS.has(kind) ? '<span class="skill-note">可能有技能等级</span>' : ""}}</div>`;
      const box = document.createElement("div");
      box.className = "items";
      for (const item of rows) box.appendChild(itemRow(item));
      section.appendChild(box);
      list.appendChild(section);
    }}
  }}
  updateCounts();
}}

function updateCounts() {{
  by("selectedCount").textContent = state.selected.size;
  by("stats").textContent = `待选 ${{ITEMS.length}} 类 · 已勾选 ${{state.selected.size}} 类`;
}}

by("search").addEventListener("input", event => {{
  state.search = event.target.value.trim().toLowerCase();
  render();
}});
for (const btn of document.querySelectorAll(".grade-btn")) {{
  btn.onclick = () => {{
    state.grade = btn.dataset.grade;
    for (const other of document.querySelectorAll(".grade-btn")) other.classList.toggle("active", other === btn);
    render();
  }};
}}
by("selectVisible").onclick = () => {{
  for (const item of filtered()) state.selected.add(item.id);
  save(); render();
}};
by("clearVisible").onclick = () => {{
  for (const item of filtered()) state.selected.delete(item.id);
  save(); render();
}};
by("exportButton").onclick = () => {{
  const groups = new Map(KINDS.map(kind => [kind, []]));
  for (const item of ITEMS) {{
    if (state.selected.has(item.id)) groups.get(item.kind).push(item);
  }}
  const lines = ["D2R 白色武器底材白名单", ""];
  for (const kind of KINDS) {{
    const rows = groups.get(kind);
    if (!rows.length) continue;
    lines.push(`【${{kind}}】`);
    for (const item of rows) lines.push(`- ${{item.name}} [${{item.id}}]`);
    lines.push("");
  }}
  const text = lines.join("\\n").trim();
  by("resultText").value = text ||
    "尚未勾选任何底材。";
  by("output").classList.add("visible");
  by("outputStatus").textContent = state.selected.size
    ? "已按分类生成。"
    : "请先勾选底材。";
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
  link.download = "D2R白色武器底材白名单.txt";
  link.click();
  URL.revokeObjectURL(link.href);
}};
buildTree();
render();
</script>
</body>
</html>
"""


def main() -> int:
    data = build_data()
    if len(data) != 183:
        raise ValueError(f"expected 183 review bases, got {len(data)}")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(build_document(data), encoding="utf-8")
    print(f"items={len(data)}")
    print(f"output={OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
