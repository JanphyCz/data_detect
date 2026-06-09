/**
 * 从 data_detect.standard_code_info / standard_code_items 导出
 * 与招投中标四字段相关的标准码表 → JSON + 合并片段
 */
import fs from 'fs';
import path from 'path';
import { fileURLToPath } from 'url';
import pg from 'pg';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const ROOT = path.resolve(__dirname, '..');
const OUT_DIR = path.join(ROOT, 'output', 'AI_ASK', 'config');

const FIELD_PATTERNS = [
  { key: 'zhaobiaofangshi', patterns: ['%招标方式%', '%zhaobiaofangshi%', '%ZhaoBiaoFangShi%'] },
  { key: 'zhaobiaotype', patterns: ['%招标类型%', '%zhaobiaotype%', '%ZhaoBiaoType%'] },
  { key: 'projectjiaoyitype', patterns: ['%项目交易%', '%projectjiaoyitype%', '%交易类型%', '%交易分类%', '%工程交易%'] },
  { key: 'leibietype', patterns: ['%类别类型%', '%leibietype%', '%leibie%'] },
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

async function main() {
  const client = new pg.Client(loadEnv());
  await client.connect();

  const allTables = await client.query(`
    SELECT code_table_id, category, code_name, english_name, encoding_rule, description, item_count
    FROM standard_code_info
    WHERE is_enabled = TRUE
    ORDER BY code_name
  `);

  const matched = {};
  for (const { key, patterns } of FIELD_PATTERNS) {
    const conds = patterns.map((_, i) =>
      `(code_name ILIKE $${i * 3 + 1} OR english_name ILIKE $${i * 3 + 2} OR COALESCE(description,'') ILIKE $${i * 3 + 3})`
    ).join(' OR ');
    const params = patterns.flatMap((p) => [p, p, p]);
    const res = await client.query(
      `SELECT code_table_id, category, code_name, english_name, description, item_count
       FROM standard_code_info
       WHERE is_enabled = TRUE AND (${conds})
       ORDER BY item_count DESC NULLS LAST`,
      params
    );
    matched[key] = res.rows;
  }

  const tableIds = [...new Set(Object.values(matched).flat().map((r) => r.code_table_id))];
  let itemsByTable = {};
  if (tableIds.length) {
    const itemsRes = await client.query(
      `SELECT code_table_id, code_type, code_value, code_name, parent_code, code_description, sort_order
       FROM standard_code_items
       WHERE is_enabled = TRUE AND code_table_id = ANY($1::text[])
       ORDER BY code_table_id, sort_order NULLS LAST, code_value`,
      [tableIds]
    );
    for (const row of itemsRes.rows) {
      if (!itemsByTable[row.code_table_id]) itemsByTable[row.code_table_id] = [];
      itemsByTable[row.code_table_id].push(row);
    }
  }

  const exportData = {
    exported_at: new Date().toISOString(),
    total_code_tables: allTables.rows.length,
    matched_by_field: {},
    tables: [],
  };

  for (const [fieldKey, tables] of Object.entries(matched)) {
    exportData.matched_by_field[fieldKey] = tables.map((t) => ({
      code_table_id: t.code_table_id,
      code_name: t.code_name,
      english_name: t.english_name,
      item_count: t.item_count,
      items_loaded: (itemsByTable[t.code_table_id] || []).length,
    }));
  }

  for (const tid of tableIds) {
    const info = allTables.rows.find((r) => r.code_table_id === tid)
      || Object.values(matched).flat().find((r) => r.code_table_id === tid);
    exportData.tables.push({
      ...info,
      items: itemsByTable[tid] || [],
    });
  }

  fs.mkdirSync(OUT_DIR, { recursive: true });
  const outJson = path.join(OUT_DIR, 'standard_code_four_fields_export.json');
  fs.writeFileSync(outJson, JSON.stringify(exportData, null, 2), 'utf8');

  // 合并为 field → { code, label } 列表（取 item_count 最大的码表为主表）
  const merged = {};
  for (const [fieldKey, tables] of Object.entries(matched)) {
    const primary = tables[0];
    if (!primary) continue;
    const items = itemsByTable[primary.code_table_id] || [];
    merged[fieldKey] = {
      source: {
        code_table_id: primary.code_table_id,
        code_name: primary.code_name,
        english_name: primary.english_name,
      },
      values: items.map((it) => ({
        code: String(it.code_value ?? '').trim(),
        label: String(it.code_name ?? '').trim(),
        parent_code: it.parent_code,
        code_type: it.code_type,
      })).filter((v) => v.code),
    };
  }

  const mergedPath = path.join(OUT_DIR, 'standard_code_four_fields_merged.json');
  fs.writeFileSync(mergedPath, JSON.stringify(merged, null, 2), 'utf8');

  console.log('Wrote', outJson);
  console.log('Wrote', mergedPath);
  for (const [k, v] of Object.entries(merged)) {
    console.log(`  ${k}: ${v.values.length} items from ${v.source?.code_name || 'N/A'}`);
  }
  console.log('All standard_code_info count:', allTables.rows.length);

  await client.end();
}

main().catch((e) => {
  console.error(e);
  process.exit(1);
});
