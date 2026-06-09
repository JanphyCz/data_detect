# DWD DDL 字段类型复核

依据 `datasource_fields.data_type`（源库 GGJY）与加工规则中的 `别名.字段` 解析。

| DWD表 | 列名 | 表达式(截断) | DDL类型 | 推断来源 |
|-------|------|--------------|---------|----------|
| dwd_xmqsmzq_xmbdjbxxb | biaoduanguid | `a.biaoduanguid` | character varying(36) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projectguid | `a.projectguid` | character varying(36) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | fabaoguid | `a.fabaoguid` | character varying(36) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | biaoduanno | `a.biaoduanno` | character varying(500) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | biaoduanname | `a.biaoduanname` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | project_code | `b.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projectno | `a.projectno` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projectname | `a.projectname` | character varying(150) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | fabaono | `a.fabaono` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | fabaoname | `a.fabaoname` | character varying(100) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | xiaqucode | `a.xiaqucode` | character varying(12) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | statuscode | `a.statuscode` | integer | datasource |
| dwd_xmqsmzq_xmbdjbxxb | processcode | `a.processcode` | integer | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projectjiaoyitype | `a.projectjiaoyitype` | character varying(5) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projectjiaoyitype_desc | `m_pjt.code_name` | text | mapping |
| dwd_xmqsmzq_xmbdjbxxb | fabaotype | `cf.fabaotype` | character varying(10) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | fabaotype_desc | `m_ft.code_name` | text | mapping |
| dwd_xmqsmzq_xmbdjbxxb | zhaobiaofangshi | `a.zhaobiaofangshi` | character varying(5) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zhaobiaofangshi_desc | `m_zbfs.code_name` | text | mapping |
| dwd_xmqsmzq_xmbdjbxxb | zishentype | `a.zishentype` | character varying(5) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zhaobiaotype | `a.zhaobiaotype` | integer | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zhaobiaotype_desc | `m_zbt.code_name` | text | mapping |
| dwd_xmqsmzq_xmbdjbxxb | dailiguid | `a.dailiguid` | character varying(36) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | dailiname | `a.dailiname` | character varying(80) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | dailiorgnum | `a.dailiorgnum` | character varying(18) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jianshedanwei | `a.jianshedanwei` | character varying(250) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jianshedanweiguid | `a.jianshedanweiguid` | character varying(100) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jiansheunitorgnum | `a.jiansheunitorgnum` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | kaibiaodate | `a.kaibiaodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | bdfirsttype | `a.bdfirsttype` | character varying(20) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | bdsecondtype | `a.bdsecondtype` | character varying(4) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | bdthirdtype | `a.bdthirdtype` | character varying(100) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | touzigusuan | `CASE WHEN a.projectjiaoyitype IN ('A', 'M', 'E', 'LQ') THEN ` | numeric(20,4) | expr+datasource |
| dwd_xmqsmzq_xmbdjbxxb | highprice | `a.highprice` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | fabaodate | `a.fabaodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | gongqi | `a.gongqi` | integer | datasource |
| dwd_xmqsmzq_xmbdjbxxb | kcdwzzjgnum | `a.kcdwzzjgnum` | character varying(18) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | sjdwzzjgnum | `a.sjdwzzjgnum` | character varying(18) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | shejidw | `a.shejidw` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jiaoyifenlei | `a.jiaoyifenlei` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | operatedate | `a.operatedate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zsfileopendate | `a.zsfileopendate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | caigouunit | `a.caigouunit` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zhongbiaoprice | `a.zhongbiaoprice` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zbfilelqfromdate | `a.zbfilelqfromdate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zishenstatus | `a.zishenstatus` | integer | datasource |
| dwd_xmqsmzq_xmbdjbxxb | bzjmoney | `a.bzjmoney` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | unifieddealcode | `a.unifieddealcode` | character varying(360) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | bzstatus | `a.bzstatus` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | investprojectcode | `b.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | xiaquname | `b.xiaqucode` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jianshedidian | `b.jianshedidian` | character varying(500) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | isimportanceproject | `b.isimportanceproject` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | yongdino | `b.yongdino` | character varying(100) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | kaigongdate | `b.kaigongdate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jungongdate | `b.jungongdate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | auditstatus | `b.auditstatus` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jianzhumianji | `b.jianzhumianji` | numeric(18,2) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | guominjingjifenlei | `b.guominjingjifenlei` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | guominjingjifenleiname | `b.guominjingjifenleiname` | character varying(200) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | jianshedidian11 | `b.jianshedidian11` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projecttype | `b.projecttype` | character varying(100) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | projectfenlei | `b.projectfenlei` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | sbr_unitname | `b.sbr_unitname` | character varying(500) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | sbr_date | `b.sbr_date` | timestamp without time zone | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_swy | `b.zijinlaiyuan_swy` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_grwy | `b.zijinlaiyuan_grwy` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_gjwy | `b.zijinlaiyuan_gjwy` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_dfwy | `b.zijinlaiyuan_dfwy` | double precision | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan | `b.zijinlaiyuan` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | zongtouzi | `b.zongtouzi` | numeric(18,6) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | hezhuntype | `b.hezhuntype` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | isimportant | `b.isimportanceproject` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | biaoduan_rowguid | `a.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | project_rowguid | `b.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_xmbdjbxxb | etl_time | `CURRENT_TIMESTAMP` | timestamp without time zone | expr |
| dwd_xmqsmzq_zbggwjxxkb | biaoduanguid | `bd.biaoduanguid` | character varying(36) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | biaoduan_name | `bd.biaoduanname` | character varying(200) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | biaoduan_no | `bd.biaoduanno` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | project_code | `pj.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | projectguid | `bd.projectguid` | character varying(36) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | fabaoguid | `bd.fabaoguid` | character varying(36) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | fabaotype | `cf.fabaotype` | character varying(10) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | fabaotype_desc | `m_ft.code_name` | text | mapping |
| dwd_xmqsmzq_zbggwjxxkb | bid_status_code | `bd.statuscode` | integer | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zhongbiao_danwei_guid | `bd.zhongbiaodanweiguid` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zhongbiao_danwei_name | `bd.zhongbiaodanweiname` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zhaobiaofangshi | `bd.zhaobiaofangshi` | character varying(5) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zhaobiaotype | `bd.zhaobiaotype` | integer | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggaoguid | `gg.gonggaoguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_no | `gg.gonggaono` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_type | `gg.gonggaotype` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_status_code | `gg.gonggaostatuscode` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_title | `gg.gonggaotitleex` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | project_name | `COALESCE(NULLIF(TRIM(bd.projectname::TEXT), ''), NULLIF(TRIM` | text | expr |
| dwd_xmqsmzq_zbggwjxxkb | project_no | `COALESCE(NULLIF(TRIM(bd.projectno::TEXT), ''), NULLIF(TRIM(g` | text | expr |
| dwd_xmqsmzq_zbggwjxxkb | deposit_amount | `gg.bzjmoney` | numeric(18,0) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_property | `gg.gonggaoproperty` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_plan_start_date | `gg.gonggaofromdate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_plan_end_date | `gg.gonggaotodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_real_start_date | `gg.gonggaorealfrom` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_real_end_date | `gg.gonggaorealto` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | kaibiao_date | `bd.kaibiaodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_price | `gg.zbfileprice` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | enterprise_qual_requirement | `gg.qiyezizhiyaoqiu` | character varying(800) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | pm_qual_requirement | `gg.pmzizhiyaoqiu` | character varying(800) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | is_allow_union | `gg.isallowunion` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | owner_contact_name | `gg.jiafalianxiren` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | owner_contact_tel | `gg.jiafalianxirentel` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | project_address | `gg.projectaddr` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | beianguid | `fl.beianguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_no | `fl.zbfileno` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_title | `fl.zbfiletitle` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_publish_date | `fl.zbfiledate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | deposit_amount_from_file | `fl.bzjmoney` | numeric(18,2) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | deposit_end_date | `fl.bzjenddate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_end_date | `fl.zbfileenddate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbggwjxxkb | bid_validity_period | `fl.toubiaoyxq` | numeric(18,0) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | bid_submit_method | `fl.submitmethod` | text | datasource |
| dwd_xmqsmzq_zbggwjxxkb | is_use_web_bid | `fl.isusewebztb` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_address | `fl.zbfileaddress` | character varying(500) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | chengqing_count | `cq.chengqing_count` | bigint | fallback |
| dwd_xmqsmzq_zbggwjxxkb | last_chengqing_date | `cq.last_chengqing_date` | timestamp without time zone | fallback |
| dwd_xmqsmzq_zbggwjxxkb | biaoduan_rowguid | `bd.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbggwjxxkb | etl_time | `CURRENT_TIMESTAMP` | timestamp without time zone | expr |
| dwd_xmqsmzq_tbxxkb | biaoduanguid | `t.biaoduanguid` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | biaoduan_no | `b.biaoduanno` | character varying(500) | datasource |
| dwd_xmqsmzq_tbxxkb | biaoduan_name | `b.biaoduanname` | character varying(200) | datasource |
| dwd_xmqsmzq_tbxxkb | projectguid | `b.projectguid` | character varying(36) | datasource |
| dwd_xmqsmzq_tbxxkb | project_code | `pj.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_tbxxkb | project_no | `b.projectno` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | project_name | `b.projectname` | character varying(150) | datasource |
| dwd_xmqsmzq_tbxxkb | fabaoguid | `b.fabaoguid` | character varying(36) | datasource |
| dwd_xmqsmzq_tbxxkb | fabaotype | `cf.fabaotype` | character varying(10) | datasource |
| dwd_xmqsmzq_tbxxkb | fabaotype_desc | `m_ft.code_name` | text | mapping |
| dwd_xmqsmzq_tbxxkb | danweiguid | `t.danweiguid` | character varying(400) | datasource |
| dwd_xmqsmzq_tbxxkb | danwei_name | `t.danweiname` | text | datasource |
| dwd_xmqsmzq_tbxxkb | danwei_type | `t.danweitype` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | danwei_org_code | `t.unitorgnum` | character varying(350) | datasource |
| dwd_xmqsmzq_tbxxkb | legal_person_name | `t.faren` | character varying(100) | datasource |
| dwd_xmqsmzq_tbxxkb | contact_name | `t.lianxiren` | character varying(300) | datasource |
| dwd_xmqsmzq_tbxxkb | contact_tel | `t.lixirentel` | character varying(100) | datasource |
| dwd_xmqsmzq_tbxxkb | signup_type | `t.baomingtype` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | is_signup | `t.isbaoming` | character varying(10) | datasource |
| dwd_xmqsmzq_tbxxkb | is_decrypted | `t.isdecrypted` | character varying(1) | datasource |
| dwd_xmqsmzq_tbxxkb | sign_in_status | `t.qiandaostatus` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | is_quit_bid | `t.isfangqi` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | is_invalid_bid | `t.isfeibiao` | character varying(2) | datasource |
| dwd_xmqsmzq_tbxxkb | invalid_bid_reason | `t.feibiaoreason` | text | datasource |
| dwd_xmqsmzq_tbxxkb | is_win_bid | `t.iszhongbiao` | character varying(4) | datasource |
| dwd_xmqsmzq_tbxxkb | deposit_pay_code | `t.bzjgetnum` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | deposit_pay_amount | `t.jiaonabzj` | numeric(18,6) | datasource |
| dwd_xmqsmzq_tbxxkb | deposit_back_date | `t.bzjbackdate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_tbxxkb | payment_order_no | `t.orderno` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | bank_name | `t.kaihubank` | character varying(200) | datasource |
| dwd_xmqsmzq_tbxxkb | bank_account | `t.kaihuaccount` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | is_zishen_pass | `t.iszishenpass` | character varying(2) | datasource |
| dwd_xmqsmzq_tbxxkb | zishen_rank | `t.zspaiming` | integer | datasource |
| dwd_xmqsmzq_tbxxkb | project_manager_guid | `t.pmguid` | character varying(200) | datasource |
| dwd_xmqsmzq_tbxxkb | project_manager_name | `t.pmname` | text | datasource |
| dwd_xmqsmzq_tbxxkb | project_manager_type | `t.pmtype` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | project_manager_code | `t.pmcode` | text | datasource |
| dwd_xmqsmzq_tbxxkb | project_manager_level | `t.pmdengji` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | toubiao_price | `t.toubiaoprice` | numeric(22,6) | datasource |
| dwd_xmqsmzq_tbxxkb | zhongbiao_price | `t.zhongbiaoprice` | double precision | datasource |
| dwd_xmqsmzq_tbxxkb | zhongbiao_price_unit | `t.zhongbiaopricedw` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | consortium_members | `ma.consortium_members` | text | fallback |
| dwd_xmqsmzq_tbxxkb | operate_date | `t.operatedate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_tbxxkb | toubiao_rowguid | `t.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_tbxxkb | etl_time | `CURRENT_TIMESTAMP` | timestamp without time zone | expr |
| dwd_xmqsmzq_kpbjgxxkb | biaoduanguid | `k.biaoduanguid` | character varying(50) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | biaoduan_no | `bd.biaoduanno` | character varying(500) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | biaoduan_name | `bd.biaoduanname` | character varying(200) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | projectguid | `bd.projectguid` | character varying(36) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | project_code | `pj.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | project_name | `bd.projectname` | character varying(150) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | project_no | `bd.projectno` | character varying(50) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | fabaoguid | `bd.fabaoguid` | character varying(36) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | fabaotype | `cf.fabaotype` | character varying(10) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | fabaotype_desc | `m_ft.code_name` | text | mapping |
| dwd_xmqsmzq_kpbjgxxkb | audit_status_code | `bd.statuscode` | integer | datasource |
| dwd_xmqsmzq_kpbjgxxkb | current_step_name | `bd.processcode` | integer | datasource |
| dwd_xmqsmzq_kpbjgxxkb | pingbiao_type | `k.pingbiaotype` | character varying(50) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | pingbiao_address | `k.pbaddress` | character varying(500) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | pingbiao_content | `k.pbcontent` | text | datasource |
| dwd_xmqsmzq_kpbjgxxkb | first_rank_danwei_guid | `k.frirstdanweiguid` | character varying(200) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | first_rank_danwei_name | `k.frirstdanweiname` | character varying(500) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | second_rank_danwei_guid | `k.seconddanweiguid` | character varying(200) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | second_rank_danwei_name | `k.seconddanweiname` | character varying(500) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | third_rank_danwei_guid | `k.thirddanweiguid` | character varying(200) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | third_rank_danwei_name | `k.thirddanweiname` | character varying(500) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | kaibiao_date | `bd.kaibiaodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_kpbjgxxkb | pingbiao_date | `bd.pingbiaodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_kpbjgxxkb | pingwei_beian_count | `pw.pingwei_beian_count` | bigint | fallback |
| dwd_xmqsmzq_kpbjgxxkb | kaipingbiao_rowguid | `k.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_kpbjgxxkb | etl_time | `CURRENT_TIMESTAMP` | timestamp without time zone | expr |
| dwd_xmqsmzq_zbgsmxkb | biaoduanguid | `d.biaoduanguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | biaoduan_no | `b.biaoduanno` | character varying(500) | datasource |
| dwd_xmqsmzq_zbgsmxkb | biaoduan_name | `b.biaoduanname` | character varying(200) | datasource |
| dwd_xmqsmzq_zbgsmxkb | projectguid | `b.projectguid` | character varying(36) | datasource |
| dwd_xmqsmzq_zbgsmxkb | project_code | `pj.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_zbgsmxkb | project_no | `b.projectno` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | project_name | `b.projectname` | character varying(150) | datasource |
| dwd_xmqsmzq_zbgsmxkb | fabaoguid | `b.fabaoguid` | character varying(36) | datasource |
| dwd_xmqsmzq_zbgsmxkb | fabaotype | `cf.fabaotype` | character varying(10) | datasource |
| dwd_xmqsmzq_zbgsmxkb | fabaotype_desc | `m_ft.code_name` | text | mapping |
| dwd_xmqsmzq_zbgsmxkb | iszhongbiao | `d.iszhongbiao` | character varying(255) | fallback |
| dwd_xmqsmzq_zbgsmxkb | danweiguid | `d.danweiguid` | character varying(100) | datasource |
| dwd_xmqsmzq_zbgsmxkb | danwei_name | `d.danweiname` | text | datasource |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_money | `d.zhongbiaomoney` | numeric(18,2) | datasource |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_price | `d.zhongbiaoprice` | numeric(18,2) | datasource |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_price_unit | `d.zhongbiaopricedw` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | bid_starting_price | `d.startingprice` | double precision | datasource |
| dwd_xmqsmzq_zbgsmxkb | bid_starting_price_unit | `d.startingpriceunit` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | gongqi | `d.gongqi` | numeric(38,0) | datasource |
| dwd_xmqsmzq_zbgsmxkb | quality_requirement | `d.zhiliang` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | contact_tel | `d.lianxirenphone` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | project_manager_name | `d.pmname` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | project_manager_cert_no | `d.pmzhengno` | character varying(200) | datasource |
| dwd_xmqsmzq_zbgsmxkb | danwei_qual_name | `d.danweizizhi` | text | datasource |
| dwd_xmqsmzq_zbgsmxkb | danwei_qual_no | `d.danweizizhino` | text | datasource |
| dwd_xmqsmzq_zbgsmxkb | danwei_org_code | `d.zbrunitorgnum` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | gonggaoguid | `d.gonggaoguid` | character varying(100) | datasource |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_gonggao_title | `gs.gonggaotitle` | character varying(500) | datasource |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_gonggao_title_ex | `gs.gonggaotitleex` | character varying(500) | datasource |
| dwd_xmqsmzq_zbgsmxkb | gonggao_publish_date | `gs.gonggaofabudate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbgsmxkb | gonggao_status | `gs.gonggaostatus` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | complaint_count | `gs.complaintnum` | integer | datasource |
| dwd_xmqsmzq_zbgsmxkb | objection_count | `gs.objectionnum` | integer | datasource |
| dwd_xmqsmzq_zbgsmxkb | is_changed | `gs.isbiangeng` | character varying(2) | datasource |
| dwd_xmqsmzq_zbgsmxkb | pub_from_time | `gs.gsfromdate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbgsmxkb | pub_to_time | `gs.gstodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_detail_rowguid | `d.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbgsmxkb | etl_time | `CURRENT_TIMESTAMP` | timestamp without time zone | expr |
| dwd_xmqsmzq_zbtzsjgkb | biaoduanguid | `z.biaoduanguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | biaoduan_no | `bd.biaoduanno` | character varying(500) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | biaoduan_name | `bd.biaoduanname` | character varying(200) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | danweiguid | `z.danweiguid` | character varying(100) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | danwei_name | `z.danweiname` | character varying(300) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | notice_no | `z.tongzhishuno` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | notice_project_name | `z.tzsprojectname` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_price | `z.zhongbiaoprice` | numeric(18,2) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | gongqi | `z.gongqi` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | quality_requirement | `z.quailty` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | contract_sign_days | `z.hetongday` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbtzsjgkb | notice_send_date | `z.senddate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbtzsjgkb | contract_address | `z.yuedingaddress` | character varying(500) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | send_danwei_guid | `z.senddanweiguid` | character varying(100) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | send_danwei_name | `z.senddanweiname` | character varying(200) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | jieguo_guid | `z.jieguoguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | projectguid | `COALESCE(NULLIF(TRIM(bd.projectguid::TEXT), ''), NULLIF(TRIM` | text | expr |
| dwd_xmqsmzq_zbtzsjgkb | project_code | `pj.investprojectcode` | character varying(200) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | project_name | `COALESCE(NULLIF(TRIM(bd.projectname::TEXT), ''), NULLIF(TRIM` | text | expr |
| dwd_xmqsmzq_zbtzsjgkb | project_no | `COALESCE(NULLIF(TRIM(bd.projectno::TEXT), ''), NULLIF(TRIM(j` | text | expr |
| dwd_xmqsmzq_zbtzsjgkb | fabaoguid | `bd.fabaoguid` | character varying(36) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | fabaotype | `cf.fabaotype` | character varying(10) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | fabaotype_desc | `m_ft.code_name` | text | mapping |
| dwd_xmqsmzq_zbtzsjgkb | kaibiao_date | `bd.kaibiaodate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_danwei_guid | `jg.zhongbiaodwguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_danwei_name | `jg.zhongbiaodw` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_money | `jg.zhongbiaojine` | numeric(18,2) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | deal_price | `jg.chengjiaoprice` | numeric(18,4) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | winbid_date | `jg.winbiddate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbtzsjgkb | zhaobiao_method_code | `jg.zhaobiaofangshi` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | detail_zhongbiao_money | `td.zhongbiaomoney` | numeric(18,2) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | detail_quality_requirement | `td.zhiliang` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | detail_project_manager_name | `td.pmname` | character varying(100) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | detail_project_manager_cert_no | `td.pmzhengno` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | detail_danwei_qual_name | `td.danweizizhi` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | detail_danwei_org_code | `td.zbrunitorgnum` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | tzs_operate_date | `z.operatedate` | timestamp without time zone | datasource |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiaotzs_rowguid | `z.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | tzs_detail_rowguid | `td.rowguid` | character varying(50) | datasource |
| dwd_xmqsmzq_zbtzsjgkb | etl_time | `CURRENT_TIMESTAMP` | timestamp without time zone | expr |
