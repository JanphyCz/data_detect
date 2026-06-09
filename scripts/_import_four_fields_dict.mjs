/**
 * 从「四个字段取值字典.xlsx」或 _four_fields_dict_raw.json 生成 four_fields_value_dict.yaml
 * 并输出 SQL 片段：output/AI_ASK/config/_four_fields_enum_sql_snippet.sql
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const AI_ASK = path.join(ROOT, 'output', 'AI_ASK');
const XLSX = path.join(AI_ASK, '四个字段取值字典.xlsx');
const RAW_JSON = path.join(AI_ASK, 'config', '_four_fields_dict_raw.json');
const OUT_YAML = path.join(AI_ASK, 'config', 'four_fields_value_dict.yaml');
const OUT_SQL = path.join(AI_ASK, 'config', '_four_fields_enum_sql_snippet.sql');

function toYaml(obj, indent = 0) {
  const sp = '  '.repeat(indent);
  if (obj === null || obj === undefined) return `${sp}null\n`;
  if (Array.isArray(obj)) {
    if (obj.length === 0) return `${sp}[]\n`;
    return obj.map((v) => {
      if (typeof v === 'object' && v !== null) {
        return `${sp}-\n${toYaml(v, indent + 1).replace(/^\s{2}/, '')}`;
      }
      return `${sp}- ${JSON.stringify(String(v))}\n`;
    }).join('');
  }
  if (typeof obj === 'object') {
    return Object.entries(obj)
      .map(([k, v]) => {
        if (typeof v === 'object' && v !== null && !Array.isArray(v)) {
          return `${sp}${k}:\n${toYaml(v, indent + 1)}`;
        }
        if (Array.isArray(v)) {
          return `${sp}${k}:\n${toYaml(v, indent + 1)}`;
        }
        return `${sp}${k}: ${JSON.stringify(String(v))}\n`;
      })
      .join('');
  }
  return `${sp}${JSON.stringify(String(obj))}\n`;
}

function parseZhaobiaofangshi(rows) {
  const values = [];
  let group = '招标方式';
  for (const row of rows) {
    if (!row || row.every((c) => c == null || c === '')) continue;
    if (row[1] && String(row[1]).includes('招标方式')) group = String(row[1]).trim();
    if (row[1] === '竞价交易方式') group = '竞价交易方式';
    const code = row[3] != null ? String(row[3]).trim() : '';
    const label = row[4] != null ? String(row[4]).trim() : '';
    if (!code || !label) continue;
    if (code === '值' || label === '中文名称' || code === '序号') continue;
    values.push({ code, label, group });
  }
  return values;
}

function parseFabaotype(rows) {
  const out = [];
  let currentPjt = null;
  const pjtRe = /（([A-Z]+)）\s*$/;
  for (const row of rows || []) {
    if (!row) continue;
    if (row[0]) {
      const m = String(row[0]).trim().match(pjtRe);
      if (m) currentPjt = m[1];
    }
    if (!currentPjt) continue;
    const label = row[2] != null ? String(row[2]).trim() : '';
    const code = row[3] != null ? String(row[3]).trim() : '';
    if (!code || !label) continue;
    out.push({ code, label, projectjiaoyitype: currentPjt });
  }
  return out;
}

function parseSimple(rows, codeIdx = 2, labelIdx = 3) {
  const values = [];
  for (const row of rows) {
    if (!row) continue;
    const code = row[codeIdx] != null ? String(row[codeIdx]).trim() : '';
    const label = labelIdx >= 0 && row[labelIdx] != null ? String(row[labelIdx]).trim() : '';
    if (!code || code === '序号' || code === '值' || code.includes('投资估算')) continue;
    if (code.includes('投资估算')) continue;
    values.push({ code, label });
  }
  return values;
}

async function loadRaw() {
  if (fs.existsSync(XLSX)) {
    const XLSXMod = await import('xlsx').catch(() => null);
    if (!XLSXMod) {
      console.warn('xlsx 未安装，使用 _four_fields_dict_raw.json');
    } else {
      const wb = XLSXMod.read(fs.readFileSync(XLSX));
      const out = {};
      for (const name of wb.SheetNames) {
        const sheet = wb.Sheets[name];
        out[name] = XLSXMod.utils.sheet_to_json(sheet, { header: 1, defval: null });
      }
      return out;
    }
  }
  if (fs.existsSync(RAW_JSON)) {
    return JSON.parse(fs.readFileSync(RAW_JSON, 'utf8'));
  }
  throw new Error('未找到 xlsx 或 _four_fields_dict_raw.json');
}

function dedupeValues(list) {
  const seen = new Set();
  return list.filter(({ code, label }) => {
    const k = `${code}\0${label}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
}

function sqlValues(list) {
  return dedupeValues(list)
    .map(({ code, label }) => `        ('${code.replace(/'/g, "''")}', '${(label || code).replace(/'/g, "''")}')`)
    .join(',\n');
}

async function main() {
  const raw = await loadRaw();
  const zbfs = parseZhaobiaofangshi(raw.zhaobiaofangshi || []);
  const zbtype = parseSimple(raw.zhaobiaotype || [], 2, 3);
  const pjtype = parseSimple(raw.projectjiaoyitype || [], 2, -1).map((v) => ({
    ...v,
    label: v.label || '',
  }));
  const fabaotype = parseFabaotype(raw.fabaotype || []);

  const zbfsProbe = [
    { code: 'C', label: '竞争性磋商' },
    { code: 'E', label: '其他方式' },
  ];
  const zbtypeDb = [
    { code: '1', label: '公开招标' },
    { code: '2', label: '邀请招标' },
  ];
  const allZbfs = dedupeValues([...zbfs.map(({ code, label }) => ({ code, label })), ...zbfsProbe]);
  const allZbtype = dedupeValues([...zbtypeDb, ...zbtype]);

  const sql = `-- 自动生成：scripts/_import_four_fields_dict.mjs
-- 引用：four_fields_value_dict.yaml / 四个字段取值字典.xlsx

-- enum_zhaobiaofangshi（招标方式，含政采字样码与竞价数字码）
enum_zhaobiaofangshi AS (
    SELECT * FROM (VALUES
${sqlValues(allZbfs)}
    ) AS t(code, item_desc)
),

-- enum_zhaobiaotype（库表 1/2 标志 + Excel 字样码）
enum_zhaobiaotype AS (
    SELECT * FROM (VALUES
${sqlValues(allZbtype)}
    ) AS t(code, item_desc)
),

-- enum_projectjiaoyitype（仅登记合法码；无中文时 _desc 为 NULL）
enum_projectjiaoyitype AS (
    SELECT * FROM (VALUES
${sqlValues(pjtype.map((v) => ({ code: v.code, label: v.label || '' })).filter((v) => v.label))}
    ) AS t(code, item_desc)
),
`;

  fs.writeFileSync(OUT_SQL, sql, 'utf8');
  console.log('Wrote', OUT_SQL);
  console.log(
    'zhaobiaofangshi:',
    allZbfs.length,
    'zhaobiaotype:',
    allZbtype.length,
    'projectjiaoyitype codes:',
    pjtype.length,
    'fabaotype contextual:',
    fabaotype.length
  );
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
