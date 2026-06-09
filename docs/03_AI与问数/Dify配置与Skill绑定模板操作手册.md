# Dify閰嶇疆涓嶴kill缁戝畾妯℃澘鎿嶄綔鎵嬪唽

## 1\. 鐩爣

鏈枃妗ｆ彁渚涳細

1.  Dify 鍦ㄥ綋鍓嶇郴缁熶腑鐨勬爣鍑嗛厤缃柟娉?2. `relationship/code/asset/lineage/synonym/general` 鍏被 Skill 鐨勫彲鐩存帴绮樿创妯℃澘
2.  浠庨厤缃埌楠岃瘉鍒板洖婊氱殑瀹屾暣鎿嶄綔娴佺▼

## 2\. 閰嶇疆鍓嶆彁

### 2.1 `.env` 蹇呭～椤?

```env
DIFY_BASE_URL=https://api.dify.ai/v1
DIFY_API_KEY=app-xxxxxxxxxxxxxxxx
DIFY_RESPONSE_MODE=blocking
```

璇存槑锛?

1.  `DIFY_API_KEY` 蹇呴』鏄?Dify 搴旂敤鍙敤瀵嗛挜銆?2. 淇敼 `.env` 鍚庨渶瑕侀噸鍚?閲嶅缓搴旂敤瀹瑰櫒锛屽惁鍒欎笉浼氱敓鏁堛€?

### 2.2 Provider 灞傚缓璁€硷紙Agent涓嶱rompt -> 鎵ц寮曟搸閰嶇疆锛?

`dify` Provider 寤鸿锛?

1.  `Endpoint`: `https://api.dify.ai/v1`
2.  `Auth Type`: `bearer`
3.  `Auth Secret Ref`: `DIFY_API_KEY`
4.  `Enabled`: `true`
5.  `Timeout(s)`: `120~300`
6.  `Retry`: `1~2`
7.  `Extra Config(JSON)`锛?

```json
{
  "response_mode": "blocking"
}
```

## 3\. Skill缁戝畾閫氱敤妯℃澘

鍦?`Skill閰嶇疆 -> 缁戝畾` 涓紝`Provider` 閫?`dify`锛宍Status`璁句负`ACTIVE\`锛岀劧鍚庡～浠ヤ笅妯℃澘銆?

### 3.1 Request Template锛堥€氱敤鎺ㄨ崘锛?

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "metrics": "built.metrics",
    "top_tables": "built.structured.top_tables",
    "query_focused": "built.structured.query_focused"
  }
}
```

### 3.2 Response Mapping锛堥€氱敤鎺ㄨ崘锛?

```json
{
  "summary": ["answer", "data.answer", "data.outputs.text"],
  "markdown": ["answer", "data.answer", "data.outputs.text"],
  "model_name": ["model", "data.model", "metadata.model"],
  "llm_status": ["status", "data.status", "metadata.status"],
  "error": ["error", "message", "data.error"],
  "tokens_input": ["usage.prompt_tokens", "usage.input_tokens", "data.usage.prompt_tokens"],
  "tokens_output": ["usage.completion_tokens", "usage.output_tokens", "data.usage.completion_tokens"]
}
```

## 4\. 鍚凷kill涓撶敤 Request Template锛堝彲鐩存帴绮樿创锛?

娉ㄦ剰锛氫笅闈粎瑕嗙洊 `Request Template`銆俙Response Mapping\` 寤鸿缁熶竴浣跨敤绗?3.2 鑺傘€?

### 4.1 relationship锛堣〃闂村叧绯伙級

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "top_tables": "built.structured.top_tables",
    "graph": "built.graph",
    "query_focused": "built.structured.query_focused"
  }
}
```

### 4.2 code锛堜唬鐮佸瓧娈典綋绯伙級

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "top_tables": "built.structured.top_tables",
    "field_distinct_samples": "built.structured.field_distinct_samples",
    "uncertain_standard_matches": "built.structured.uncertain_standard_matches"
  }
}
```

### 4.3 asset锛堣祫浜у垎绫伙級

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "top_tables": "built.structured.top_tables",
    "table_level_overview": "built.structured.table_level_overview",
    "field_distinct_samples": "built.structured.field_distinct_samples",
    "query_focused": "built.structured.query_focused"
  }
}
```

### 4.4 lineage锛堣缂橀摼璺級

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "graph": "built.graph",
    "top_tables": "built.structured.top_tables",
    "query_focused": "built.structured.query_focused"
  }
}
```

### 4.5 synonym锛堝悓涔夊瓧娈碉級

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "top_tables": "built.structured.top_tables",
    "query_focused": "built.structured.query_focused",
    "graph": "built.graph"
  }
}
```

### 4.6 general锛堢患鍚堥棶鏁帮級

```json
{
  "api_path": "/chat-messages",
  "response_mode": "blocking",
  "user_query_template": "{{ask_text}}",
  "inputs_paths": {
    "analysis_type": "analysis_type",
    "skill_code": "skill_code",
    "source_id": "source_id",
    "related_table_names": "related_table_names",
    "metrics": "built.metrics",
    "top_tables": "built.structured.top_tables",
    "uncertain_standard_matches": "built.structured.uncertain_standard_matches",
    "query_focused": "built.structured.query_focused"
  }
}
```

## 5\. 椤甸潰鎿嶄綔姝ラ锛堥€愭锛?

### 5.1 閰嶇疆 Provider

1.  鎵撳紑 \`Agent涓嶱rompt -> 鎵ц寮曟搸閰嶇疆锛圥rovider锛塦
2.  鎵惧埌 `dify` 琛岋紝鐐?`缂栬緫`
3.  鎸夌 2.2 鑺傚～鍐欏苟淇濆瓨
4.  鐐?`娴嬭瘯`锛岀‘璁よ繑鍥炴垚鍔?

### 5.2 缁戝畾 Skill

1.  鎵撳紑 `Agent涓嶱rompt -> Skill閰嶇疆`
2.  瀵圭洰鏍?Skill 鐐?`缁戝畾`
3.  璁剧疆锛? - `Provider`: `dify`
    -   `Status`: `ACTIVE`
4.  绮樿创瀵瑰簲 `Request Template`
5.  绮樿创缁熶竴 `Response Mapping`
6.  鐐?`淇濆瓨`
7.  鐐?`鍙戝竷`

### 5.3 楠岃瘉鐢熸晥

1.  鍘?`AI鏅鸿兘瀵硅瘽闂暟` 鍙戣捣涓€娆¤ Skill 绫诲瀷闂
2.  鎵撳紑缁撴灉璇︽儏鐪嬶細
    -   `妯″瀷` 涓嶅簲闀挎湡鍥哄畾涓?`rule+stats-engine`
3.  鍘?`Skill缁戝畾 -> 鏃ュ織` 妫€鏌ワ細
    -   `Provider` 鏄惁涓?`dify`
    -   鏄惁鏈?HTTP 鐘舵€併€佽€楁椂銆乼oken

## 6\. 鍥炴粴涓庢晠闅滃鐞?

### 6.1 蹇€熷洖婊氬埌 local

鏂瑰紡涓€锛堟帹鑽愶級锛?

1.  Skill `缁戝畾` 涓妸 `Provider` 鏀瑰洖 `local`
2.  `Status` 淇濇寔 `ACTIVE`
3.  `淇濆瓨` + `鍙戝竷`

鏂瑰紡浜岋細

1.  鍦ㄧ粦瀹氭棩蹇椾腑鐐光€滃洖婊氬埌姝ょ増鏈€?

### 6.2 甯歌閿欒瀵圭収

1.  `Dify API key is missing`锛? - 妫€鏌?`Auth Secret Ref` 鏄惁涓?`DIFY_API_KEY`
    -   妫€鏌ュ鍣ㄥ唴鏄惁鍔犺浇浜嗘柊 `.env`
2.  `Dify endpoint is empty`锛? - Provider `Endpoint` 鏈～
3.  `HTTP 400`锛? - Dify 搴旂敤杈撳叆鍙橀噺瑕佹眰涓?`inputs_paths` 涓嶅尮閰?4. 涓€鐩村洖閫€ `rule+stats-engine`锛? - 缁戝畾鏈?`ACTIVE`
    -   Provider 鏈惎鐢? - Dify璋冪敤澶辫触鍚庤嚜鍔ㄩ檷绾?

## 7\. 鏈€浣冲疄璺?

1.  鍏堢敤 `general` Skill 璇曢€氾紝鍐嶆帹骞垮埌鍏朵粬 Skill銆?2. `inputs_paths` 鍏堝皯閲忓瓧娈碉紝璺戦€氬悗鍐嶉€愭澧炲姞锛岄伩鍏嶈緭鍏ヨ繃澶у鑷?400/瓒呮椂銆?3. 姣忔鍙樻洿鍙敼涓€涓淮搴︼紙Provider 鎴?Request 妯℃澘 鎴?Response 鏄犲皠锛夛紝鏂逛究瀹氫綅銆?4. 鍙戝竷鍓嶄繚鐣欏彲鍥炴粴鐗堟湰锛岄伩鍏嶇嚎涓婁腑鏂€?
