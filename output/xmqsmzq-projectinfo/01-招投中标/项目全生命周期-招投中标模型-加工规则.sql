-- =============================================================================
-- 项目全生命周期-招投中标模型 — 加工规则
-- 数据源：发改-公共资源交易中心 (DS-20260413-0C11638D / GGJY)
-- 层级：ODS 贴源 (ods.ods_xmqsmzq_*) → DWD 标准宽表 (dwd.dwd_xmqsmzq_*)
-- 设计说明：output/AI_ASK/项目全生命周期-招投中标模型-物理模型设计.md
-- 码表：ods.ods_xmqsmzq_code_field_mapping（由 public.standard_code_info/items 加载，见 §1.5）
-- =============================================================================
-- 假设：源表已同步至 ods_tdld.ods_tdld_{表名}（与 GGJY 源结构一致）。
-- Schema 约定（落地可按环境修改 CREATE SCHEMA）：
--   ods_tdld.*  贴源同步源表（ods_tdld_{源表}）
--   ods.*       本项目 ODS 层（ods_xmqsmzq_*、码表）
--   dwd.*       本项目 DWD 层（dwd_xmqsmzq_*）
--   public.*    标准码表（public.standard_code_info / public.standard_code_items）

-- =============================================================================
-- 第一部分：ODS 贴源层（41 张，源表 + etl_time）
-- =============================================================================

-- 1. cg_projectinfo 项目信息表
INSERT INTO ods.ods_xmqsmzq_cg_projectinfo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_projectinfo s;

-- 2. cg_chubufabao 初步发包方案表
INSERT INTO ods.ods_xmqsmzq_cg_chubufabao
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_chubufabao s;

-- 3. cg_projectextendinfo 项目信息扩展表
INSERT INTO ods.ods_xmqsmzq_cg_projectextendinfo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_projectextendinfo s;

-- 4. cg_zbprojectplan 招标项目计划
INSERT INTO ods.ods_xmqsmzq_cg_zbprojectplan
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zbprojectplan s;

-- 5. cg_biaoduaninfo 标段信息表
INSERT INTO ods.ods_xmqsmzq_cg_biaoduaninfo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_biaoduaninfo s;

-- 6. cg_biaoduantype 标段报名类型表
INSERT INTO ods.ods_xmqsmzq_cg_biaoduantype
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_biaoduantype s;

-- 7. cg_weituoinfo 委托代理信息表
INSERT INTO ods.ods_xmqsmzq_cg_weituoinfo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_weituoinfo s;

-- 8. cg_weituoandbd 委托和标段对应
INSERT INTO ods.ods_xmqsmzq_cg_weituoandbd
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_weituoandbd s;

-- 9. cg_zhaobiaogginfo 招标公告信息表
INSERT INTO ods.ods_xmqsmzq_cg_zhaobiaogginfo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zhaobiaogginfo s;

-- 10. cg_zhaobiaofilebeian 招标文件备案表
INSERT INTO ods.ods_xmqsmzq_cg_zhaobiaofilebeian
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zhaobiaofilebeian s;

-- 11. cg_zbggandbd 招标公告和标段对应表
INSERT INTO ods.ods_xmqsmzq_cg_zbggandbd
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zbggandbd s;

-- 12. cg_zbfileandbd 招标文件和标段对应表
INSERT INTO ods.ods_xmqsmzq_cg_zbfileandbd
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zbfileandbd s;

-- 13. cg_gzgonggao 建设工程更正公告
INSERT INTO ods.ods_xmqsmzq_cg_gzgonggao
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_gzgonggao s;

-- 14. cg_yaoqinginfo 邀请招标信息表
INSERT INTO ods.ods_xmqsmzq_cg_yaoqinginfo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_yaoqinginfo s;

-- 15. cg_chengqing 招标文件澄清备案表
INSERT INTO ods.ods_xmqsmzq_cg_chengqing
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_chengqing s;

-- 16. cg_zuigaoxianjia 最高限价备案表
INSERT INTO ods.ods_xmqsmzq_cg_zuigaoxianjia
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zuigaoxianjia s;

-- 17. cg_zishenwj 资审文件表
INSERT INTO ods.ods_xmqsmzq_cg_zishenwj
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zishenwj s;

-- 18. cg_zishengfileandbd 资审文件和标段
INSERT INTO ods.ods_xmqsmzq_cg_zishengfileandbd
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zishengfileandbd s;

-- 19. cg_toubiaodanwei 投标单位表
INSERT INTO ods.ods_xmqsmzq_cg_toubiaodanwei
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_toubiaodanwei s;

-- 20. cg_tbbm_danwei_multi 联合体报名单位列表
INSERT INTO ods.ods_xmqsmzq_cg_tbbm_danwei_multi
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_tbbm_danwei_multi s;

-- 21. cg_kaipingbiaoresult 标段开评标结果表
INSERT INTO ods.ods_xmqsmzq_cg_kaipingbiaoresult
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_kaipingbiaoresult s;

-- 22. cg_pingweibeian 评委备案表
INSERT INTO ods.ods_xmqsmzq_cg_pingweibeian
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_pingweibeian s;

-- 23. cg_pwbeianandbd 评委备案和标段对应
INSERT INTO ods.ods_xmqsmzq_cg_pwbeianandbd
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_pwbeianandbd s;

-- 24. cg_pingbiaopeople 评标人员
INSERT INTO ods.ods_xmqsmzq_cg_pingbiaopeople
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_pingbiaopeople s;

-- 25. cg_candidatepub 中标候选人公示
INSERT INTO ods.ods_xmqsmzq_cg_candidatepub
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_candidatepub s;

-- 26. cg_zhongbiaogs 中标公示
INSERT INTO ods.ods_xmqsmzq_cg_zhongbiaogs
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zhongbiaogs s;

-- 27. cg_zbgsandbd 中标公示对应标段表
INSERT INTO ods.ods_xmqsmzq_cg_zbgsandbd
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zbgsandbd s;

-- 28. cg_zhongbiaodetail 建设工程中标单位明细
INSERT INTO ods.ods_xmqsmzq_cg_zhongbiaodetail
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zhongbiaodetail s;

-- 29. cg_ggzhongbiaodetail 中标单位明细关联公告表
INSERT INTO ods.ods_xmqsmzq_cg_ggzhongbiaodetail
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_ggzhongbiaodetail s;

-- 30. cg_zhongbiaotzs 中标通知书表
INSERT INTO ods.ods_xmqsmzq_cg_zhongbiaotzs
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zhongbiaotzs s;

-- 31. cg_tzszhongbiaodetail 中标单位明细关联通知书表
INSERT INTO ods.ods_xmqsmzq_cg_tzszhongbiaodetail
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_tzszhongbiaodetail s;

-- 32. cg_zhongbiaojieguo 中标结果
INSERT INTO ods.ods_xmqsmzq_cg_zhongbiaojieguo
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_zhongbiaojieguo s;

-- 33. cg_projectrights 项目权限表
INSERT INTO ods.ods_xmqsmzq_cg_projectrights
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_projectrights s;

-- 34. cg_yichangbdhistory 异常情况处理历史
INSERT INTO ods.ods_xmqsmzq_cg_yichangbdhistory
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_yichangbdhistory s;

-- 35. cg_jiansheyeji 建设单位业绩
INSERT INTO ods.ods_xmqsmzq_cg_jiansheyeji
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_jiansheyeji s;

-- 36. cg_dailipeople 委托代理人员
INSERT INTO ods.ods_xmqsmzq_cg_dailipeople
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_dailipeople s;

-- 37. huiyuan_xinyongpingjia 信用评价信息
INSERT INTO ods.ods_xmqsmzq_huiyuan_xinyongpingjia
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_huiyuan_xinyongpingjia s;

-- 38. zhgl_attachinfo_huiyuan 附件关联表_会员
INSERT INTO ods.ods_xmqsmzq_zhgl_attachinfo_huiyuan
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_zhgl_attachinfo_huiyuan s;

-- 39. cg_caigoujh 采购计划表(新)
INSERT INTO ods.ods_xmqsmzq_cg_caigoujh
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_caigoujh s;

-- 40. cg_caigouyugao 采购预告表
INSERT INTO ods.ods_xmqsmzq_cg_caigouyugao
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_caigouyugao s;

-- 41. cg_caigouitem 采购清单
INSERT INTO ods.ods_xmqsmzq_cg_caigouitem
SELECT s.*, CURRENT_TIMESTAMP AS etl_time
FROM ods_tdld.ods_tdld_cg_caigouitem s;


-- =============================================================================
-- 1.5 ODS 代码字段映射码表（全量刷新，须在 DWD 加工前执行）
-- DDL：output/AI_ASK/ddl/ods_xmqsmzq_code_field_mapping.sql
-- 源：数据探查工具后端数据库：public.standard_code_info + public.standard_code_items（english_name = 字段名）
-- 维护：python scripts/_seed_ggjy_four_fields_standard_codes.py 写入标准码表后执行本段
-- =============================================================================

TRUNCATE TABLE ods.ods_xmqsmzq_code_field_mapping;

INSERT INTO ods.ods_xmqsmzq_code_field_mapping (
    field_name, field_name_cn, context_field, context_value,
    code_value, code_name, code_table_id, source_type, sort_order, is_enabled, etl_time
)
SELECT
    i.english_name AS field_name,
    i.code_name AS field_name_cn,
    CASE
        WHEN i.english_name = 'fabaotype'
             AND TRIM(COALESCE(it.parent_code, '')) <> ''
            THEN 'projectjiaoyitype'
        ELSE ''
    END AS context_field,
    CASE
        WHEN i.english_name = 'fabaotype'
             AND TRIM(COALESCE(it.parent_code, '')) <> ''
            THEN TRIM(it.parent_code)
        ELSE ''
    END AS context_value,
    TRIM(it.code_value) AS code_value,
    it.code_name,
    i.code_table_id,
    'standard_code' AS source_type,
    COALESCE(it.sort_order, 0) AS sort_order,
    (i.is_enabled AND it.is_enabled) AS is_enabled,
    CURRENT_TIMESTAMP AS etl_time
FROM public.standard_code_info i
INNER JOIN public.standard_code_items it ON it.code_table_id = i.code_table_id
WHERE i.is_enabled
  AND it.is_enabled
  AND i.english_name IS NOT NULL
  AND TRIM(i.english_name) <> ''
  AND TRIM(it.code_value) <> '';


-- =============================================================================
-- 第二部分：DWD 宽表（代码翻译统一关联 ods.ods_xmqsmzq_code_field_mapping）
-- 核心字段取值原则：优先 data_quality_results 完整率更高的来源；
--   项目/标段键（projectguid、projectno、projectname 等）以 cg_biaoduaninfo 为主表回补。
-- project_code（跨模型关联键）：统一取自 cg_projectinfo.investprojectcode（按 projectguid 取最新项目记录）。
-- fabaotype / fabaotype_desc：各 DWD 表统一取自 cg_chubufabao（fabaoguid）+ 标段 projectjiaoyitype 条件码表。
-- 执行：每段为 INSERT INTO dwd.dwd_* ... WITH ... SELECT；列顺序与 DWD DDL 一致。全量重跑可先 TRUNCATE dwd.dwd_* 目标表。
-- =============================================================================


-- =============================================================================
-- DWD-1：dwd.dwd_xmqsmzq_xmbdjbxxb 项目标段基本信息表
-- 颗粒度：biaoduanguid（项目+标段）
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_xmbdjbxxb
WITH bd_latest AS (
    SELECT a.*,
           ROW_NUMBER() OVER (
               PARTITION BY a.biaoduanguid
               ORDER BY a.operatedate DESC NULLS LAST, a.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_biaoduaninfo a
    WHERE a.biaoduanguid IS NOT NULL
),
project_latest AS (
    SELECT b.*,
           ROW_NUMBER() OVER (
               PARTITION BY b.projectguid
               ORDER BY b.operatedate DESC NULLS LAST, b.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_projectinfo b
    WHERE b.projectguid IS NOT NULL
)
SELECT
    a.biaoduanguid AS biaoduanguid /* 标段标识 */,
    a.projectguid AS projectguid /* 项目标识 */,
    a.fabaoguid AS fabaoguid /* 发包方标识 */,
    a.biaoduanno AS biaoduanno /* 标段编号 */,
    a.biaoduanname AS biaoduanname /* 标段名称 */,
    b.investprojectcode AS project_code /* 项目代码（跨模型关联键，cg_projectinfo.investprojectcode） */,
    a.projectno AS projectno /* 项目编号 */,
    a.projectname AS projectname /* 项目名称 */,
    a.fabaono AS fabaono /* 发包方编号 */,
    a.fabaoname AS fabaoname /* 发包方名称 */,
    a.xiaqucode AS xiaqucode /* 辖区代码 */,
    a.statuscode AS statuscode /* 状态代码 */,
    a.processcode AS processcode /* 流程代码 */,
    a.projectjiaoyitype AS projectjiaoyitype /* 项目交易类型 */,
    m_pjt.code_name AS projectjiaoyitype_desc /* 项目交易类型中文 */,
    cf.fabaotype AS fabaotype /* 发包类型（cg_chubufabao） */,
    m_ft.code_name AS fabaotype_desc /* 发包类型中文（随 projectjiaoyitype 变化） */,
    a.zhaobiaofangshi AS zhaobiaofangshi /* 招标方式 */,
    m_zbfs.code_name AS zhaobiaofangshi_desc /* 招标方式中文 */,
    a.zishentype AS zishentype /* 资审类型 */,
    a.zhaobiaotype AS zhaobiaotype /* 招标类型 */,
    m_zbt.code_name AS zhaobiaotype_desc /* 招标类型中文 */,
    a.dailiguid AS dailiguid /* 代理标识 */,
    a.dailiname AS dailiname /* 代理名称 */,
    a.dailiorgnum AS dailiorgnum /* 代理组织机构代码 */,
    a.jianshedanwei AS jianshedanwei /* 建设单位 */,
    a.jianshedanweiguid AS jianshedanweiguid /* 建设单位标识 */,
    a.jiansheunitorgnum AS jiansheunitorgnum /* 建设单位组织机构代码 */,
    a.kaibiaodate AS kaibiaodate /* 开标日期 */,
    a.bdfirsttype AS bdfirsttype /* 标段一级类型 */,
    a.bdsecondtype AS bdsecondtype /* 标段二级类型 */,
    a.bdthirdtype AS bdthirdtype /* 标段三级类型 */,
    CASE
        WHEN a.projectjiaoyitype IN ('A', 'M', 'E', 'LQ')
            THEN 1.0 * a.touzigusuan / 10000
        ELSE a.touzigusuan
    END AS touzigusuan /* 投资估算-万元 */,
    a.highprice AS highprice /* 最高限价 */,
    a.fabaodate AS fabaodate /* 发包日期 */,
    a.gongqi AS gongqi /* 工期 */,
    a.kcdwzzjgnum AS kcdwzzjgnum /* 勘察单位组织机构代码 */,
    a.sjdwzzjgnum AS sjdwzzjgnum /* 设计单位组织机构代码 */,
    a.shejidw AS shejidw /* 设计单位 */,
    a.jiaoyifenlei AS jiaoyifenlei /* 交易分类 */,
    a.operatedate AS operatedate /* 操作日期 */,
    a.zsfileopendate AS zsfileopendate /* 招标文件开放日期 */,
    a.caigouunit AS caigouunit /* 采购单位 */,
    a.zhongbiaoprice AS zhongbiaoprice /* 中标价格 */,
    a.zbfilelqfromdate AS zbfilelqfromdate /* 中标文件领取开始日期 */,
    a.zishenstatus AS zishenstatus /* 资审状态 */,
    a.bzjmoney AS bzjmoney /* 保证金金额 */,
    a.unifieddealcode AS unifieddealcode /* 统一交易代码 */,
    a.bzstatus AS bzstatus /* 保证金缴纳状态 */,
    b.investprojectcode AS investprojectcode /* 投资项目统一代码 */,
    b.xiaqucode AS xiaquname /* 项目所在行政区域 */,
    b.jianshedidian AS jianshedidian /* 项目所在分支机构 */,
    b.isimportanceproject AS isimportanceproject /* 是否重点项目 */,
    b.yongdino AS yongdino /* 核准/备案部门 */,
    b.kaigongdate AS kaigongdate /* 计划开工日期 */,
    b.jungongdate AS jungongdate /* 计划竣工日期 */,
    b.auditstatus AS auditstatus /* 审核状态 */,
    b.jianzhumianji AS jianzhumianji /* 建筑面积 */,
    b.guominjingjifenlei AS guominjingjifenlei /* 国民经济分类 */,
    b.guominjingjifenleiname AS guominjingjifenleiname /* 国民经济名称 */,
    b.jianshedidian11 AS jianshedidian11 /* 建设地点 */,
    b.projecttype AS projecttype /* 项目类型 */,
    b.projectfenlei AS projectfenlei /* 项目分类 */,
    b.sbr_unitname AS sbr_unitname /* 申报名称 */,
    b.sbr_date AS sbr_date /* 申报日期 */,
    b.zijinlaiyuan_swy AS zijinlaiyuan_swy /* 资金来源省万元 */,
    b.zijinlaiyuan_grwy AS zijinlaiyuan_grwy /* 资金来源个人万元 */,
    b.zijinlaiyuan_gjwy AS zijinlaiyuan_gjwy /* 资金来源（国家万元） */,
    b.zijinlaiyuan_dfwy AS zijinlaiyuan_dfwy /* 资金来源地方万元 */,
    b.zijinlaiyuan AS zijinlaiyuan /* 资金来源 */,
    b.zongtouzi AS zongtouzi /* 总投资 */,
    b.hezhuntype AS hezhuntype /* 核准类型 */,
    b.isimportanceproject AS isimportant /* 是否重大项目 */,
    a.rowguid AS biaoduan_rowguid,
    b.rowguid AS project_rowguid,
    CURRENT_TIMESTAMP AS etl_time /* 更新时间 */
FROM bd_latest a
LEFT JOIN project_latest b
       ON a.projectguid = b.projectguid
      AND b.rn = 1
LEFT JOIN ods.ods_xmqsmzq_cg_chubufabao cf
       ON cf.fabaoguid = a.fabaoguid
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_zbfs
       ON m_zbfs.field_name = 'zhaobiaofangshi'
      AND m_zbfs.is_enabled
      AND COALESCE(m_zbfs.context_field, '') = ''
      AND COALESCE(m_zbfs.context_value, '') = ''
      AND m_zbfs.code_value = TRIM(a.zhaobiaofangshi::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_zbt
       ON m_zbt.field_name = 'zhaobiaotype'
      AND m_zbt.is_enabled
      AND COALESCE(m_zbt.context_field, '') = ''
      AND COALESCE(m_zbt.context_value, '') = ''
      AND m_zbt.code_value = TRIM(a.zhaobiaotype::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_pjt
       ON m_pjt.field_name = 'projectjiaoyitype'
      AND m_pjt.is_enabled
      AND COALESCE(m_pjt.context_field, '') = ''
      AND COALESCE(m_pjt.context_value, '') = ''
      AND m_pjt.code_value = TRIM(a.projectjiaoyitype::TEXT)
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_ft
       ON m_ft.field_name = 'fabaotype'
      AND m_ft.is_enabled
      AND m_ft.context_field = 'projectjiaoyitype'
      AND m_ft.context_value = TRIM(a.projectjiaoyitype::TEXT)
      AND m_ft.code_value = TRIM(cf.fabaotype::TEXT)
WHERE a.rn = 1
  AND COALESCE(a.projectname, '') NOT LIKE '%国泰测试%'
  AND COALESCE(a.projectname, '') NOT LIKE '%新点测试%'
  AND COALESCE(a.projectname, '') NOT LIKE '测试%'
;


-- =============================================================================
-- DWD-2：dwd.dwd_xmqsmzq_zbggwjxxkb 招标公告文件宽表
-- 颗粒度：biaoduanguid（桥表去重后聚合公告/文件）
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_zbggwjxxkb
WITH zbgg_bd AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY biaoduanguid
               ORDER BY row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_zbggandbd
    WHERE biaoduanguid IS NOT NULL
),
zbfile_bd AS (
    SELECT *,
           ROW_NUMBER() OVER (
               PARTITION BY biaoduanguid
               ORDER BY row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_zbfileandbd
    WHERE biaoduanguid IS NOT NULL
),
gg_latest AS (
    SELECT gg.*,
           ROW_NUMBER() OVER (
               PARTITION BY gg.gonggaoguid
               ORDER BY gg.operatedate DESC NULLS LAST, gg.row_id DESC NULLS LAST
           ) AS rn_gg
    FROM ods.ods_xmqsmzq_cg_zhaobiaogginfo gg
),
file_latest AS (
    SELECT fb.*,
           ROW_NUMBER() OVER (
               PARTITION BY fb.beianguid
               ORDER BY fb.operatedate DESC NULLS LAST
           ) AS rn_file
    FROM ods.ods_xmqsmzq_cg_zhaobiaofilebeian fb
),
cq_agg AS (
    SELECT beianguid,
           COUNT(*) AS chengqing_count,
           MAX(operatedate) AS last_chengqing_date
    FROM ods.ods_xmqsmzq_cg_chengqing
    GROUP BY beianguid
),
project_latest AS (
    SELECT p.*,
           ROW_NUMBER() OVER (
               PARTITION BY p.projectguid
               ORDER BY p.operatedate DESC NULLS LAST, p.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_projectinfo p
    WHERE p.projectguid IS NOT NULL
)
SELECT
    bd.biaoduanguid AS biaoduanguid /* 标段GUID */,
    bd.biaoduanname AS biaoduan_name /* 标段名称 */,
    bd.biaoduanno AS biaoduan_no /* 标段编号 */,
    pj.investprojectcode AS project_code /* 项目代码（跨模型关联键，cg_projectinfo.investprojectcode） */,
    bd.projectguid AS projectguid /* 项目GUID */,
    bd.fabaoguid AS fabaoguid /* 发包方案GUID */,
    cf.fabaotype AS fabaotype /* 发包类型（cg_chubufabao） */,
    m_ft.code_name AS fabaotype_desc /* 发包类型中文（随 projectjiaoyitype 变化） */,
    bd.statuscode AS bid_status_code /* 标段状态码 */,
    bd.zhongbiaodanweiguid AS zhongbiao_danwei_guid /* 中标单位GUID */,
    bd.zhongbiaodanweiname AS zhongbiao_danwei_name /* 中标单位名称 */,
    bd.zhaobiaofangshi AS zhaobiaofangshi /* 招标方式 */,
    bd.zhaobiaotype AS zhaobiaotype /* 招标类型 */,
    gg.gonggaoguid AS gonggaoguid /* 公告GUID */,
    gg.gonggaono AS gonggao_no /* 公告编号 */,
    gg.gonggaotype AS gonggao_type /* 公告类型 */,
    gg.gonggaostatuscode AS gonggao_status_code /* 公告状态 */,
    gg.gonggaotitleex AS gonggao_title /* 公告标题 */,
    COALESCE(NULLIF(TRIM(bd.projectname::TEXT), ''), NULLIF(TRIM(gg.projectname::TEXT), '')) AS project_name /* 项目名称 */,
    COALESCE(NULLIF(TRIM(bd.projectno::TEXT), ''), NULLIF(TRIM(gg.projectno::TEXT), '')) AS project_no /* 项目编号 */,
    gg.bzjmoney AS deposit_amount /* 保证金金额 */,
    gg.gonggaoproperty AS gonggao_property /* 公告性质代码 */,
    gg.gonggaofromdate AS gonggao_plan_start_date /* 公告计划开始 */,
    gg.gonggaotodate AS gonggao_plan_end_date /* 公告计划结束 */,
    gg.gonggaorealfrom AS gonggao_real_start_date /* 公告实际开始 */,
    gg.gonggaorealto AS gonggao_real_end_date /* 公告实际结束 */,
    bd.kaibiaodate AS kaibiao_date /* 开标日期 */,
    gg.zbfileprice AS zb_file_price /* 招标文件售价 */,
    gg.qiyezizhiyaoqiu AS enterprise_qual_requirement /* 企业资质要求 */,
    gg.pmzizhiyaoqiu AS pm_qual_requirement /* 项目经理资质要求 */,
    gg.isallowunion AS is_allow_union /* 是否允许联合体 */,
    gg.jiafalianxiren AS owner_contact_name /* 甲方联系人 */,
    gg.jiafalianxirentel AS owner_contact_tel /* 甲方联系人电话 */,
    gg.projectaddr AS project_address /* 项目地址 */,
    fl.beianguid AS beianguid /* 招标文件备案GUID */,
    fl.zbfileno AS zb_file_no /* 招标文件编号 */,
    fl.zbfiletitle AS zb_file_title /* 招标文件标题 */,
    fl.zbfiledate AS zb_file_publish_date /* 招标文件发布时间 */,
    fl.bzjmoney AS deposit_amount_from_file /* 保证金金额（文件） */,
    fl.bzjenddate AS deposit_end_date /* 保证金截止日期 */,
    fl.zbfileenddate AS zb_file_end_date /* 招标文件截止时间 */,
    fl.toubiaoyxq AS bid_validity_period /* 投标有效期 */,
    fl.submitmethod AS bid_submit_method /* 投标文件递交方式 */,
    fl.isusewebztb AS is_use_web_bid /* 是否网上投标 */,
    fl.zbfileaddress AS zb_file_address /* 招标文件获取地址 */,
    cq.chengqing_count AS chengqing_count /* 澄清次数 */,
    cq.last_chengqing_date AS last_chengqing_date /* 最近澄清日期 */,
    bd.rowguid AS biaoduan_rowguid,
    CURRENT_TIMESTAMP AS etl_time
FROM ods.ods_xmqsmzq_cg_biaoduaninfo bd
LEFT JOIN project_latest pj
       ON pj.projectguid = bd.projectguid
      AND pj.rn = 1
LEFT JOIN ods.ods_xmqsmzq_cg_chubufabao cf
       ON cf.fabaoguid = bd.fabaoguid
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_ft
       ON m_ft.field_name = 'fabaotype'
      AND m_ft.is_enabled
      AND m_ft.context_field = 'projectjiaoyitype'
      AND m_ft.context_value = TRIM(bd.projectjiaoyitype::TEXT)
      AND m_ft.code_value = TRIM(cf.fabaotype::TEXT)
LEFT JOIN zbgg_bd gb ON gb.biaoduanguid = bd.biaoduanguid AND gb.rn = 1
LEFT JOIN gg_latest gg ON gg.gonggaoguid = gb.gonggaoguid AND gg.rn_gg = 1
LEFT JOIN zbfile_bd fb ON fb.biaoduanguid = bd.biaoduanguid AND fb.rn = 1
LEFT JOIN file_latest fl ON fl.beianguid = fb.beianguid AND fl.rn_file = 1
LEFT JOIN cq_agg cq ON cq.beianguid = fl.beianguid
WHERE bd.biaoduanguid IS NOT NULL
;

-- =============================================================================
-- DWD-3：dwd.dwd_xmqsmzq_tbxxkb 投标报名宽表
-- 颗粒度：biaoduanguid + danweiguid（取最新报名记录）
-- 由于数据量较大，不创建物理表，不执行insert语句，改由 dwd.dwd_ztbxwtz_qytbjlb 创建视图而来
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_tbxxkb
WITH tb_latest AS (
    SELECT t.*,
           ROW_NUMBER() OVER (
               PARTITION BY t.biaoduanguid, t.danweiguid
               ORDER BY t.operatedate DESC NULLS LAST, t.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_toubiaodanwei t
    WHERE t.biaoduanguid IS NOT NULL
      AND t.danweiguid IS NOT NULL
      AND TRIM(t.danweiguid) <> ''
),
bd_latest AS (
    SELECT bd.*,
           ROW_NUMBER() OVER (
               PARTITION BY bd.biaoduanguid
               ORDER BY bd.operatedate DESC NULLS LAST, bd.row_id DESC NULLS LAST
           ) AS rn_bd
    FROM ods.ods_xmqsmzq_cg_biaoduaninfo bd
    WHERE bd.biaoduanguid IS NOT NULL
),
multi_agg AS (
    SELECT
        m.biaoduanguid,
        m.danweiguid,
        STRING_AGG(DISTINCT TRIM(m.danweiname::TEXT), ';' ORDER BY TRIM(m.danweiname::TEXT)) AS consortium_members
    FROM ods.ods_xmqsmzq_cg_tbbm_danwei_multi m
    GROUP BY m.biaoduanguid, m.danweiguid
),
project_latest AS (
    SELECT p.*,
           ROW_NUMBER() OVER (
               PARTITION BY p.projectguid
               ORDER BY p.operatedate DESC NULLS LAST, p.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_projectinfo p
    WHERE p.projectguid IS NOT NULL
)
SELECT
    t.biaoduanguid AS biaoduanguid /* 标段GUID */,
    b.biaoduanno AS biaoduan_no /* 标段编号 */,
    b.biaoduanname AS biaoduan_name /* 标段名称 */,
    b.projectguid AS projectguid /* 项目GUID */,
    pj.investprojectcode AS project_code /* 项目代码（跨模型关联键，cg_projectinfo.investprojectcode） */,
    b.projectno AS project_no /* 项目编号 */,
    b.projectname AS project_name /* 项目名称 */,
    b.fabaoguid AS fabaoguid /* 发包方案GUID */,
    cf.fabaotype AS fabaotype /* 发包类型（cg_chubufabao） */,
    m_ft.code_name AS fabaotype_desc /* 发包类型中文（随 projectjiaoyitype 变化） */,
    t.danweiguid AS danweiguid /* 投标单位GUID */,
    t.danweiname AS danwei_name /* 投标单位名称 */,
    t.danweitype AS danwei_type /* 单位类型 */,
    t.unitorgnum AS danwei_org_code /* 单位组织机构代码 */,
    t.faren AS legal_person_name /* 法人姓名 */,
    t.lianxiren AS contact_name /* 联系人 */,
    t.lixirentel AS contact_tel /* 联系电话 */,
    t.baomingtype AS signup_type /* 报名类型 */,
    t.isbaoming AS is_signup /* 是否报名 */,
    t.isdecrypted AS is_decrypted /* 是否已解密 */,
    t.qiandaostatus AS sign_in_status /* 签到状态 */,
    t.isfangqi AS is_quit_bid /* 是否放弃投标 */,
    t.isfeibiao AS is_invalid_bid /* 是否废标 */,
    t.feibiaoreason AS invalid_bid_reason /* 废标原因 */,
    t.iszhongbiao AS is_win_bid /* 是否中标 */,
    t.bzjgetnum AS deposit_pay_code /* 保证金缴纳码 */,
    t.jiaonabzj AS deposit_pay_amount /* 保证金缴纳金额 */,
    t.bzjbackdate AS deposit_back_date /* 保证金退回日期 */,
    t.orderno AS payment_order_no /* 缴费流水号 */,
    t.kaihubank AS bank_name /* 开户行 */,
    t.kaihuaccount AS bank_account /* 账号 */,
    t.iszishenpass AS is_zishen_pass /* 资审是否通过 */,
    t.zspaiming AS zishen_rank /* 资审排名 */,
    t.pmguid AS project_manager_guid /* 项目经理GUID */,
    t.pmname AS project_manager_name /* 项目经理姓名 */,
    t.pmtype AS project_manager_type /* 项目经理类型 */,
    t.pmcode AS project_manager_code /* 项目经理代码 */,
    t.pmdengji AS project_manager_level /* 项目经理等级 */,
    t.toubiaoprice AS toubiao_price /* 投标报价 */,
    t.zhongbiaoprice AS zhongbiao_price /* 中标报价 */,
    t.zhongbiaopricedw AS zhongbiao_price_unit /* 中标报价单位 */,
    ma.consortium_members AS consortium_members /* 联合体成员单位 */,
    t.operatedate AS operate_date /* 操作日期 */,
    t.rowguid AS toubiao_rowguid,
    CURRENT_TIMESTAMP AS etl_time
FROM tb_latest t
LEFT JOIN bd_latest b ON b.biaoduanguid = t.biaoduanguid AND b.rn_bd = 1
LEFT JOIN project_latest pj
       ON pj.projectguid = b.projectguid
      AND pj.rn = 1
LEFT JOIN ods.ods_xmqsmzq_cg_chubufabao cf
       ON cf.fabaoguid = b.fabaoguid
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_ft
       ON m_ft.field_name = 'fabaotype'
      AND m_ft.is_enabled
      AND m_ft.context_field = 'projectjiaoyitype'
      AND m_ft.context_value = TRIM(b.projectjiaoyitype::TEXT)
      AND m_ft.code_value = TRIM(cf.fabaotype::TEXT)
LEFT JOIN multi_agg ma
       ON ma.biaoduanguid = t.biaoduanguid AND ma.danweiguid = t.danweiguid
WHERE t.rn = 1
;


-- =============================================================================
-- DWD-4：dwd.dwd_xmqsmzq_kpbjgxxkb 开评标结果宽表
-- 颗粒度：biaoduanguid
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_kpbjgxxkb
WITH kp_latest AS (
    SELECT k.*,
           ROW_NUMBER() OVER (
               PARTITION BY k.biaoduanguid
               ORDER BY k.operatedate DESC NULLS LAST, k.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_kaipingbiaoresult k
    WHERE k.biaoduanguid IS NOT NULL
      AND k.biaoduanguid not like  '%TRIAL%'
),
pw_agg AS (
    SELECT
        pw.biaoduanguid,
        COUNT(DISTINCT p.rowguid) AS pingwei_beian_count
    FROM ods.ods_xmqsmzq_cg_pwbeianandbd pw
    LEFT JOIN ods.ods_xmqsmzq_cg_pingweibeian p ON p.rowguid = pw.rowguid
    WHERE pw.biaoduanguid IS NOT NULL
    GROUP BY pw.biaoduanguid
),
bd_latest AS (
    SELECT bd.*,
           ROW_NUMBER() OVER (
               PARTITION BY bd.biaoduanguid
               ORDER BY bd.operatedate DESC NULLS LAST, bd.row_id DESC NULLS LAST
           ) AS rn_bd
    FROM ods.ods_xmqsmzq_cg_biaoduaninfo bd
    WHERE bd.biaoduanguid IS NOT NULL
),
project_latest AS (
    SELECT p.*,
           ROW_NUMBER() OVER (
               PARTITION BY p.projectguid
               ORDER BY p.operatedate DESC NULLS LAST, p.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_projectinfo p
    WHERE p.projectguid IS NOT NULL
)
SELECT
    k.biaoduanguid AS biaoduanguid /* 标段GUID */,
    bd.biaoduanno AS biaoduan_no /* 标段编号 */,
    bd.biaoduanname AS biaoduan_name /* 标段名称 */,
    bd.projectguid AS projectguid /* 项目GUID（标段表完整率100%，开评标结果表为0%） */,
    pj.investprojectcode AS project_code /* 项目代码（跨模型关联键，cg_projectinfo.investprojectcode） */,
    bd.projectname AS project_name /* 项目名称 */,
    bd.projectno AS project_no /* 项目编号 */,
    bd.fabaoguid AS fabaoguid /* 发包方案GUID */,
    cf.fabaotype AS fabaotype /* 发包类型（cg_chubufabao） */,
    m_ft.code_name AS fabaotype_desc /* 发包类型中文（随 projectjiaoyitype 变化） */,
    bd.statuscode AS audit_status_code /* 标段状态码（完整率100%，替代开评标结果auditstatus） */,
    bd.processcode AS current_step_name /* 流程代码（完整率95%，替代开评标结果currentstepname） */,
    k.pingbiaotype AS pingbiao_type /* 评标方式 */,
    k.pbaddress AS pingbiao_address /* 评标地点 */,
    k.pbcontent AS pingbiao_content /* 评标内容摘要 */,
    k.frirstdanweiguid AS first_rank_danwei_guid /* 第一中标候选人单位GUID */,
    k.frirstdanweiname AS first_rank_danwei_name /* 第一中标候选人单位名称 */,
    k.seconddanweiguid AS second_rank_danwei_guid /* 第二中标候选人单位GUID */,
    k.seconddanweiname AS second_rank_danwei_name /* 第二中标候选人单位名称 */,
    k.thirddanweiguid AS third_rank_danwei_guid /* 第三中标候选人单位GUID */,
    k.thirddanweiname AS third_rank_danwei_name /* 第三中标候选人单位名称 */,
    bd.kaibiaodate AS kaibiao_date /* 开标日期 */,
    bd.pingbiaodate AS pingbiao_date /* 评标日期 */,
    pw.pingwei_beian_count AS pingwei_beian_count /* 评委备案数 */,
    k.rowguid AS kaipingbiao_rowguid,
    CURRENT_TIMESTAMP AS etl_time
FROM kp_latest k
LEFT JOIN pw_agg pw ON pw.biaoduanguid = k.biaoduanguid
LEFT JOIN bd_latest bd ON bd.biaoduanguid = k.biaoduanguid AND bd.rn_bd = 1
LEFT JOIN project_latest pj
       ON pj.projectguid = bd.projectguid
      AND pj.rn = 1
LEFT JOIN ods.ods_xmqsmzq_cg_chubufabao cf
       ON cf.fabaoguid = bd.fabaoguid
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_ft
       ON m_ft.field_name = 'fabaotype'
      AND m_ft.is_enabled
      AND m_ft.context_field = 'projectjiaoyitype'
      AND m_ft.context_value = TRIM(bd.projectjiaoyitype::TEXT)
      AND m_ft.code_value = TRIM(cf.fabaotype::TEXT)
WHERE k.rn = 1
;


-- =============================================================================
-- DWD-5：dwd.dwd_xmqsmzq_zbgsmxkb 中标公示明细宽表
-- 颗粒度：biaoduanguid（每标段取最新中标明细）
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_zbgsmxkb
WITH detail_latest AS (
    SELECT
        t.*,
        '1'::TEXT AS iszhongbiao,
        ROW_NUMBER() OVER (
            PARTITION BY t.biaoduanguid
            ORDER BY t.operatedate DESC NULLS LAST, t.row_id DESC NULLS LAST
        ) AS rn
    FROM ods.ods_xmqsmzq_cg_zhongbiaodetail t
    WHERE t.biaoduanguid IS NOT NULL
),
bd_latest AS (
    SELECT bd.*,
           ROW_NUMBER() OVER (
               PARTITION BY bd.biaoduanguid
               ORDER BY bd.operatedate DESC NULLS LAST, bd.row_id DESC NULLS LAST
           ) AS rn_bd
    FROM ods.ods_xmqsmzq_cg_biaoduaninfo bd
    WHERE bd.biaoduanguid IS NOT NULL
),
gs_latest AS (
    SELECT g.*,
           ROW_NUMBER() OVER (
               PARTITION BY g.gonggaoguid
               ORDER BY g.operatedate DESC NULLS LAST
           ) AS rn_gs
    FROM ods.ods_xmqsmzq_cg_zhongbiaogs g
),
project_latest AS (
    SELECT p.*,
           ROW_NUMBER() OVER (
               PARTITION BY p.projectguid
               ORDER BY p.operatedate DESC NULLS LAST, p.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_projectinfo p
    WHERE p.projectguid IS NOT NULL
)
SELECT
    d.biaoduanguid AS biaoduanguid /* 标段GUID */,
    b.biaoduanno AS biaoduan_no /* 标段编号 */,
    b.biaoduanname AS biaoduan_name /* 标段名称 */,
    b.projectguid AS projectguid /* 项目GUID */,
    pj.investprojectcode AS project_code /* 项目代码（跨模型关联键，cg_projectinfo.investprojectcode） */,
    b.projectno AS project_no /* 项目编号 */,
    b.projectname AS project_name /* 项目名称 */,
    b.fabaoguid AS fabaoguid /* 发包方案GUID */,
    cf.fabaotype AS fabaotype /* 发包类型（cg_chubufabao） */,
    m_ft.code_name AS fabaotype_desc /* 发包类型中文（随 projectjiaoyitype 变化） */,
    d.iszhongbiao AS iszhongbiao /* 是否中标 */,
    d.danweiguid AS danweiguid /* 中标单位GUID */,
    d.danweiname AS danwei_name /* 中标单位名称 */,
    d.zhongbiaomoney AS zhongbiao_money /* 中标金额 */,
    d.zhongbiaoprice AS zhongbiao_price /* 中标报价 */,
    d.zhongbiaopricedw AS zhongbiao_price_unit /* 中标报价单位 */,
    d.startingprice AS bid_starting_price /* 起始价 */,
    d.startingpriceunit AS bid_starting_price_unit /* 起始价单位 */,
    d.gongqi AS gongqi /* 工期 */,
    d.zhiliang AS quality_requirement /* 质量要求 */,
    d.lianxirenphone AS contact_tel /* 联系电话 */,
    d.pmname AS project_manager_name /* 项目经理姓名 */,
    d.pmzhengno AS project_manager_cert_no /* 项目经理证书号 */,
    d.danweizizhi AS danwei_qual_name /* 单位资质名称 */,
    d.danweizizhino AS danwei_qual_no /* 单位资质证书号 */,
    d.zbrunitorgnum AS danwei_org_code /* 中标单位组织机构代码 */,
    d.gonggaoguid AS gonggaoguid /* 公示公告GUID */,
    gs.gonggaotitle AS zhongbiao_gonggao_title /* 中标公示标题 */,
    gs.gonggaotitleex AS zhongbiao_gonggao_title_ex /* 中标公示扩展标题 */,
    gs.gonggaofabudate AS gonggao_publish_date /* 公告发布日期 */,
    gs.gonggaostatus AS gonggao_status /* 公告状态 */,
    gs.complaintnum AS complaint_count /* 投诉数 */,
    gs.objectionnum AS objection_count /* 异议数 */,
    gs.isbiangeng AS is_changed /* 是否变更 */,
    gs.gsfromdate AS pub_from_time /* 公示开始时间 */,
    gs.gstodate AS pub_to_time /* 公示结束时间 */,
    d.rowguid AS zhongbiao_detail_rowguid,
    CURRENT_TIMESTAMP AS etl_time
FROM detail_latest d
LEFT JOIN bd_latest b
       ON b.biaoduanguid = d.biaoduanguid
      AND b.rn_bd = 1
LEFT JOIN project_latest pj
       ON pj.projectguid = b.projectguid
      AND pj.rn = 1
LEFT JOIN ods.ods_xmqsmzq_cg_chubufabao cf
       ON cf.fabaoguid = b.fabaoguid
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_ft
       ON m_ft.field_name = 'fabaotype'
      AND m_ft.is_enabled
      AND m_ft.context_field = 'projectjiaoyitype'
      AND m_ft.context_value = TRIM(b.projectjiaoyitype::TEXT)
      AND m_ft.code_value = TRIM(cf.fabaotype::TEXT)
LEFT JOIN gs_latest gs
       ON gs.gonggaoguid = d.gonggaoguid
      AND gs.rn_gs = 1
WHERE d.rn = 1
;


-- =============================================================================
-- DWD-6：dwd.dwd_xmqsmzq_zbtzsjgkb 中标通知书结果宽表
-- 颗粒度：biaoduanguid + danweiguid
-- =============================================================================
INSERT INTO dwd.dwd_xmqsmzq_zbtzsjgkb
WITH tzs_latest AS (
    SELECT z.*,
           ROW_NUMBER() OVER (
               PARTITION BY z.biaoduanguid, z.danweiguid
               ORDER BY z.operatedate DESC NULLS LAST, z.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_zhongbiaotzs z
    WHERE z.biaoduanguid IS NOT NULL
),
jg_latest AS (
    SELECT j.*,
           ROW_NUMBER() OVER (
               PARTITION BY j.biaoduanguid
               ORDER BY j.operatedate DESC NULLS LAST
           ) AS rn_jg
    FROM ods.ods_xmqsmzq_cg_zhongbiaojieguo j
),
bd_latest AS (
    SELECT bd.*,
           ROW_NUMBER() OVER (
               PARTITION BY bd.biaoduanguid
               ORDER BY bd.operatedate DESC NULLS LAST, bd.row_id DESC NULLS LAST
           ) AS rn_bd
    FROM ods.ods_xmqsmzq_cg_biaoduaninfo bd
    WHERE bd.biaoduanguid IS NOT NULL
),
tzs_detail_latest AS (
    SELECT d.*,
           ROW_NUMBER() OVER (
               PARTITION BY d.biaoduanguid, d.danweiguid
               ORDER BY d.operatedate DESC NULLS LAST, d.row_id DESC NULLS LAST
           ) AS rn_d
    FROM ods.ods_xmqsmzq_cg_tzszhongbiaodetail d
    WHERE d.biaoduanguid IS NOT NULL
      AND d.danweiguid IS NOT NULL
),
project_latest AS (
    SELECT p.*,
           ROW_NUMBER() OVER (
               PARTITION BY p.projectguid
               ORDER BY p.operatedate DESC NULLS LAST, p.row_id DESC NULLS LAST
           ) AS rn
    FROM ods.ods_xmqsmzq_cg_projectinfo p
    WHERE p.projectguid IS NOT NULL
)
SELECT
    z.biaoduanguid AS biaoduanguid /* 标段GUID */,
    bd.biaoduanno AS biaoduan_no /* 标段编号 */,
    bd.biaoduanname AS biaoduan_name /* 标段名称 */,
    z.danweiguid AS danweiguid /* 中标单位GUID */,
    z.danweiname AS danwei_name /* 中标单位名称 */,
    z.tongzhishuno AS notice_no /* 中标通知书编号 */,
    z.tzsprojectname AS notice_project_name /* 通知书项目名称 */,
    z.zhongbiaoprice AS zhongbiao_price /* 中标价格 */,
    z.gongqi AS gongqi /* 工期 */,
    z.quailty AS quality_requirement /* 质量要求 */,
    z.hetongday AS contract_sign_days /* 合同签订天数 */,
    z.senddate AS notice_send_date /* 发书日期 */,
    z.yuedingaddress AS contract_address /* 约定地点 */,
    z.senddanweiguid AS send_danwei_guid /* 发送单位GUID */,
    z.senddanweiname AS send_danwei_name /* 发送单位名称 */,
    z.jieguoguid AS jieguo_guid /* 中标结果GUID */,
    COALESCE(NULLIF(TRIM(bd.projectguid::TEXT), ''), NULLIF(TRIM(jg.projectguid::TEXT), '')) AS projectguid /* 项目GUID */,
    pj.investprojectcode AS project_code /* 项目代码（跨模型关联键，cg_projectinfo.investprojectcode） */,
    COALESCE(NULLIF(TRIM(bd.projectname::TEXT), ''), NULLIF(TRIM(jg.projectname::TEXT), '')) AS project_name /* 项目名称 */,
    COALESCE(NULLIF(TRIM(bd.projectno::TEXT), ''), NULLIF(TRIM(jg.projectno::TEXT), '')) AS project_no /* 项目编号 */,
    bd.fabaoguid AS fabaoguid /* 发包方案GUID */,
    cf.fabaotype AS fabaotype /* 发包类型（cg_chubufabao） */,
    m_ft.code_name AS fabaotype_desc /* 发包类型中文（随 projectjiaoyitype 变化） */,
    bd.kaibiaodate AS kaibiao_date /* 开标日期 */,
    jg.zhongbiaodwguid AS zhongbiao_danwei_guid /* 中标单位GUID（结果表） */,
    jg.zhongbiaodw AS zhongbiao_danwei_name /* 中标单位名称（结果表） */,
    jg.zhongbiaojine AS zhongbiao_money /* 中标金额 */,
    jg.chengjiaoprice AS deal_price /* 成交价 */,
    jg.winbiddate AS winbid_date /* 中标日期 */,
    jg.zhaobiaofangshi AS zhaobiao_method_code /* 招标方式代码 */,
    td.zhongbiaomoney AS detail_zhongbiao_money /* 通知书明细中标金额 */,
    td.zhiliang AS detail_quality_requirement /* 明细质量要求 */,
    td.pmname AS detail_project_manager_name /* 明细项目经理 */,
    td.pmzhengno AS detail_project_manager_cert_no /* 明细项目经理证书号 */,
    td.danweizizhi AS detail_danwei_qual_name /* 明细单位资质 */,
    td.zbrunitorgnum AS detail_danwei_org_code /* 明细组织机构代码 */,
    z.operatedate AS tzs_operate_date /* 通知书操作日期 */,
    z.rowguid AS zhongbiaotzs_rowguid,
    td.rowguid AS tzs_detail_rowguid,
    CURRENT_TIMESTAMP AS etl_time
FROM tzs_latest z
LEFT JOIN jg_latest jg ON jg.biaoduanguid = z.biaoduanguid AND jg.rn_jg = 1
LEFT JOIN bd_latest bd ON bd.biaoduanguid = z.biaoduanguid AND bd.rn_bd = 1
LEFT JOIN project_latest pj
       ON pj.projectguid = COALESCE(
               NULLIF(TRIM(bd.projectguid::TEXT), ''),
               NULLIF(TRIM(jg.projectguid::TEXT), '')
           )
      AND pj.rn = 1
LEFT JOIN ods.ods_xmqsmzq_cg_chubufabao cf
       ON cf.fabaoguid = bd.fabaoguid
LEFT JOIN ods.ods_xmqsmzq_code_field_mapping m_ft
       ON m_ft.field_name = 'fabaotype'
      AND m_ft.is_enabled
      AND m_ft.context_field = 'projectjiaoyitype'
      AND m_ft.context_value = TRIM(bd.projectjiaoyitype::TEXT)
      AND m_ft.code_value = TRIM(cf.fabaotype::TEXT)
LEFT JOIN tzs_detail_latest td
       ON td.biaoduanguid = z.biaoduanguid
      AND td.danweiguid = z.danweiguid
      AND td.rn_d = 1
WHERE z.rn = 1
;


-- =============================================================================
-- 第三部分：质量校验 SQL（颗粒度与行数对账）
-- =============================================================================

-- 1) ODS 贴源行数 vs 源表（示例：标段）
-- SELECT 'ods_tdld' AS layer, COUNT(*) FROM ods_tdld.ods_tdld_cg_biaoduaninfo
-- UNION ALL
-- SELECT 'ods_xmqsmzq', COUNT(*) FROM ods.ods_xmqsmzq_cg_biaoduaninfo;

-- 2) DWD 项目标段基本信息宽表颗粒度
-- SELECT COUNT(*) AS total_rows,
--        COUNT(DISTINCT biaoduanguid) AS distinct_biaoduan
-- FROM dwd.dwd_xmqsmzq_xmbdjbxxb;
-- 期望：total_rows = distinct_biaoduan

-- 3) DWD 投标宽表颗粒度
-- SELECT COUNT(*) AS total_rows,
--        COUNT(DISTINCT biaoduanguid || '|' || danweiguid) AS distinct_keys
-- FROM dwd.dwd_xmqsmzq_tbxxkb;

-- 4) 招标宽表无扇出：标段数应接近 xmbdjbxxb
-- SELECT (SELECT COUNT(DISTINCT biaoduanguid) FROM dwd.dwd_xmqsmzq_xmbdjbxxb) AS bd_cnt,
--        (SELECT COUNT(DISTINCT biaoduanguid) FROM dwd.dwd_xmqsmzq_zbggwjxxkb) AS zbgg_cnt;

-- 5) 投标源表与 DWD 量级（全量时）
-- SELECT COUNT(*) FROM ods.ods_xmqsmzq_cg_toubiaodanwei;
-- SELECT COUNT(*) FROM dwd.dwd_xmqsmzq_tbxxkb;
