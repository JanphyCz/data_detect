/**
 * 从 data_detect 导出公共资源交易中心 CG 表代码字段枚举 → cg_ggjy_enum_map.yaml
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pg from 'pg';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const SOURCE_ID = 'DS-20260413-0C11638D';
const OUT_YAML = path.join(ROOT, 'output', 'AI_ASK', 'config', 'cg_ggjy_enum_map.yaml');
const OUT_JSON = path.join(ROOT, 'output', 'AI_ASK', 'config', 'cg_ggjy_enum_map.json');

const CODE_FIELDS = [
  'bdfirsttype', 'bdsecondtype', 'bdthirdtype', 'newbdthirdtype',
  'zhaobiaofangshi', 'zhaobiaotype', 'zishentype', 'projectjiaoyitype',
  'projecttype', 'fabaotype', 'auditstatus', 'gonggaoproperty',
];

function loadEnv() {
  const cfg = { host: '127.0.0.1', port: 5432, user: 'postgres', password: 'postgres', database: 'data_detect' };
  const envPath = path.join(ROOT, '.env');
  if (!fs.existsSync(envPath)) return cfg;
  for (const line of fs.readFileSync(envPath, 'utf8').split(/\r?\n/)) {
    const t = line.trim();
    if (!t || t.startsWith('#') || !t.includes('=')) continue;
    const [k, v] = t.split('=', 2);
    if (k.trim() === 'DB_URL') cfg.host = v.trim();
    if (k.trim() === 'DB_PORT') cfg.port = Number(v.trim());
    if (k.trim() === 'DB_ACCOUNT') cfg.user = v.trim();
    if (k.trim() === 'DB_PASSWORD') cfg.password = v.trim();
    if (k.trim() === 'DB_NAME') cfg.database = v.trim();
  }
  return cfg;
}

function toYaml(obj, indent = 0) {
  const sp = '  '.repeat(indent);
  if (obj === null || obj === undefined) return `${sp}null\n`;
  if (Array.isArray(obj)) {
    if (obj.length === 0) return `${sp}[]\n`;
    return obj.map((v) => {
      if (typeof v === 'object' && v !== null) {
        return `${sp}-\n${toYaml(v, indent + 1)}`;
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

function inferSubjectType(values) {
  const keywords = {
    survey: ['勘察', '勘查', 'KC'],
    design: ['设计', 'SJ'],
    construction: ['施工', '建设', 'SG', '工程'],
    supervision: ['监理', 'JL'],
  };
  const mapping = {};
  for (const { code, label } of values) {
    const text = `${code} ${label || ''}`;
    let hit = null;
    for (const [type, kws] of Object.entries(keywords)) {
      if (kws.some((kw) => text.includes(kw))) {
        hit = type;
        break;
      }
    }
    if (hit) mapping[code] = hit;
  }
  return mapping;
}

async function main() {
  const cfg = loadEnv();
  const client = new pg.Client(cfg);
  await client.connect();

  const enumSql = `
    SELECT cr.table_name, cr.field_name,
           COALESCE(NULLIF(TRIM(f.field_name_cn), ''), '') AS field_name_cn,
           cr.probe_result, cr.result_sub_type, cr.enum_count,
           ev.enum_value, ev.value_count
    FROM code_field_probe_results cr
    JOIN datasource_tables t ON upper(t.table_name) = upper(cr.table_name)
    LEFT JOIN datasource_fields f ON f.table_id = t.table_id AND upper(f.field_name) = upper(cr.field_name)
    LEFT JOIN code_field_enum_values ev ON ev.result_id = cr.id
    WHERE t.source_id = $1
      AND lower(cr.field_name) = ANY($2::text[])
      AND (cr.probe_result IN ('CODE_FIELD', 'SUSPECT_CODE_FIELD')
           OR cr.result_sub_type IN ('STANDARD_CODE', 'TRANSLATED_CODE'))
    ORDER BY cr.table_name, cr.field_name, ev.value_count DESC NULLS LAST
  `;

  const probeSql = `
    SELECT cr.table_name, cr.field_name, cr.enum_samples::text
    FROM code_field_probe_results cr
    JOIN datasource_tables t ON upper(t.table_name) = upper(cr.table_name)
    WHERE t.source_id = $1
      AND lower(cr.field_name) = ANY($2::text[])
      AND cr.enum_samples IS NOT NULL
  `;

  const enumRes = await client.query(enumSql, [SOURCE_ID, CODE_FIELDS]);
  const probeRes = await client.query(probeSql, [SOURCE_ID, CODE_FIELDS]);

  const map = {
    meta: {
      source_id: SOURCE_ID,
      source_name: '发改-公共资源交易中心',
      generated_at: new Date().toISOString(),
      note: '由 code_field_enum_values / enum_samples 生成；DWD 翻译列 {field}_desc 引用',
    },
    fields: {},
    subject_type_audit: {
      conclusion: '',
      bdfirsttype_mapping: {},
      bdsecondtype_mapping: {},
      four_category_feasible: false,
    },
  };

  for (const row of enumRes.rows) {
    const key = `${row.table_name}.${row.field_name}`;
    if (!map.fields[key]) {
      map.fields[key] = {
        table: row.table_name,
        field: row.field_name,
        field_cn: row.field_name_cn || '',
        probe_result: row.probe_result,
        result_sub_type: row.result_sub_type,
        enum_count: row.enum_count,
        values: [],
      };
    }
    if (row.enum_value != null && row.enum_value !== '') {
      const exists = map.fields[key].values.some((v) => v.code === String(row.enum_value));
      if (!exists) {
        map.fields[key].values.push({
          code: String(row.enum_value),
          label: '',
          count: row.value_count,
        });
      }
    }
  }

  for (const row of probeRes.rows) {
    const key = `${row.table_name}.${row.field_name}`;
    if (!map.fields[key]) {
      map.fields[key] = {
        table: row.table_name,
        field: row.field_name,
        values: [],
      };
    }
    try {
      const samples = JSON.parse(row.enum_samples);
      const arr = Array.isArray(samples) ? samples : samples.top_values || [];
      for (const s of arr) {
        const code = String(s.value ?? s.enum_value ?? s.code ?? s);
        const label = String(s.label ?? s.name ?? s.enum_label ?? '');
        if (!map.fields[key].values.some((v) => v.code === code)) {
          map.fields[key].values.push({ code, label, count: s.count ?? s.occurrence_count });
        }
      }
    } catch {
      /* ignore */
    }
  }

  const bdFirst = map.fields['cg_biaoduaninfo.bdfirsttype']?.values || [];
  const bdSecond = map.fields['cg_biaoduaninfo.bdsecondtype']?.values || [];
  map.subject_type_audit.bdfirsttype_mapping = inferSubjectType(bdFirst);
  map.subject_type_audit.bdsecondtype_mapping = inferSubjectType(bdSecond);
  const mappedCount =
    Object.keys(map.subject_type_audit.bdfirsttype_mapping).length +
    Object.keys(map.subject_type_audit.bdsecondtype_mapping).length;
  const totalCodes = bdFirst.length + bdSecond.length;
  map.subject_type_audit.four_category_feasible = mappedCount >= Math.min(4, totalCodes) && bdFirst.length <= 8;
  map.subject_type_audit.conclusion =
    mappedCount < 3
      ? '探查枚举无法稳定映射勘察/设计/施工/监理四类，DWD 仅按招标/投标/中标阶段建宽表，主体信息用 bdfirsttype_desc、bdsecondtype_desc 翻译列。'
      : '部分枚举可映射主体语义，建议在 dwd_xmqsmzq_bdjbxxkb 增加 subject_type 派生列（CASE），不按主体拆表。';

  fs.mkdirSync(path.dirname(OUT_YAML), { recursive: true });
  fs.writeFileSync(OUT_JSON, JSON.stringify(map, null, 2), 'utf8');
  fs.writeFileSync(
    OUT_YAML,
    `# 公共资源交易中心 CG 代码字段枚举映射（自动生成）\n${toYaml(map)}`,
    'utf8'
  );
  console.log('Wrote', OUT_YAML);
  console.log('fields', Object.keys(map.fields).length);
  console.log('subject audit:', map.subject_type_audit.conclusion);
  await client.end();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
