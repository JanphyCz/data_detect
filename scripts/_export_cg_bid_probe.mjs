import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pg from 'pg';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const OUT = path.join(ROOT, 'output', 'AI_ASK', '_cg_bid_probe_export.json');

const SOURCE_ID = 'DS-20260413-0C11638D';
const TABLES = [
  'CG_TOUBIAODANWEI', 'CG_PROJECTRIGHTS', 'CG_CAIGOUITEM', 'CG_CAIGOUYUGAO', 'CG_CAIGOUJH',
  'CG_ZBGGANDBD', 'CG_BIAODUANTYPE', 'CG_PWBEIANANDBD', 'CG_PINGWEIBEIAN', 'CG_ZBFILEANDBD',
  'CG_GGZHONGBIAODETAIL', 'CG_BIAODUANINFO', 'CG_PROJECTINFO', 'CG_ZHAOBIAOFILEBEIAN',
  'CG_ZHAOBIAOGGINFO', 'CG_ZBGSANDBD', 'CG_ZHONGBIAODETAIL', 'CG_TBBM_DANWEI_MULTI',
  'CG_DAILIPEOPLE', 'ZHGL_ATTACHINFO_HUIYUAN', 'CG_ZBPROJECTPLAN', 'CG_ZHONGBIAOGS',
  'CG_CHUBUFABAO', 'CG_CANDIDATEPUB', 'CG_KAIPINGBIAORESULT', 'HUIYUAN_XINYONGPINGJIA',
  'CG_CHENGQING', 'CG_ZHONGBIAOTZS', 'CG_TZSZHONGBIAODETAIL', 'CG_WEITUOANDBD',
  'CG_WEITUOINFO', 'CG_ZISHENGFILEANDBD', 'CG_YAOQINGINFO', 'CG_GZGONGGAO',
  'CG_PROJECTEXTENDINFO', 'CG_ZISHENWJ', 'CG_ZUIGAOXIANJIA', 'CG_YICHANGBDHISTORY',
  'CG_ZHONGBIAOJIEGUO', 'CG_PINGBIAOPEOPLE', 'CG_JIANSHEYEJI',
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

const FIELD_SQL = `
WITH target_tables AS (
  SELECT t.table_id, t.table_name, t.table_name_cn, t.row_count AS table_row_count
  FROM datasource_tables t
  WHERE t.source_id = $1 AND upper(t.table_name) = ANY($2::text[])
)
SELECT tt.table_id, tt.table_name, tt.table_name_cn, tt.table_row_count,
  f.field_id, f.field_name,
  COALESCE(NULLIF(TRIM(f.field_name_cn), ''), NULLIF(TRIM(f.description), '')) AS field_name_cn,
  f.data_type, f.is_primary_key AS physical_pk_flag,
  q.total_count, q.unique_count, q.uniqueness_rate, q.completeness_rate,
  c.probe_result, c.result_sub_type, c.distinct_count, c.judgment_details::text AS judgment_details
FROM target_tables tt
JOIN datasource_fields f ON f.table_id = tt.table_id
LEFT JOIN LATERAL (
  SELECT dq.total_count, dq.unique_count, dq.uniqueness_rate, dq.completeness_rate
  FROM data_quality_results dq WHERE dq.field_id = f.field_id
  ORDER BY dq.check_time DESC NULLS LAST LIMIT 1
) q ON true
LEFT JOIN LATERAL (
  SELECT cr.probe_result, cr.result_sub_type, cr.distinct_count, cr.judgment_details
  FROM code_field_probe_results cr
  WHERE upper(cr.table_name) = upper(tt.table_name) AND upper(cr.field_name) = upper(f.field_name)
  ORDER BY cr.probed_at DESC NULLS LAST LIMIT 1
) c ON true
ORDER BY tt.table_name, f.position NULLS LAST, f.field_name
`;

const TABLE_LEVEL_SQL = `
SELECT table_id, table_name, table_name_cn, row_count,
       physical_primary_keys::text, logical_primary_keys::text, logical_foreign_key_count,
       analysis_report_json::text AS analysis_report
FROM table_level_probe_results
WHERE source_id = $1 AND upper(table_name) = ANY($2::text[])
`;

const RELATION_SQL = `
SELECT tr.relation_type, tr.confidence,
       st.table_name AS source_table, tr.source_field,
       tt.table_name AS target_table, tr.target_field, tr.evidence::text AS evidence
FROM table_relations tr
JOIN datasource_tables st ON st.table_id = tr.source_table_id
JOIN datasource_tables tt ON tt.table_id = tr.target_table_id
WHERE tr.source_id = $1
  AND (upper(st.table_name) = ANY($2::text[]) OR upper(tt.table_name) = ANY($2::text[]))
ORDER BY tr.confidence DESC NULLS LAST
`;

async function main() {
  const cfg = loadEnv();
  const client = new pg.Client(cfg);
  await client.connect();
  const upper = TABLES.map((t) => t.toUpperCase());

  const fieldRes = await client.query(FIELD_SQL, [SOURCE_ID, upper]);
  const tableRes = await client.query(TABLE_LEVEL_SQL, [SOURCE_ID, upper]);
  let relationRes = { rows: [] };
  try {
    relationRes = await client.query(RELATION_SQL, [SOURCE_ID, upper]);
  } catch (e) {
    console.warn('table_relations:', e.message);
  }

  const found = new Set(tableRes.rows.map((r) => r.table_name.toUpperCase()));
  const missing = TABLES.filter((t) => !found.has(t));

  const payload = {
    source_id: SOURCE_ID,
    source_name: '发改-公共资源交易中心',
    exported_at: new Date().toISOString(),
    requested_tables: TABLES,
    missing_in_catalog: missing,
    table_level: tableRes.rows,
    fields: fieldRes.rows,
    table_relations: relationRes.rows,
  };

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(payload, null, 2), 'utf8');
  console.log(`Wrote ${OUT}`);
  console.log(`tables=${tableRes.rows.length} fields=${fieldRes.rows.length} relations=${relationRes.rows.length} missing=${missing.length}`);
  await client.end();
}

main().catch((e) => { console.error(e); process.exit(1); });
