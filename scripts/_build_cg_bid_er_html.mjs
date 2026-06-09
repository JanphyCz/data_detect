/**
 * 生成：公共资源交易中心 招/投/中标 关键业务表 ER 分析 HTML
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const EXPORT = path.join(ROOT, 'output', 'AI_ASK', '_cg_bid_probe_export.json');
const CARDS_PATH = path.join(ROOT, 'output', 'physical_mapping', 'intermediate', '00_table_semantic_cards.json');
const OUT = path.join(ROOT, 'output', 'AI_ASK', '公共资源交易中心-招投中标关键表ER分析.html');

const SOURCE_NAME = '发改-公共资源交易中心';
const SOURCE_ID = 'DS-20260413-0C11638D';

const CLASSIFICATION = {
  P0: {
    label: '核心关键业务表',
    desc: '直接承载招标、投标、中标业务事实，处于主链路枢纽位置',
    tables: [
      'CG_PROJECTINFO', 'CG_CHUBUFABAO', 'CG_BIAODUANINFO', 'CG_ZHAOBIAOGGINFO',
      'CG_ZHAOBIAOFILEBEIAN', 'CG_TOUBIAODANWEI', 'CG_KAIPINGBIAORESULT',
      'CG_CANDIDATEPUB', 'CG_ZHONGBIAOGS', 'CG_ZHONGBIAODETAIL',
      'CG_ZHONGBIAOTZS', 'CG_ZHONGBIAOJIEGUO',
    ],
  },
  P1: {
    label: '重要桥接与过程支撑表',
    desc: '标段-公告/文件/公示多对多桥接，或招标过程必备环节（资审、澄清、限价、评标）',
    tables: [
      'CG_ZBGGANDBD', 'CG_ZBFILEANDBD', 'CG_ZBGSANDBD', 'CG_GGZHONGBIAODETAIL',
      'CG_TZSZHONGBIAODETAIL', 'CG_TBBM_DANWEI_MULTI', 'CG_BIAODUANTYPE',
      'CG_ZBPROJECTPLAN', 'CG_YAOQINGINFO', 'CG_GZGONGGAO', 'CG_CHENGQING',
      'CG_ZUIGAOXIANJIA', 'CG_ZISHENWJ', 'CG_ZISHENGFILEANDBD',
      'CG_PINGWEIBEIAN', 'CG_PWBEIANANDBD', 'CG_PINGBIAOPEOPLE',
    ],
  },
  P2: {
    label: '外围与扩展表',
    desc: '权限、附件、信用、委托代理、采购计划等非招投中标主事实表',
    tables: [
      'CG_PROJECTRIGHTS', 'CG_PROJECTEXTENDINFO', 'CG_WEITUOINFO', 'CG_WEITUOANDBD',
      'CG_DAILIPEOPLE', 'CG_YICHANGBDHISTORY', 'CG_JIANSHEYEJI',
      'HUIYUAN_XINYONGPINGJIA', 'ZHGL_ATTACHINFO_HUIYUAN',
      'CG_CAIGOUJH', 'CG_CAIGOUYUGAO', 'CG_CAIGOUITEM',
    ],
  },
};

const LLM_REASONS = {
  CG_PROJECTINFO: '表名含 PROJECT；中文「项目信息表」；逻辑主键 projectguid；多条业务链经 projectguid 汇聚，为招投中标顶层实体。',
  CG_CHUBUFABAO: '中文「初步发包方案表」；含 fabaoguid 逻辑主键；字段含招标代理、建设单位；语义卡生命周期=立项审批-项目招投标。',
  CG_BIAODUANINFO: '中文「标段信息表」；逻辑主键 biaoduanguid；探查显示最多外键字段指向本表，为招投中标枢纽实体。',
  CG_ZHAOBIAOGGINFO: '中文「招标公告信息表」；含公告标题、保证金、项目地址等招标公告核心字段；business_role=项目主体招/投/中标。',
  CG_ZHAOBIAOFILEBEIAN: '中文「招标文件备案表」；beianguid 为主键；关联 fabaoguid/projectguid，承载招标文件法定备案环节。',
  CG_TOUBIAODANWEI: '中文「投标单位表」；约629万行（语义卡）；字段含报名回执、保证金缴纳码、资审排名——典型投标事实表（本次未做表级探查）。',
  CG_KAIPINGBIAORESULT: '中文「标段开评标结果表」；关联 biaoduanguid；名称与字段直指开标/评标结果节点。',
  CG_CANDIDATEPUB: '中文「中标侯选人公示表」；关联 fabaoguid/bidsectionguid；属中标前公示法定环节。',
  CG_ZHONGBIAOGS: '中文「中标公示」；gonggaoguid 逻辑主键；与标段桥表 CG_ZBGSANDBD 配套。',
  CG_ZHONGBIAODETAIL: '中文「建设工程中标单位明细」；含 biaoduanguid/danweiguid/gonggaoguid，记录中标单位与金额。',
  CG_ZHONGBIAOTZS: '中文「中标通知书表」；关联 biaoduanguid、中标单位 guid，为中标法律文书载体。',
  CG_ZHONGBIAOJIEGUO: '中文「中标结果」；名称直指业务终点；关联标段与项目。',
  CG_ZBGGANDBD: '中文「招标公告和标段对应表」；M:N 桥接公告与标段，避免公告-标段扇出。',
  CG_ZBFILEANDBD: '中文「招标文件和标段对应表」；连接 beianguid 与 biaoduanguid。',
  CG_ZBGSANDBD: '中文「中标公示对应标段表」；连接中标公示与标段。',
  CG_GGZHONGBIAODETAIL: '中文「中标单位明细关联公告表」；细化公示维度中标明细。',
  CG_TZSZHONGBIAODETAIL: '中文「中标单位明细关联通知书表」；通知书与中标单位明细关联。',
  CG_TBBM_DANWEI_MULTI: '中文「联合体报名单位列表」；投标阶段联合体成员明细。',
  CG_BIAODUANTYPE: '中文「建设工程标段报名类型表」；投标报名类型配置，服务投标环节。',
  CG_ZBPROJECTPLAN: '中文「招标项目计划」；招标进度计划节点。',
  CG_YAOQINGINFO: '中文「邀请招标信息表」；邀请招标方式专用。',
  CG_GZGONGGAO: '中文「建设工程更正公告」；招标公告更正/变更。',
  CG_CHENGQING: '中文「招标文件澄清备案表」；澄清文件法定备案。',
  CG_ZUIGAOXIANJIA: '中文「最高限价备案表」；招标控制价备案。',
  CG_ZISHENWJ: '中文「资审文件表」；资格预审文件。',
  CG_ZISHENGFILEANDBD: '中文「资审文件和标段」；资审文件-标段桥接。',
  CG_PINGWEIBEIAN: '中文「评委备案表」；评标委员会备案（注：语义卡另标施工许可，以表名+字段为准）。',
  CG_PWBEIANANDBD: '中文「评委备案和标段对应」；评委与标段 M:N。',
  CG_PINGBIAOPEOPLE: '中文「评标人员」；评标人员明细。',
  CG_PROJECTRIGHTS: '中文「项目权限表」；单位-项目权限，非招投中标业务事实。',
  CG_PROJECTEXTENDINFO: '中文「项目信息扩展表」；扩展属性。',
  CG_WEITUOINFO: '中文「委托代理信息表」；招标代理委托。',
  CG_WEITUOANDBD: '中文「委托和标段对应」；委托-标段桥接。',
  CG_DAILIPEOPLE: '中文「委托代理人员」；代理人员名册，非标段主事实。',
  CG_YICHANGBDHISTORY: '中文「异常情况处理历史」；流标/废标等异常处置记录。',
  CG_JIANSHEYEJI: '中文「建设单位业绩」；主体业绩材料。',
  HUIYUAN_XINYONGPINGJIA: '中文「信用评价信息」；会员信用，辅助审查。',
  ZHGL_ATTACHINFO_HUIYUAN: '中文「附件关联表_会员」；通用附件，非业务主链。',
  CG_CAIGOUJH: '中文「采购计划表」；政府采购计划域，与建设工程标段链并行。',
  CG_CAIGOUYUGAO: '中文「采购预告表」；采购预告，偏前期采购。',
  CG_CAIGOUITEM: '中文「采购清单」；采购条目清单，可关联标段但属采购子域。',
};

function loadCards() {
  const raw = JSON.parse(fs.readFileSync(CARDS_PATH, 'utf8'));
  const map = {};
  for (const c of Object.values(raw)) {
    if (c.source_id === SOURCE_ID) map[c.table_name.toLowerCase()] = c;
  }
  return map;
}

function summarizeFields(fields, tableName) {
  const tn = tableName.toLowerCase();
  const rows = fields.filter((f) => f.table_name.toLowerCase() === tn);
  const fk = rows.filter((f) => (f.result_sub_type || '').includes('FOREIGN_KEY')).map((f) => f.field_name);
  const pk = rows.filter((f) => (f.result_sub_type || '').includes('PRIMARY_KEY') || f.physical_pk_flag).map((f) => f.field_name);
  return { fk: [...new Set(fk)], pk: [...new Set(pk)], fieldCount: rows.length };
}

function inferEdges(fields) {
  const hubs = {
    cg_biaoduaninfo: 'biaoduanguid',
    cg_projectinfo: 'projectguid',
    cg_chubufabao: 'fabaoguid',
    cg_zhaobiaogginfo: 'gonggaoguid',
    cg_zhaobiaofilebeian: 'beianguid',
  };
  const edges = [];
  const byTable = {};
  for (const f of fields) {
    (byTable[f.table_name.toLowerCase()] ||= []).push(f.field_name.toLowerCase());
  }
  for (const [src, cols] of Object.entries(byTable)) {
    for (const [tgt, key] of Object.entries(hubs)) {
      if (src === tgt) continue;
      if (cols.includes(key)) edges.push({ src, tgt, key });
    }
  }
  const seen = new Set();
  return edges.filter((e) => {
    const k = `${e.src}|${e.key}|${e.tgt}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

function esc(s) {
  return String(s ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

function buildEvidenceRow(name, probe, cards, fields) {
  const key = name.toLowerCase();
  const tl = probe.table_level.find((t) => t.table_name.toLowerCase() === key);
  const card = cards[key];
  const sf = summarizeFields(fields, name);
  const probed = !!tl;
  return {
    name,
    cn: tl?.table_name_cn || card?.table_name_cn || '—',
    rows: tl?.row_count ?? card?.row_count ?? '—',
    lifecycle: card?.lifecycle || '—',
    businessRole: card?.business_role || '—',
    logicalPk: tl?.logical_primary_keys ? JSON.parse(tl.logical_primary_keys) : sf.pk,
    fkFields: sf.fk.slice(0, 6),
    fieldSamples: (card?.field_samples || []).slice(0, 4),
    probed,
    llm: LLM_REASONS[name] || '—',
  };
}

function main() {
  const probe = JSON.parse(fs.readFileSync(EXPORT, 'utf8'));
  const cards = loadCards();
  const edges = inferEdges(probe.fields);

  const allTables = [...CLASSIFICATION.P0.tables, ...CLASSIFICATION.P1.tables, ...CLASSIFICATION.P2.tables];
  const evidence = Object.fromEntries(
    allTables.map((t) => [t, buildEvidenceRow(t, probe, cards, probe.fields)])
  );

  const p0Rows = CLASSIFICATION.P0.tables.map((t) => evidence[t]);
  const p1Rows = CLASSIFICATION.P1.tables.map((t) => evidence[t]);
  const p2Rows = CLASSIFICATION.P2.tables.map((t) => evidence[t]);

  const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>${esc(SOURCE_NAME)} — 招/投/中标关键业务表 ER 分析</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.0/dist/mermaid.min.js"></script>
<style>
:root{--bg:#f8fafc;--card:#fff;--text:#1e293b;--muted:#64748b;--border:#e2e8f0;--p0:#1d4ed8;--p0bg:#dbeafe;--p1:#7c3aed;--p1bg:#ede9fe;--p2:#64748b;--p2bg:#f1f5f9;--accent:#2563eb}
*{box-sizing:border-box}body{margin:0;font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;background:var(--bg);color:var(--text);line-height:1.55}
header{background:linear-gradient(135deg,#0f766e,#2563eb);color:#fff;padding:1.75rem 2rem}
header h1{margin:0 0 .4rem;font-size:1.5rem}header p{margin:0;opacity:.92;font-size:.9rem}
main{max-width:1280px;margin:0 auto;padding:1.5rem 2rem 3rem}
section{background:var(--card);border:1px solid var(--border);border-radius:10px;padding:1.25rem 1.5rem;margin-bottom:1.25rem;box-shadow:0 1px 3px rgba(0,0,0,.04)}
h2{margin:0 0 .75rem;font-size:1.2rem;border-bottom:2px solid #e2e8f0;padding-bottom:.4rem}
h3{margin:1rem 0 .5rem;font-size:1rem;color:#334155}
.note{background:#f0fdf4;border-left:4px solid #10b981;padding:.65rem .9rem;font-size:.85rem;border-radius:0 6px 6px 0;margin-bottom:.75rem}
.warn{background:#fffbeb;border-left:4px solid #f59e0b;padding:.65rem .9rem;font-size:.85rem;border-radius:0 6px 6px 0;margin-bottom:.75rem}
.stats{display:flex;flex-wrap:wrap;gap:.75rem;margin:.75rem 0}
.stat{background:#f8fafc;border:1px solid var(--border);border-radius:8px;padding:.5rem .85rem;font-size:.85rem}
.stat b{font-size:1.1rem;color:var(--accent)}
table{width:100%;border-collapse:collapse;font-size:.8rem;margin:.5rem 0}
th,td{border:1px solid var(--border);padding:.4rem .55rem;text-align:left;vertical-align:top}
th{background:#f1f5f9}
tr:nth-child(even){background:#fafbfc}
code{background:#f1f5f9;padding:.1em .35em;border-radius:3px;font-size:.78em}
.badge{display:inline-block;padding:.1em .45em;border-radius:4px;font-size:.7rem;font-weight:600}
.b-p0{background:var(--p0bg);color:var(--p0)}.b-p1{background:var(--p1bg);color:var(--p1)}.b-p2{background:var(--p2bg);color:var(--p2)}
.evidence-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:.75rem}
.ev-card{border:1px solid var(--border);border-radius:8px;padding:.75rem;font-size:.8rem}
.ev-card h4{margin:0 0 .35rem;font-family:Consolas,monospace;font-size:.82rem}
.ev-card .cn{font-weight:600;margin-bottom:.35rem}
.ev-card ul{margin:.35rem 0;padding-left:1.1rem}
.diagram-wrap{overflow:auto;padding:1rem;background:#fafbfc;border-radius:8px;border:1px solid var(--border);margin:.75rem 0}
.mermaid{display:flex;justify-content:center;min-width:min-content}
footer{text-align:center;color:var(--muted);font-size:.75rem;padding:1rem}
@media print{header{print-color-adjust:exact;-webkit-print-color-adjust:exact}}
</style>
</head>
<body>
<header>
  <h1>${esc(SOURCE_NAME)} — 项目招标/投标/中标关键业务表分析</h1>
  <p>数据源 ID：${SOURCE_ID} · 范围 ${allTables.length} 张表 · 探查库表级记录 ${probe.table_level.length} 张 · 推断关联边 ${edges.length} 条</p>
</header>
<main>

<section>
  <h2>1. 分析结论摘要</h2>
  <div class="note">判定依据：表名/中文名语义、语义卡 business_role 与 lifecycle、代码探查逻辑主外键字段、字段中文注释样本、表间同名字段（*guid）汇聚关系。表级 AI 分析报告（analysis_report）在本批表中多为空，故以规则语义卡 + 探查子类型为主证据。</div>
  ${probe.missing_in_catalog.length ? `<div class="warn">未纳入表级探查（仅有语义卡/元数据）：${probe.missing_in_catalog.map(esc).join('、')}。其中 <code>CG_TOUBIAODANWEI</code> 约 629 万行，仍判定为<strong>投标阶段核心表</strong>。</div>` : ''}
  <div class="stats">
    <div class="stat"><b>${CLASSIFICATION.P0.tables.length}</b> 张核心关键业务表</div>
    <div class="stat"><b>${CLASSIFICATION.P1.tables.length}</b> 张桥接/过程支撑表</div>
    <div class="stat"><b>${CLASSIFICATION.P2.tables.length}</b> 张外围扩展表</div>
    <div class="stat"><b>0</b> 条 table_relations 正式边（需靠字段同名推断）</div>
  </div>
  <p style="font-size:.9rem;margin:.5rem 0 0"><strong>主链路：</strong>项目（CG_PROJECTINFO）→ 发包方案（CG_CHUBUFABAO）→ 标段枢纽（CG_BIAODUANINFO）→ 招标公告/文件 → 投标单位 → 开评标 → 候选人公示 → 中标公示/明细 → 中标通知书/结果。</p>
</section>

<section>
  <h2>2. 核心关键业务表（P0）及 LLM 判定证据</h2>
  <div class="evidence-grid">
  ${p0Rows.map((r) => `
    <div class="ev-card">
      <h4>${esc(r.name)} <span class="badge b-p0">P0</span>${r.probed ? '' : ' <span class="badge b-p2">未表级探查</span>'}</h4>
      <div class="cn">${esc(r.cn)} · 约 ${esc(String(r.rows))} 行</div>
      <ul>
        <li><strong>生命周期：</strong>${esc(r.lifecycle)}</li>
        <li><strong>业务角色：</strong>${esc(r.businessRole)}</li>
        <li><strong>逻辑主键：</strong>${esc((r.logicalPk || []).join(', ') || '—')}</li>
        <li><strong>外键样例：</strong>${esc((r.fkFields || []).join(', ') || '—')}</li>
        <li><strong>字段样本：</strong>${esc((r.fieldSamples || []).join('；') || '—')}</li>
      </ul>
      <p style="margin:.4rem 0 0;color:#475569"><strong>LLM 证据：</strong>${esc(r.llm)}</p>
    </div>`).join('')}
  </div>
</section>

<section>
  <h2>3. 重要桥接与过程支撑表（P1）</h2>
  <table>
    <thead><tr><th>表名</th><th>中文名</th><th>行数</th><th>LLM 判定要点</th></tr></thead>
    <tbody>
    ${p1Rows.map((r) => `<tr><td><code>${esc(r.name)}</code></td><td>${esc(r.cn)}</td><td>${esc(String(r.rows))}</td><td>${esc(r.llm)}</td></tr>`).join('')}
    </tbody>
  </table>
</section>

<section>
  <h2>4. 外围与扩展表（P2，非招投中标主链）</h2>
  <table>
    <thead><tr><th>表名</th><th>中文名</th><th>行数</th><th>排除/降级理由</th></tr></thead>
    <tbody>
    ${p2Rows.map((r) => `<tr><td><code>${esc(r.name)}</code></td><td>${esc(r.cn)}</td><td>${esc(String(r.rows))}</td><td>${esc(r.llm)}</td></tr>`).join('')}
    </tbody>
  </table>
</section>

<section>
  <h2>5. ER 图 — 招投中标主链路（以标段为枢纽）</h2>
  <p style="font-size:.85rem;color:var(--muted)">节点 ID 仅用字母数字；中文表名置于节点标签第二行；关联键标注于连线上。</p>
  <div class="diagram-wrap">
    <pre class="mermaid">
flowchart TB
    subgraph prep [招标准备]
        PI["CG_PROJECTINFO&lt;br/&gt;项目信息表"]
        CF["CG_CHUBUFABAO&lt;br/&gt;初步发包方案表"]
        ZP["CG_ZBPROJECTPLAN&lt;br/&gt;招标项目计划"]
    end
    subgraph hub [标段枢纽]
        BD["CG_BIAODUANINFO&lt;br/&gt;标段信息表"]
    end
    subgraph zb [招标公告与文件]
        GG["CG_ZHAOBIAOGGINFO&lt;br/&gt;招标公告信息表"]
        ZB["CG_ZHAOBIAOFILEBEIAN&lt;br/&gt;招标文件备案表"]
        GAB["CG_ZBGGANDBD&lt;br/&gt;公告标段桥接"]
        FAB["CG_ZBFILEANDBD&lt;br/&gt;文件标段桥接"]
    end
    subgraph tb [投标与开标]
        TD["CG_TOUBIAODANWEI&lt;br/&gt;投标单位表"]
        BT["CG_BIAODUANTYPE&lt;br/&gt;标段报名类型"]
        KP["CG_KAIPINGBIAORESULT&lt;br/&gt;开评标结果表"]
    end
    subgraph win [中标]
        CP["CG_CANDIDATEPUB&lt;br/&gt;中标候选人公示"]
        ZS["CG_ZHONGBIAOGS&lt;br/&gt;中标公示"]
        SAB["CG_ZBGSANDBD&lt;br/&gt;公示标段桥接"]
        ZD["CG_ZHONGBIAODETAIL&lt;br/&gt;中标单位明细"]
        TZ["CG_ZHONGBIAOTZS&lt;br/&gt;中标通知书"]
        JG["CG_ZHONGBIAOJIEGUO&lt;br/&gt;中标结果"]
    end
    PI -->|projectguid| CF
    CF -->|fabaoguid| BD
    PI -->|projectguid| BD
    CF -->|fabaoguid| GG
    CF -->|fabaoguid| ZB
    GG --- GAB --- BD
    ZB --- FAB --- BD
    BD -->|biaoduanguid| TD
    BD -->|biaoduanguid| BT
    BD -->|biaoduanguid| KP
    CF -->|fabaoguid| CP
    BD -->|biaoduanguid| CP
    GG -->|gonggaoguid| ZS
    ZS --- SAB --- BD
    BD -->|biaoduanguid| ZD
    BD -->|biaoduanguid| TZ
    BD -->|biaoduanguid| JG
    CF --> ZP
    style BD fill:#fef3c7,stroke:#d97706,stroke-width:3px
    style PI fill:#dbeafe,stroke:#2563eb
    style TD fill:#dcfce7,stroke:#16a34a
    style TZ fill:#fce7f3,stroke:#db2777
    </pre>
  </div>
</section>

<section>
  <h2>6. ER 图 — 核心实体字段级关联</h2>
  <div class="diagram-wrap">
    <pre class="mermaid">
erDiagram
    CG_PROJECTINFO {
        string projectguid PK "项目GUID"
        string rowguid "行标识"
    }
    CG_CHUBUFABAO {
        string fabaoguid PK "发包方案GUID"
        string projectguid FK "项目GUID"
    }
    CG_BIAODUANINFO {
        string biaoduanguid PK "标段GUID"
        string projectguid FK "项目GUID"
        string fabaoguid FK "发包方案GUID"
        string zhongbiaodanweiguid "中标单位GUID"
    }
    CG_ZHAOBIAOGGINFO {
        string gonggaoguid "公告GUID"
        string projectguid FK "项目GUID"
        string fabaoguid FK "发包方案GUID"
    }
    CG_ZHAOBIAOFILEBEIAN {
        string beianguid PK "备案GUID"
        string fabaoguid FK "发包方案GUID"
    }
    CG_TOUBIAODANWEI {
        string biaoduanguid FK "标段GUID"
        string danweiguid "投标单位GUID"
    }
    CG_KAIPINGBIAORESULT {
        string biaoduanguid FK "标段GUID"
    }
    CG_ZHONGBIAODETAIL {
        string biaoduanguid FK "标段GUID"
        string danweiguid FK "中标单位GUID"
    }
    CG_ZHONGBIAOTZS {
        string biaoduanguid FK "标段GUID"
        string danweiguid FK "中标单位GUID"
    }
    CG_PROJECTINFO ||--o{ CG_CHUBUFABAO : "projectguid"
    CG_PROJECTINFO ||--o{ CG_BIAODUANINFO : "projectguid"
    CG_CHUBUFABAO ||--o{ CG_BIAODUANINFO : "fabaoguid"
    CG_CHUBUFABAO ||--o{ CG_ZHAOBIAOGGINFO : "fabaoguid"
    CG_CHUBUFABAO ||--o{ CG_ZHAOBIAOFILEBEIAN : "fabaoguid"
    CG_BIAODUANINFO ||--o{ CG_TOUBIAODANWEI : "biaoduanguid"
    CG_BIAODUANINFO ||--o{ CG_KAIPINGBIAORESULT : "biaoduanguid"
    CG_BIAODUANINFO ||--o{ CG_ZHONGBIAODETAIL : "biaoduanguid"
    CG_BIAODUANINFO ||--o{ CG_ZHONGBIAOTZS : "biaoduanguid"
    </pre>
  </div>
</section>

<section>
  <h2>7. 字段同名推断关联清单（探查补全）</h2>
  <p style="font-size:.85rem;color:var(--muted)">因 <code>table_relations</code> 在本数据源范围内为 0 条，下列关系由共有 GUID 字段 + 逻辑外键探查子类型推断，置信度为中，需业务库 match_rate 复核。</p>
  <table>
    <thead><tr><th>源表</th><th>关联字段</th><th>目标表</th><th>目标键</th></tr></thead>
    <tbody>
    ${edges.filter((e) => CLASSIFICATION.P0.tables.includes(e.src.toUpperCase()) || CLASSIFICATION.P0.tables.includes(e.tgt.toUpperCase()) || CLASSIFICATION.P1.tables.includes(e.src.toUpperCase())).slice(0, 45).map((e) => `<tr><td><code>${esc(e.src)}</code></td><td><code>${esc(e.key)}</code></td><td><code>${esc(e.tgt)}</code></td><td><code>${esc(e.key)}</code></td></tr>`).join('')}
    </tbody>
  </table>
</section>

</main>
<footer>生成时间 ${new Date().toISOString().slice(0, 10)} · 依据 data_detect 探查库与语义卡 · ${esc(SOURCE_NAME)}</footer>
<script>
mermaid.initialize({
  startOnLoad: true,
  theme: 'default',
  securityLevel: 'loose',
  flowchart: { useMaxWidth: true, htmlLabels: true, curve: 'basis' },
  er: { useMaxWidth: true }
});
</script>
</body>
</html>`;

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, html, 'utf8');
  console.log('Wrote', OUT);
}

main();
