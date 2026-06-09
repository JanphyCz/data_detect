/**
 * 生成：项目全生命周期-招投中标模型 ODS→DWD 血缘 HTML
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const OUT = path.join(ROOT, 'output', 'AI_ASK', '项目全生命周期-招投中标模型-ER与血缘.html');

const ODS_GROUPS = [
  { name: '项目发包标段', tables: ['ods_xmqsmzq_cg_projectinfo', 'ods_xmqsmzq_cg_chubufabao', 'ods_xmqsmzq_cg_biaoduaninfo', 'ods_xmqsmzq_cg_biaoduantype'] },
  { name: '招标', tables: ['ods_xmqsmzq_cg_zhaobiaogginfo', 'ods_xmqsmzq_cg_zhaobiaofilebeian', 'ods_xmqsmzq_cg_zbggandbd', 'ods_xmqsmzq_cg_zbfileandbd'] },
  { name: '投标评标', tables: ['ods_xmqsmzq_cg_toubiaodanwei', 'ods_xmqsmzq_cg_kaipingbiaoresult', 'ods_xmqsmzq_cg_pingweibeian'] },
  { name: '中标', tables: ['ods_xmqsmzq_cg_zhongbiaodetail', 'ods_xmqsmzq_cg_zhongbiaogs', 'ods_xmqsmzq_cg_zhongbiaotzs'] },
];

const DWD = [
  { id: 'dwd_xmjb', name: 'dwd_xmqsmzq_xmjbxxkb', cn: '项目及发包基础宽表', stage: '招标准备' },
  { id: 'dwd_bdjb', name: 'dwd_xmqsmzq_bdjbxxkb', cn: '标段基础宽表', stage: '招标准备' },
  { id: 'dwd_zbgg', name: 'dwd_xmqsmzq_zbggwjxxkb', cn: '招标公告文件宽表', stage: '招标' },
  { id: 'dwd_tb', name: 'dwd_xmqsmzq_tbxxkb', cn: '投标报名宽表', stage: '投标' },
  { id: 'dwd_kp', name: 'dwd_xmqsmzq_kpbjgxxkb', cn: '开评标结果宽表', stage: '评标' },
  { id: 'dwd_zbgs', name: 'dwd_xmqsmzq_zbgsmxkb', cn: '中标公示明细宽表', stage: '中标' },
  { id: 'dwd_zbtzs', name: 'dwd_xmqsmzq_zbtzsjgkb', cn: '中标通知书结果宽表', stage: '中标' },
];

function esc(s) {
  return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
}

const odsNodes = ODS_GROUPS.flatMap((g) => g.tables).map((t, i) => `O${i}["${t}"]`).join('\n    ');
const dwdNodes = DWD.map((d) => `${d.id}["${d.name}&lt;br/&gt;${d.cn}"]`).join('\n    ');

const lineageEdges = `
    O0 --> dwd_xmjb
    O1 --> dwd_xmjb
    O2 --> dwd_bdjb
    O3 --> dwd_bdjb
    O4 --> dwd_zbgg
    O5 --> dwd_zbgg
    O6 --> dwd_zbgg
    O7 --> dwd_zbgg
    O8 --> dwd_tb
    O9 --> dwd_kp
    O10 --> dwd_kp
    O11 --> dwd_zbgs
    O12 --> dwd_zbgs
    O13 --> dwd_zbgs
    dwd_xmjb --> dwd_bdjb
    dwd_bdjb --> dwd_zbgg
    dwd_bdjb --> dwd_tb
    dwd_bdjb --> dwd_kp
    dwd_bdjb --> dwd_zbgs
    dwd_bdjb --> dwd_zbtzs
`;

const html = `<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1.0"/>
<title>项目全生命周期-招投中标模型 — ER与血缘</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10.9.0/dist/mermaid.min.js"></script>
<style>
body{font-family:"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;margin:0;background:#f8fafc;color:#1e293b;line-height:1.55}
header{background:linear-gradient(135deg,#0f766e,#1e40af);color:#fff;padding:1.5rem 2rem}
main{max-width:1200px;margin:0 auto;padding:1.5rem 2rem 3rem}
section{background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:1.25rem;margin-bottom:1rem}
h2{font-size:1.15rem;border-bottom:2px solid #e2e8f0;padding-bottom:.4rem}
.diagram-wrap{overflow:auto;padding:1rem;background:#fafbfc;border-radius:8px;margin-top:.75rem}
table{width:100%;border-collapse:collapse;font-size:.85rem}
th,td{border:1px solid #e2e8f0;padding:.45rem .6rem}
th{background:#f1f5f9}
code{background:#f1f5f9;padding:.1em .3em;border-radius:3px;font-size:.8em}
</style>
</head>
<body>
<header>
  <h1>项目全生命周期-招投中标模型 — ODS/DWD 血缘与 ER</h1>
  <p>前缀 ods_xmqsmzq_ / dwd_xmqsmzq_ · 数据源：发改-公共资源交易中心</p>
</header>
<main>
<section>
  <h2>1. ODS 至 DWD 血缘总览</h2>
  <div class="diagram-wrap">
    <pre class="mermaid">
flowchart TB
    subgraph odsLayer["ODS贴源层"]
        ${odsNodes}
    end
    subgraph dwdLayer["DWD标准层"]
        ${dwdNodes}
    end
    ${lineageEdges}
    style dwd_bdjb fill:#fef3c7,stroke:#d97706
    </pre>
  </div>
</section>
<section>
  <h2>2. DWD 宽表 ER（标段枢纽）</h2>
  <div class="diagram-wrap">
    <pre class="mermaid">
erDiagram
    dwd_xmjbxxkb {
        string projectguid PK
    }
    dwd_bdjbxxkb {
        string biaoduanguid PK
        string projectguid FK
    }
    dwd_zbggwjxxkb {
        string biaoduanguid PK
    }
    dwd_tbxxkb {
        string biaoduanguid FK
        string danweiguid
    }
    dwd_kpbjgxxkb {
        string biaoduanguid PK
    }
    dwd_zbgsmxkb {
        string biaoduanguid FK
    }
    dwd_zbtzsjgkb {
        string biaoduanguid FK
    }
    dwd_xmjbxxkb ||--o{ dwd_bdjbxxkb : projectguid
    dwd_bdjbxxkb ||--o| dwd_zbggwjxxkb : biaoduanguid
    dwd_bdjbxxkb ||--o{ dwd_tbxxkb : biaoduanguid
    dwd_bdjbxxkb ||--o| dwd_kpbjgxxkb : biaoduanguid
    dwd_bdjbxxkb ||--o{ dwd_zbgsmxkb : biaoduanguid
    dwd_bdjbxxkb ||--o{ dwd_zbtzsjgkb : biaoduanguid
    </pre>
  </div>
</section>
<section>
  <h2>3. DWD 宽表清单</h2>
  <table>
    <thead><tr><th>表名</th><th>中文名</th><th>阶段</th><th>颗粒度</th></tr></thead>
    <tbody>
    ${DWD.map((d) => `<tr><td><code>${esc(d.name)}</code></td><td>${esc(d.cn)}</td><td>${esc(d.stage)}</td><td>见设计文档</td></tr>`).join('')}
    </tbody>
  </table>
</section>
<section>
  <h2>4. 相关文档</h2>
  <ul>
    <li><a href="项目全生命周期-招投中标模型-物理模型设计.md">物理模型设计.md</a></li>
    <li><a href="项目全生命周期-招投中标模型-加工规则.sql">加工规则.sql</a></li>
    <li><a href="config/cg_ggjy_enum_map.yaml">码表 cg_ggjy_enum_map.yaml</a></li>
  </ul>
</section>
</main>
<script>
mermaid.initialize({startOnLoad:true,securityLevel:'loose',flowchart:{useMaxWidth:true,htmlLabels:true},er:{useMaxWidth:true}});
</script>
</body>
</html>`;

fs.writeFileSync(OUT, html, 'utf8');
console.log('Wrote', OUT);
