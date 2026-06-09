import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pg from 'pg';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const MODEL_ROOT = path.resolve(__dirname, '../..');
const PROJECT_ROOT = path.resolve(MODEL_ROOT, '../..');
const OUT = path.join(MODEL_ROOT, 'data', 'dispatch_er_probe_export.json');

const SOURCE_ID = 'DS-20260403-B4160994';
const TABLES = [
  'COM_MAJOR_PLAN_TASK_PROJECT',
  'COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE',
  'COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR',
  'COM_PROJECT_DISPATCH_IMPL_MAJOR',
  'COM_DISPATCH_TASK_ISSUED',
  'COM_DISPATCH_TASK_ISSUED_PROJECT',
];

function loadEnv() {
  const cfg = {
    host: '127.0.0.1',
    port: 5432,
    user: 'postgres',
    password: 'postgres',
    database: 'data_detect',
  };
  const envPath = path.join(PROJECT_ROOT, '.env');
  if (!fs.existsSync(envPath)) return cfg;
  for (const line of fs.readFileSync(envPath, 'utf8').split(/\r?\n/)) {
    const t = line.trim();
    if (!t || t.startsWith('#') || !t.includes('=')) continue;
    const [k, v] = t.split('=', 2);
    const key = k.trim();
    const val = v.trim();
    if (key === 'DB_URL') cfg.host = val;
    if (key === 'DB_PORT') cfg.port = Number(val);
    if (key === 'DB_ACCOUNT') cfg.user = val;
    if (key === 'DB_PASSWORD') cfg.password = val;
    if (key === 'DB_NAME') cfg.database = val;
  }
  return cfg;
}

const FIELD_SQL = `
WITH target_tables AS (
  SELECT t.table_id, t.table_name, t.table_name_cn, t.row_count
  FROM datasource_tables t
  WHERE t.source_id = $1
    AND upper(t.table_name) = ANY($2::text[])
)
SELECT
  tt.table_id, tt.table_name, tt.table_name_cn, tt.row_count AS table_row_count,
  f.field_id, f.field_name,
  COALESCE(NULLIF(TRIM(f.field_name_cn), ''), NULLIF(TRIM(f.description), '')) AS field_name_cn,
  f.data_type, f.is_primary_key AS physical_pk_flag,
  q.total_count, q.unique_count, q.duplicate_count, q.uniqueness_rate, q.completeness_rate,
  c.probe_result, c.result_sub_type, c.distinct_count AS code_distinct_count,
  c.total_count AS code_total_count, c.judgment_details::text AS judgment_details
FROM target_tables tt
JOIN datasource_fields f ON f.table_id = tt.table_id
LEFT JOIN LATERAL (
  SELECT dq.total_count, dq.unique_count, dq.duplicate_count,
         dq.uniqueness_rate, dq.completeness_rate
  FROM data_quality_results dq
  WHERE dq.field_id = f.field_id
  ORDER BY dq.check_time DESC NULLS LAST
  LIMIT 1
) q ON true
LEFT JOIN LATERAL (
  SELECT cr.probe_result, cr.result_sub_type, cr.distinct_count, cr.total_count, cr.judgment_details
  FROM code_field_probe_results cr
  WHERE upper(cr.table_name) = upper(tt.table_name)
    AND upper(cr.field_name) = upper(f.field_name)
  ORDER BY cr.probed_at DESC NULLS LAST
  LIMIT 1
) c ON true
ORDER BY tt.table_name, f.position NULLS LAST, f.field_name
`;

const TABLE_LEVEL_SQL = `
SELECT table_id, table_name, table_name_cn, row_count,
       physical_primary_keys::text, logical_primary_keys::text,
       logical_foreign_key_count
FROM table_level_probe_results
WHERE source_id = $1 AND upper(table_name) = ANY($2::text[])
`;

const RELATION_SQL = `
SELECT tr.relation_type, tr.confidence,
       st.table_name AS source_table, tr.source_field,
       tt.table_name AS target_table, tr.target_field
FROM table_relations tr
JOIN datasource_tables st ON st.table_id = tr.source_table_id
JOIN datasource_tables tt ON tt.table_id = tr.target_table_id
WHERE tr.source_id = $1
  AND (upper(st.table_name) = ANY($2::text[]) OR upper(tt.table_name) = ANY($2::text[]))
ORDER BY tr.confidence DESC NULLS LAST
`;

const SQL3_EDGES = [
  ['COM_MAJOR_PLAN_TASK_PROJECT', 'ID', 'COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE', 'PROJECT_ID', '往期: 计划项目→归档头'],
  ['COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE', 'SOURCE_ID', 'COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR', 'ID', '往期: 归档头→明细'],
  ['COM_PROJECT_DISPATCH_IMPL_HISTORY_MAJOR', 'TASK_ISSUED_ID', 'COM_DISPATCH_TASK_ISSUED', 'ID', '往期: 明细→任务下发'],
  ['COM_MAJOR_PLAN_TASK_PROJECT', 'SOURCE_PROJECT_ID', 'COM_PROJECT_DISPATCH_IMPL_MAJOR', 'PROJECT_ID', '当前: 计划→在施'],
  ['COM_PROJECT_DISPATCH_IMPL_MAJOR', 'TASK_ISSUED_ID', 'COM_DISPATCH_TASK_ISSUED', 'ID', '当前: 在施→任务下发'],
  ['COM_PROJECT_DISPATCH_IMPL_MAJOR', 'PROJECT_ID', 'COM_DISPATCH_TASK_ISSUED_PROJECT', 'SOURCE_ID', '当前: 在施→下发桥表'],
  ['COM_DISPATCH_TASK_ISSUED_PROJECT', 'DISPATCH_TASK_ISSUED_ID', 'COM_DISPATCH_TASK_ISSUED', 'ID', '当前: 桥表→任务下发'],
];

function summarize(fields) {
  const logical_pk = [];
  const logical_fk = [];
  const physical_pk = [];
  for (const f of fields) {
    if (f.physical_pk_flag) physical_pk.push(f.field_name);
    const st = (f.result_sub_type || '').toUpperCase();
    if (st === 'LOGICAL_PRIMARY_KEY_FIELD') logical_pk.push(f.field_name);
    if (st === 'LOGICAL_FOREIGN_KEY_FIELD') logical_fk.push(f.field_name);
  }
  return { physical_pk_fields: physical_pk, logical_pk_fields: logical_pk, logical_fk_fields: logical_fk };
}

function fieldKey(table, field) {
  return `${table.toUpperCase()}::${field.toUpperCase()}`;
}

function buildEdgeMetrics(fieldRows) {
  const byKey = new Map();
  for (const r of fieldRows) {
    byKey.set(fieldKey(r.table_name, r.field_name), r);
  }
  return SQL3_EDGES.map(([st, sf, tt, tf, note]) => {
    const fk = byKey.get(fieldKey(st, sf));
    const pk = byKey.get(fieldKey(tt, tf));
    const out = {
      sql3_edge: note,
      source_table: st,
      source_field: sf,
      target_table: tt,
      target_field: tf,
      fk_logical_subtype: fk?.result_sub_type || null,
      pk_logical_subtype: pk?.result_sub_type || null,
      fk_uniqueness_rate: fk?.uniqueness_rate ?? null,
      fk_in_probe_logical_fk: (fk?.result_sub_type || '').toUpperCase() === 'LOGICAL_FOREIGN_KEY_FIELD',
      pk_in_probe_logical_pk: (pk?.result_sub_type || '').toUpperCase() === 'LOGICAL_PRIMARY_KEY_FIELD',
      probe_verdict: '待实库枚举交集验证',
      confidence: '低',
    };
    if (out.fk_in_probe_logical_fk && out.pk_in_probe_logical_pk) {
      out.probe_verdict = '代码探查: 外键字段+目标逻辑主键命名命中(未做表间交集)';
      out.confidence = '中';
    } else if (out.fk_logical_subtype || out.pk_logical_subtype) {
      out.probe_verdict = '代码探查: 部分字段有子类型，目标表/字段未完全匹配规则';
      out.confidence = '中低';
    }
    if (st === 'COM_PROJECT_DISPATCH_IMPL_HISTORY_LARGE' && sf === 'SOURCE_ID') {
      out.probe_verdict = '元数据注释为「来源项目id」，SQL按HISTORY_MAJOR.ID使用；与字段中文名冲突，必须实库验证';
      out.confidence = '低';
    }
    if (sf === 'TASK_NUMBER' || tf === 'TASK_NUMBER') {
      out.probe_verdict = '期号非唯一键，禁止作为JOIN主键';
      out.confidence = '禁止';
    }
    return out;
  });
}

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
  } catch {
    /* table_relations may be empty */
  }

  const fieldRows = fieldRes.rows.map((r) => ({
    ...r,
    judgment_details: r.judgment_details ? JSON.parse(r.judgment_details) : null,
  }));

  const byTable = {};
  for (const r of fieldRows) {
    (byTable[r.table_name] ||= []).push(r);
  }

  const payload = {
    source_id: SOURCE_ID,
    source_name: '发改-重大项目调度管理系统库',
    exported_at: new Date().toISOString(),
    tables: TABLES,
    table_level: tableRes.rows.map((r) => ({
      ...r,
      physical_primary_keys: r.physical_primary_keys ? JSON.parse(r.physical_primary_keys) : [],
      logical_primary_keys: r.logical_primary_keys ? JSON.parse(r.logical_primary_keys) : [],
    })),
    table_summaries: Object.fromEntries(
      Object.entries(byTable).map(([k, v]) => [k, summarize(v)])
    ),
    sql3_edge_probe: buildEdgeMetrics(fieldRows),
    fields: fieldRows,
    table_relations: relationRes.rows,
    relation_candidates_file: path.join(
      PROJECT_ROOT,
      'output/physical_mapping/intermediate/02_relation_candidates.json'
    ),
    note: '表间枚举交集(02_relation_candidates)仅含对DC_PROJECT等外部表弱关联，不含sql-3六表互连的高置信记录',
  };

  fs.mkdirSync(path.dirname(OUT), { recursive: true });
  fs.writeFileSync(OUT, JSON.stringify(payload, null, 2), 'utf8');
  console.log(`Wrote ${OUT}`);
  console.log(`fields=${fieldRows.length} relations=${relationRes.rows.length}`);
  await client.end();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
