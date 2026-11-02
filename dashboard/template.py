"""HTML/CSS/JS rendering for the Logos dashboard.

Self-contained, dark, no external requests (Artifact CSP-safe): all CSS and
JS are inline and the data is embedded as a JSON <script> block. ``render``
returns either a standalone document (for local viewing) or a bare fragment
(for publishing through the Artifact tool, which supplies <head>/<body>).
"""

from __future__ import annotations

import json
from typing import Any

_STYLE = """
<style>
  :root {
    --bg: #0b0f14; --panel: #121821; --panel2: #0f151d; --border: #223041;
    --fg: #d7e0ea; --muted: #8595a8; --accent: #4aa8ff; --accent2: #7c5cff;
    --ok: #3fb950; --bad: #f85149; --warn: #d29922; --chip: #1b2531;
    --mono: ui-monospace, "Cascadia Code", "JetBrains Mono", Consolas, monospace;
    --sans: -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  }
  * { box-sizing: border-box; }
  body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--sans);
         font-size: 14px; line-height: 1.5; }
  .wrap { max-width: 1180px; margin: 0 auto; padding: 24px 20px 80px; }
  h1 { font-size: 22px; margin: 0 0 2px; letter-spacing: .3px; }
  h2 { font-size: 16px; margin: 28px 0 12px; color: var(--fg); }
  .sub { color: var(--muted); font-size: 13px; }
  a { color: var(--accent); }
  code, .mono { font-family: var(--mono); }

  .banner { margin-top: 16px; background: var(--panel); border: 1px solid var(--border);
            border-radius: 10px; padding: 14px 16px; display: flex; flex-wrap: wrap;
            gap: 10px 22px; align-items: center; }
  .banner .k { color: var(--muted); font-size: 12px; text-transform: uppercase; letter-spacing: .5px; }
  .banner .v { font-family: var(--mono); }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { background: var(--chip); border: 1px solid var(--border); border-radius: 20px;
          padding: 3px 11px; font-size: 12px; font-family: var(--mono); color: var(--fg); }
  .snap { color: var(--warn); font-size: 12px; margin-top: 8px; }

  .tabs { display: flex; gap: 6px; margin: 22px 0 6px; border-bottom: 1px solid var(--border); }
  .tab { padding: 9px 16px; cursor: pointer; color: var(--muted); border: 1px solid transparent;
         border-bottom: none; border-radius: 8px 8px 0 0; font-weight: 600; }
  .tab:hover { color: var(--fg); }
  .tab.active { color: var(--fg); background: var(--panel); border-color: var(--border); }
  .view { display: none; } .view.active { display: block; }

  .toolbar { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin: 14px 0; }
  .filter { background: var(--chip); border: 1px solid var(--border); color: var(--muted);
            border-radius: 16px; padding: 4px 12px; cursor: pointer; font-size: 12px; }
  .filter.active { color: var(--fg); border-color: var(--accent); }

  .card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
          margin-bottom: 10px; overflow: hidden; }
  .card-head { display: flex; align-items: center; gap: 12px; padding: 12px 14px; cursor: pointer; }
  .card-head:hover { background: var(--panel2); }
  .q { font-weight: 600; flex: 1; }
  .badge { font-size: 11px; font-weight: 700; padding: 2px 9px; border-radius: 6px; letter-spacing: .4px; }
  .badge.match { background: rgba(63,185,80,.15); color: var(--ok); border: 1px solid rgba(63,185,80,.35); }
  .badge.mismatch { background: rgba(248,81,73,.15); color: var(--bad); border: 1px solid rgba(248,81,73,.4); }
  .flag { font-size: 11px; padding: 2px 8px; border-radius: 6px; font-family: var(--mono);
          background: var(--chip); border: 1px solid var(--border); color: var(--muted); }
  .flag.agreement { color: var(--ok); } .flag.disagreement { color: var(--warn); }
  .flag.uncertain { color: var(--accent); } .flag.ungrounded { color: var(--muted); }
  .dom { font-size: 11px; color: var(--muted); font-family: var(--mono); }
  .card-body { display: none; padding: 4px 14px 14px; border-top: 1px solid var(--border); }
  .card.open .card-body { display: block; }
  .kv { color: var(--muted); } .kv b { color: var(--fg); font-weight: 600; }
  .answer { margin: 8px 0; padding: 8px 10px; background: var(--panel2); border-radius: 8px;
            border-left: 3px solid var(--accent); font-size: 13px; }

  .steps { margin-top: 10px; }
  .step { display: flex; gap: 10px; padding: 6px 0; border-top: 1px dashed var(--border); font-size: 13px; }
  .step:first-child { border-top: none; }
  .stepname { font-family: var(--mono); font-size: 11px; min-width: 74px; padding: 1px 7px; height: fit-content;
              border-radius: 5px; background: var(--chip); border: 1px solid var(--border); text-align: center; }
  .stepname.bad { color: var(--bad); border-color: rgba(248,81,73,.4); }
  .stepmain { flex: 1; }
  .dur { color: var(--muted); font-size: 11px; font-family: var(--mono); }
  details.detail { margin-top: 4px; }
  details.detail summary { cursor: pointer; color: var(--muted); font-size: 12px; }
  pre { background: #0a0e13; border: 1px solid var(--border); border-radius: 8px; padding: 10px;
        overflow-x: auto; font-family: var(--mono); font-size: 12px; color: #b8c4d2; margin: 6px 0 0; }

  .tree ul { list-style: none; margin: 0; padding-left: 18px; border-left: 1px solid var(--border); }
  .tree > ul { padding-left: 0; border-left: none; }
  .node { padding: 3px 0; }
  .node .row { display: inline-flex; align-items: center; gap: 8px; cursor: pointer; padding: 2px 6px;
               border-radius: 6px; }
  .node .row:hover { background: var(--panel2); }
  .tw { color: var(--muted); width: 12px; display: inline-block; }
  .clabel { font-weight: 600; } .cid { font-family: var(--mono); font-size: 12px; color: var(--muted); }
  .count { font-size: 11px; font-family: var(--mono); color: var(--accent); background: var(--chip);
           border: 1px solid var(--border); border-radius: 12px; padding: 1px 8px; }
  .ent-list { padding: 4px 0 4px 26px; display: none; }
  .ent-list.open { display: block; }
  .ent { display: inline-block; font-family: var(--mono); font-size: 12px; margin: 2px 6px 2px 0;
         padding: 1px 8px; border-radius: 12px; background: var(--chip); border: 1px solid var(--border); }
  .ent.exc { color: var(--warn); border-color: rgba(210,153,34,.45); }

  .rules-grid { display: grid; grid-template-columns: 1fr; gap: 8px; }
  .rule { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 12px 14px; }
  .rule .rid { font-family: var(--mono); font-weight: 700; color: var(--accent2); }
  .rule .impl { font-family: var(--mono); font-size: 13px; margin: 4px 0; }
  .rule .desc { color: var(--muted); font-size: 12px; }
  .rule .exc-row { margin-top: 6px; }

  .grid2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  @media (max-width: 820px) { .grid2 { grid-template-columns: 1fr; } }
  .panel { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; padding: 14px; }
  .panel h3 { margin: 0 0 4px; font-size: 14px; } .panel .sub { margin-bottom: 8px; }
  .legend { display: flex; gap: 16px; flex-wrap: wrap; font-size: 12px; color: var(--muted); margin-top: 6px; }
  .dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 5px; vertical-align: middle; }
  .stat { display: flex; justify-content: space-between; padding: 4px 0; border-top: 1px dashed var(--border); }
  .stat:first-child { border-top: none; } .stat b { font-family: var(--mono); }
  .bar-row { display: flex; align-items: center; gap: 10px; margin: 6px 0; font-size: 12px; }
  .bar-label { width: 130px; color: var(--muted); font-family: var(--mono); }
  .bar-track { flex: 1; height: 14px; background: var(--panel2); border-radius: 7px; overflow: hidden;
               border: 1px solid var(--border); }
  .bar-fill { height: 100%; background: linear-gradient(90deg, var(--accent), var(--accent2)); }
  .bar-val { width: 44px; text-align: right; font-family: var(--mono); }
  .notice { background: rgba(210,153,34,.08); border: 1px solid rgba(210,153,34,.35); color: var(--warn);
            border-radius: 10px; padding: 14px 16px; }
  svg text { fill: var(--muted); font-family: var(--mono); font-size: 10px; }
  .axis { stroke: var(--border); stroke-width: 1; }
  .thresh { stroke: var(--warn); stroke-width: 1; stroke-dasharray: 4 4; }
</style>
"""

_BODY = """
<div class="wrap">
  <h1>Logos &mdash; Pipeline Dashboard</h1>
  <div class="sub">Visual validation of the neuro-symbolic self-checking loop: NL question &rarr; parse &rarr; ground &rarr; Clingo &rarr; LNN &rarr; reconcile.</div>
  <div id="banner"></div>

  <div class="tabs">
    <div class="tab active" data-view="tests">Tests &amp; Traces</div>
    <div class="tab" data-view="tax">Taxonomy</div>
    <div class="tab" data-view="lnn">LNN Uncertainty</div>
  </div>

  <div class="view active" id="view-tests">
    <div class="toolbar" id="test-filters"></div>
    <div id="test-list"></div>
  </div>

  <div class="view" id="view-tax">
    <h2>Concept taxonomy <span class="sub">&mdash; click a node to expand; counts are direct / subtree entities</span></h2>
    <div class="tree" id="tree"></div>
    <h2>Defeasible rules <span class="sub">&mdash; default fires for the antecedent class unless an entity carries the ab-marker (highlighted)</span></h2>
    <div class="rules-grid" id="rules"></div>
  </div>

  <div class="view" id="view-lnn"></div>
</div>
"""


def _script(data_json: str) -> str:
    return (
        '<script id="dash-data" type="application/json">'
        + data_json
        + "</script>\n<script>\n"
        + _JS
        + "\n</script>"
    )


_JS = r"""
const DATA = JSON.parse(document.getElementById('dash-data').textContent);
const $ = (s, r=document) => r.querySelector(s);
const el = (t, c, txt) => { const e = document.createElement(t); if (c) e.className = c;
  if (txt != null) e.textContent = txt; return e; };
const esc = s => (s==null? '' : String(s));

// --- Banner ---------------------------------------------------------------
(function(){
  const m = DATA.meta, c = m.counts;
  const b = $('#banner'); b.className = 'banner';
  const add = (k, v, mono=true) => {
    const w = el('div'); w.appendChild(el('div','k',k));
    const val = el('div', mono?'v':'', v); b.appendChild(w); w.appendChild(val);
  };
  add('KG hash', m.kg_hash);
  add('Generated', m.generated_at);
  const ts = DATA.test_summary;
  add('Expected-state checks', ts.matched + ' / ' + ts.total + ' matched');
  add('LNN', m.lnn_available ? 'trained' : 'not installed');
  const chipsWrap = el('div'); chipsWrap.appendChild(el('div','k','KG size'));
  const chips = el('div','chips');
  [['concepts',c.concepts],['properties',c.properties],['entities',c.entities],
   ['rules',c.rules],['sources',c.sources],['assertions',c.assertions],
   ['evidence',c.evidence],['source versions',c.source_versions],
   ['revisions',c.revisions]].forEach(([k,v]) =>
     chips.appendChild(el('span','chip', v+' '+k)));
  chipsWrap.appendChild(chips); b.appendChild(chipsWrap);
  const snap = el('div','snap', '⚠ Static snapshot for KG hash ' + m.kg_hash +
    '. Regenerate after any YAML change with:  ' + m.regen_command);
  snap.style.flexBasis = '100%'; b.appendChild(snap);
})();

// --- Tabs -----------------------------------------------------------------
document.querySelectorAll('.tab').forEach(t => t.addEventListener('click', () => {
  document.querySelectorAll('.tab').forEach(x => x.classList.remove('active'));
  document.querySelectorAll('.view').forEach(x => x.classList.remove('active'));
  t.classList.add('active');
  $('#view-' + t.dataset.view).classList.add('active');
}));

// --- Tests & traces -------------------------------------------------------
(function(){
  const traces = DATA.traces;
  const domains = ['all', ...Array.from(new Set(traces.map(t => t.domain)))];
  let active = 'all';
  const filters = $('#test-filters');
  const counts = {};
  traces.forEach(t => { counts[t.domain] = (counts[t.domain]||0)+1; });
  domains.forEach(d => {
    const n = d==='all' ? traces.length : counts[d];
    const f = el('div', 'filter' + (d==='all'?' active':''), d + ' (' + n + ')');
    f.addEventListener('click', () => {
      active = d; document.querySelectorAll('.filter').forEach(x=>x.classList.remove('active'));
      f.classList.add('active'); render();
    });
    filters.appendChild(f);
  });

  const statusTxt = s => s===null ? 'ungrounded' : (s || 'unavailable');
  const holdsTxt = h => h===null ? 'null' : (h ? 'yes' : 'no');

  function card(t){
    const c = el('div','card');
    const head = el('div','card-head');
    head.appendChild(el('span','badge '+(t.matched?'match':'mismatch'), t.matched?'MATCH':'MISMATCH'));
    head.appendChild(el('span','q', t.question));
    head.appendChild(el('span','flag '+t.flag, t.flag));
    head.appendChild(el('span','dom', t.domain));
    head.addEventListener('click', () => c.classList.toggle('open'));
    c.appendChild(head);

    const body = el('div','card-body');
    const meta = el('div','kv');
    meta.innerHTML = 'expected truth status <b>'+statusTxt(t.expected_truth_status)+'</b> &nbsp;&middot;&nbsp; actual <b>'+
      statusTxt(t.truth_status)+'</b> (holds '+holdsTxt(t.holds)+') &nbsp;&middot;&nbsp; entity <b>'+esc(t.parsed_entity)+
      '</b> &nbsp;&middot;&nbsp; predicate <b>'+esc(t.parsed_predicate)+'</b>' +
      (t.lnn? ' &nbsp;&middot;&nbsp; LNN P='+t.lnn.p.toFixed(2)+' σ='+t.lnn.sigma.toFixed(2) : '');
    body.appendChild(meta);
    if (t.note) { const nn = el('div','sub'); nn.style.marginTop='4px'; nn.textContent='“'+t.note+'”'; body.appendChild(nn); }
    body.appendChild(el('div','answer', t.human_answer));

    const steps = el('div','steps');
    t.events.forEach(ev => {
      const s = el('div','step');
      s.appendChild(el('span','stepname'+(ev.ok?'':' bad'), ev.step));
      const main = el('div','stepmain');
      main.appendChild(el('div', null, ev.summary));
      if (ev.detail && Object.keys(ev.detail).length){
        const d = el('details','detail');
        d.appendChild(el('summary', null, 'detail'));
        const pre = el('pre', null, JSON.stringify(ev.detail, null, 2));
        d.appendChild(pre); main.appendChild(d);
      }
      s.appendChild(main);
      s.appendChild(el('span','dur', ev.duration_ms+' ms'));
      steps.appendChild(s);
    });
    body.appendChild(steps);
    c.appendChild(body);
    return c;
  }

  function render(){
    const list = $('#test-list'); list.innerHTML='';
    traces.filter(t => active==='all' || t.domain===active).forEach(t => list.appendChild(card(t)));
  }
  render();
})();

// --- Taxonomy tree --------------------------------------------------------
(function(){
  const tax = DATA.taxonomy, C = tax.concepts;
  const tree = $('#tree');
  const rootUl = el('ul');
  tax.roots.forEach(r => rootUl.appendChild(nodeLi(r)));
  tree.appendChild(rootUl);

  function nodeLi(cid){
    const c = C[cid];
    const li = el('li','node');
    const row = el('div','row');
    const hasKids = c.children.length > 0 || (tax.entities_by_concept[cid]||[]).length > 0;
    const tw = el('span','tw', hasKids ? '▸' : '·');
    row.appendChild(tw);
    row.appendChild(el('span','clabel', c.label));
    row.appendChild(el('span','cid', cid));
    row.appendChild(el('span','count', c.direct_entities + ' / ' + c.subtree_entities));
    li.appendChild(row);

    const childUl = el('ul'); childUl.style.display = 'none';
    c.children.forEach(ch => childUl.appendChild(nodeLi(ch)));
    // direct entities of this concept
    const ents = tax.entities_by_concept[cid] || [];
    const entBox = el('div','ent-list');
    ents.forEach(e => {
      const exc = e.abnormalFor && e.abnormalFor.length;
      const tag = el('span','ent'+(exc?' exc':''), e.id + (exc? ' ⚠':''));
      if (exc) tag.title = 'exception to: ' + e.abnormalFor.join(', ');
      entBox.appendChild(tag);
    });
    li.appendChild(childUl);
    if (ents.length) li.appendChild(entBox);

    row.addEventListener('click', () => {
      const open = childUl.style.display === 'none';
      childUl.style.display = open ? 'block' : 'none';
      entBox.classList.toggle('open', open);
      tw.textContent = hasKids ? (open ? '▾' : '▸') : '·';
    });
    return li;
  }

  // Rules
  const rg = $('#rules');
  tax.rules.forEach(r => {
    const box = el('div','rule');
    box.appendChild(el('div','rid', r.id));
    const impl = el('div','impl');
    impl.innerHTML = esc(r.consequent_predicate)+'(X) &nbsp;:-&nbsp; '+esc(r.antecedent_concept)+
      '(X), <span style="color:var(--warn)">not '+esc(r.ab_marker)+'(X)</span>';
    box.appendChild(impl);
    if (r.description) box.appendChild(el('div','desc', r.description));
    const er = el('div','exc-row');
    if (r.exceptions.length){
      er.innerHTML = '<span class="sub">exceptions ('+r.exceptions.length+'): </span>';
      r.exceptions.forEach(e => er.appendChild(el('span','ent exc', e)));
    } else {
      er.innerHTML = '<span class="sub">no exceptions &mdash; default fires for every '+esc(r.antecedent_concept)+'</span>';
    }
    box.appendChild(er);
    rg.appendChild(box);
  });
})();

// --- LNN ------------------------------------------------------------------
(function(){
  const v = $('#view-lnn'); const L = DATA.lnn;
  if (!L.available){
    const n = el('div','notice');
    n.innerHTML = '<b>LNN panels unavailable.</b><br>The consistency classifier needs the '+
      '<code>lnn</code> extra (torch + ncps, ~2GB). Install it and regenerate:<br>'+
      '<code>uv sync --extra lnn &amp;&amp; '+DATA.meta.regen_command+'</code>'+
      (L.reason? '<br><span class="sub">('+esc(L.reason)+')</span>':'');
    v.appendChild(n); return;
  }
  const grid = el('div','grid2');

  // scatter panel
  const sp = el('div','panel');
  sp.appendChild(el('h3', null, 'P(consistent) vs uncertainty σ'));
  sp.appendChild(el('div','sub', 'Each point is one (entity, predicate) training sample. Colour = does the LNN agree with Clingo?'));
  sp.appendChild(scatter(L.scatter));
  const lg = el('div','legend');
  lg.innerHTML = '<span><span class="dot" style="background:#3fb950"></span>agrees with Clingo</span>'+
    '<span><span class="dot" style="background:#f85149"></span>disagrees</span>'+
    '<span><span class="dot" style="background:#8595a8"></span>x = P, y = σ, dashed = 0.5 decision line</span>';
  sp.appendChild(lg);
  grid.appendChild(sp);

  // loss curve panel
  const lp = el('div','panel');
  lp.appendChild(el('h3', null, 'Training loss'));
  lp.appendChild(el('div','sub', L.loss_history.length + ' epochs · final loss ' + L.final_loss));
  lp.appendChild(lossCurve(L.loss_history));
  grid.appendChild(lp);
  v.appendChild(grid);

  // accuracy panel
  const ap = el('div','panel'); ap.style.marginTop='18px';
  ap.appendChild(el('h3', null, 'Overfit gate — accuracy by sample kind'));
  ap.appendChild(el('div','sub','V1 success = hard-negative & positive accuracy ≥ 0.90 (the model imitates Clingo on structurally-similar cases).'));
  const order = ['positive','hard_negative','easy_negative'];
  order.forEach(k => { if (L.accuracy_by_kind[k]!=null) ap.appendChild(bar(k, L.accuracy_by_kind[k])); });
  ap.appendChild(el('div','stat')).innerHTML =
    '<span>overall train accuracy</span><b>'+L.final_train_accuracy.toFixed(3)+'</b>';
  const agree = L.scatter.filter(s=>s.agree).length;
  ap.appendChild(el('div','stat')).innerHTML =
    '<span>LNN&harr;Clingo agreement over '+L.scatter.length+' samples</span><b>'+
    (agree/L.scatter.length).toFixed(3)+'</b>';
  v.appendChild(ap);

  function bar(label, val){
    const row = el('div','bar-row');
    row.appendChild(el('div','bar-label', label));
    const track = el('div','bar-track'); const fill = el('div','bar-fill');
    fill.style.width = (val*100)+'%';
    if (val < 0.9) fill.style.background = 'linear-gradient(90deg,#d29922,#f85149)';
    track.appendChild(fill); row.appendChild(track);
    row.appendChild(el('div','bar-val', val.toFixed(3)));
    return row;
  }
})();

function scatter(pts){
  const W=520,H=360,P=38;
  const maxS = Math.max(0.05, ...pts.map(p=>p.sigma))*1.1;
  const svg = svgEl('svg',{viewBox:'0 0 '+W+' '+H, width:'100%'});
  // axes
  svg.appendChild(svgEl('line',{class:'axis',x1:P,y1:H-P,x2:W-6,y2:H-P}));
  svg.appendChild(svgEl('line',{class:'axis',x1:P,y1:6,x2:P,y2:H-P}));
  // 0.5 threshold
  const tx = P + 0.5*(W-P-6-P/2);
  svg.appendChild(svgEl('line',{class:'thresh',x1:tx,y1:6,x2:tx,y2:H-P}));
  // ticks
  [0,0.25,0.5,0.75,1].forEach(t=>{
    const x = P + t*(W-P-6-P/2);
    svg.appendChild(txt(x-6,H-P+14,t.toFixed(2)));
  });
  svg.appendChild(txt(W/2-30,H-6,'P(consistent)'));
  const yl = txt(12,H/2,'σ'); yl.setAttribute('transform','rotate(-90 12 '+(H/2)+')'); svg.appendChild(yl);
  pts.forEach(p=>{
    const x = P + p.p*(W-P-6-P/2);
    const y = (H-P) - (p.sigma/maxS)*(H-P-6);
    const c = svgEl('circle',{cx:x.toFixed(1),cy:y.toFixed(1),r:3.2,
      fill: p.agree? '#3fb950':'#f85149', 'fill-opacity':0.75, stroke:'#0b0f14','stroke-width':0.5});
    const t = svgEl('title',{}); t.textContent = p.entity+' / '+p.predicate+'  ['+p.kind+
      ']  P='+p.p.toFixed(2)+' σ='+p.sigma.toFixed(2);
    c.appendChild(t); svg.appendChild(c);
  });
  return svg;
}

function lossCurve(hist){
  const W=520,H=360,P=40;
  const n=hist.length, mx=Math.max(...hist), mn=Math.min(...hist);
  const svg = svgEl('svg',{viewBox:'0 0 '+W+' '+H, width:'100%'});
  svg.appendChild(svgEl('line',{class:'axis',x1:P,y1:H-P,x2:W-6,y2:H-P}));
  svg.appendChild(svgEl('line',{class:'axis',x1:P,y1:6,x2:P,y2:H-P}));
  const xf = i => P + (n<=1?0:i/(n-1))*(W-P-6);
  const yf = v => (H-P) - ((v-mn)/((mx-mn)||1))*(H-P-6);
  let d='';
  hist.forEach((v,i)=>{ d += (i? 'L':'M') + xf(i).toFixed(1) + ' ' + yf(v).toFixed(1) + ' '; });
  svg.appendChild(svgEl('path',{d:d, fill:'none', stroke:'#4aa8ff','stroke-width':1.8}));
  svg.appendChild(txt(P-34,yf(mx)+3,mx.toFixed(2)));
  svg.appendChild(txt(P-34,yf(mn)+3,mn.toFixed(2)));
  svg.appendChild(txt(W/2-14,H-8,'epoch'));
  return svg;
}

function svgEl(tag, attrs){
  const e = document.createElementNS('http://www.w3.org/2000/svg', tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]);
  return e;
}
function txt(x,y,s){ const t=svgEl('text',{x:x,y:y}); t.textContent=s; return t; }
"""


def render(data: dict[str, Any], *, standalone: bool) -> str:
    data_json = json.dumps(data, ensure_ascii=False, default=str).replace("</", "<\\/")
    fragment = _STYLE + _BODY + _script(data_json)
    if not standalone:
        return fragment
    return (
        "<!doctype html>\n<html lang=\"en\">\n<head>\n"
        "<meta charset=\"utf-8\">\n"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
        "<title>Logos — Pipeline Dashboard</title>\n"
        + _STYLE
        + "</head>\n<body>\n"
        + _BODY
        + _script(data_json)
        + "\n</body>\n</html>\n"
    )
