# DWD DDL 字段类型复核前后差异

共 **225** 个字段类型发生变化。

| DWD表 | 字段 | 复核前 | 复核后 |
|-------|------|--------|--------|
| dwd_xmqsmzq_xmbdjbxxb | auditstatus | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | bdfirsttype | varchar(255) | character varying(20) |
| dwd_xmqsmzq_xmbdjbxxb | bdsecondtype | varchar(255) | character varying(4) |
| dwd_xmqsmzq_xmbdjbxxb | bdthirdtype | varchar(255) | character varying(100) |
| dwd_xmqsmzq_xmbdjbxxb | biaoduan_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | biaoduanguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_xmbdjbxxb | biaoduanname | text | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | biaoduanno | varchar(255) | character varying(500) |
| dwd_xmqsmzq_xmbdjbxxb | bzjmoney | numeric(20,4) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | bzstatus | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | caigouunit | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | dailiguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_xmbdjbxxb | dailiname | text | character varying(80) |
| dwd_xmqsmzq_xmbdjbxxb | dailiorgnum | varchar(255) | character varying(18) |
| dwd_xmqsmzq_xmbdjbxxb | fabaodate | varchar(255) | timestamp without time zone |
| dwd_xmqsmzq_xmbdjbxxb | fabaoguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_xmbdjbxxb | fabaoname | text | character varying(100) |
| dwd_xmqsmzq_xmbdjbxxb | fabaono | varchar(255) | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | fabaotype | varchar(255) | character varying(10) |
| dwd_xmqsmzq_xmbdjbxxb | gongqi | varchar(255) | integer |
| dwd_xmqsmzq_xmbdjbxxb | guominjingjifenlei | varchar(255) | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | guominjingjifenleiname | text | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | hezhuntype | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | highprice | numeric(20,4) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | investprojectcode | varchar(128) | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | isimportanceproject | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | isimportant | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | jianshedanwei | varchar(255) | character varying(250) |
| dwd_xmqsmzq_xmbdjbxxb | jianshedanweiguid | varchar(64) | character varying(100) |
| dwd_xmqsmzq_xmbdjbxxb | jianshedidian | varchar(255) | character varying(500) |
| dwd_xmqsmzq_xmbdjbxxb | jianshedidian11 | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | jiansheunitorgnum | varchar(255) | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | jianzhumianji | varchar(255) | numeric(18,2) |
| dwd_xmqsmzq_xmbdjbxxb | jiaoyifenlei | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | jungongdate | varchar(255) | timestamp without time zone |
| dwd_xmqsmzq_xmbdjbxxb | kaibiaodate | varchar(255) | timestamp without time zone |
| dwd_xmqsmzq_xmbdjbxxb | kaigongdate | varchar(255) | timestamp without time zone |
| dwd_xmqsmzq_xmbdjbxxb | kcdwzzjgnum | varchar(255) | character varying(18) |
| dwd_xmqsmzq_xmbdjbxxb | operatedate | numeric(20,4) | timestamp without time zone |
| dwd_xmqsmzq_xmbdjbxxb | processcode | varchar(128) | integer |
| dwd_xmqsmzq_xmbdjbxxb | project_code | varchar(128) | character varying(200) |
| dwd_xmqsmzq_xmbdjbxxb | project_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | projectfenlei | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | projectguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_xmbdjbxxb | projectjiaoyitype | varchar(255) | character varying(5) |
| dwd_xmqsmzq_xmbdjbxxb | projectname | text | character varying(150) |
| dwd_xmqsmzq_xmbdjbxxb | projectno | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | projecttype | varchar(255) | character varying(100) |
| dwd_xmqsmzq_xmbdjbxxb | sbr_unitname | text | character varying(500) |
| dwd_xmqsmzq_xmbdjbxxb | shejidw | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | sjdwzzjgnum | varchar(255) | character varying(18) |
| dwd_xmqsmzq_xmbdjbxxb | statuscode | varchar(128) | integer |
| dwd_xmqsmzq_xmbdjbxxb | touzigusuan | varchar(255) | numeric(20,4) |
| dwd_xmqsmzq_xmbdjbxxb | unifieddealcode | varchar(128) | character varying(360) |
| dwd_xmqsmzq_xmbdjbxxb | xiaqucode | varchar(128) | character varying(12) |
| dwd_xmqsmzq_xmbdjbxxb | xiaquname | text | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | yongdino | varchar(255) | character varying(100) |
| dwd_xmqsmzq_xmbdjbxxb | zbfilelqfromdate | varchar(255) | timestamp without time zone |
| dwd_xmqsmzq_xmbdjbxxb | zhaobiaofangshi | varchar(255) | character varying(5) |
| dwd_xmqsmzq_xmbdjbxxb | zhaobiaotype | varchar(255) | integer |
| dwd_xmqsmzq_xmbdjbxxb | zhongbiaoprice | numeric(20,4) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan | varchar(255) | character varying(50) |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_dfwy | varchar(255) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_gjwy | varchar(255) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_grwy | varchar(255) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | zijinlaiyuan_swy | varchar(255) | double precision |
| dwd_xmqsmzq_xmbdjbxxb | zishenstatus | varchar(255) | integer |
| dwd_xmqsmzq_xmbdjbxxb | zishentype | varchar(255) | character varying(5) |
| dwd_xmqsmzq_xmbdjbxxb | zongtouzi | varchar(255) | numeric(18,6) |
| dwd_xmqsmzq_xmbdjbxxb | zsfileopendate | varchar(255) | timestamp without time zone |
| dwd_xmqsmzq_zbggwjxxkb | beianguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | biaoduan_name | text | character varying(200) |
| dwd_xmqsmzq_zbggwjxxkb | biaoduan_no | varchar(128) | character varying(500) |
| dwd_xmqsmzq_zbggwjxxkb | biaoduan_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | biaoduanguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_zbggwjxxkb | bid_status_code | varchar(128) | integer |
| dwd_xmqsmzq_zbggwjxxkb | bid_submit_method | varchar(255) | text |
| dwd_xmqsmzq_zbggwjxxkb | bid_validity_period | varchar(255) | numeric(18,0) |
| dwd_xmqsmzq_zbggwjxxkb | deposit_amount | numeric(20,4) | numeric(18,0) |
| dwd_xmqsmzq_zbggwjxxkb | deposit_amount_from_file | numeric(20,4) | numeric(18,2) |
| dwd_xmqsmzq_zbggwjxxkb | enterprise_qual_requirement | text | character varying(800) |
| dwd_xmqsmzq_zbggwjxxkb | fabaoguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_zbggwjxxkb | fabaotype | varchar(255) | character varying(10) |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_no | varchar(128) | text |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_property | varchar(255) | character varying(500) |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_status_code | varchar(128) | text |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_title | text | character varying(500) |
| dwd_xmqsmzq_zbggwjxxkb | gonggao_type | varchar(255) | text |
| dwd_xmqsmzq_zbggwjxxkb | gonggaoguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | is_allow_union | varchar(255) | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | is_use_web_bid | varchar(255) | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | owner_contact_tel | varchar(255) | text |
| dwd_xmqsmzq_zbggwjxxkb | pm_qual_requirement | text | character varying(800) |
| dwd_xmqsmzq_zbggwjxxkb | project_address | text | character varying(500) |
| dwd_xmqsmzq_zbggwjxxkb | project_code | varchar(128) | character varying(200) |
| dwd_xmqsmzq_zbggwjxxkb | project_no | varchar(128) | text |
| dwd_xmqsmzq_zbggwjxxkb | projectguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_address | text | character varying(500) |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_price | numeric(20,4) | text |
| dwd_xmqsmzq_zbggwjxxkb | zb_file_title | text | character varying(50) |
| dwd_xmqsmzq_zbggwjxxkb | zhaobiaofangshi | varchar(255) | character varying(5) |
| dwd_xmqsmzq_zbggwjxxkb | zhaobiaotype | varchar(255) | integer |
| dwd_xmqsmzq_zbggwjxxkb | zhongbiao_danwei_guid | varchar(64) | character varying(500) |
| dwd_xmqsmzq_zbggwjxxkb | zhongbiao_danwei_name | text | character varying(500) |
| dwd_xmqsmzq_tbxxkb | bank_account | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | bank_name | text | character varying(200) |
| dwd_xmqsmzq_tbxxkb | biaoduan_name | text | character varying(200) |
| dwd_xmqsmzq_tbxxkb | biaoduan_no | varchar(128) | character varying(500) |
| dwd_xmqsmzq_tbxxkb | biaoduanguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | contact_name | text | character varying(300) |
| dwd_xmqsmzq_tbxxkb | contact_tel | varchar(255) | character varying(100) |
| dwd_xmqsmzq_tbxxkb | danwei_org_code | varchar(128) | character varying(350) |
| dwd_xmqsmzq_tbxxkb | danwei_type | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | danweiguid | varchar(64) | character varying(400) |
| dwd_xmqsmzq_tbxxkb | deposit_pay_amount | numeric(20,4) | numeric(18,6) |
| dwd_xmqsmzq_tbxxkb | deposit_pay_code | varchar(128) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | fabaoguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_tbxxkb | fabaotype | varchar(255) | character varying(10) |
| dwd_xmqsmzq_tbxxkb | is_decrypted | varchar(255) | character varying(1) |
| dwd_xmqsmzq_tbxxkb | is_invalid_bid | varchar(255) | character varying(2) |
| dwd_xmqsmzq_tbxxkb | is_quit_bid | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | is_signup | varchar(255) | character varying(10) |
| dwd_xmqsmzq_tbxxkb | is_win_bid | varchar(255) | character varying(4) |
| dwd_xmqsmzq_tbxxkb | is_zishen_pass | varchar(255) | character varying(2) |
| dwd_xmqsmzq_tbxxkb | legal_person_name | text | character varying(100) |
| dwd_xmqsmzq_tbxxkb | payment_order_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | project_code | varchar(128) | character varying(200) |
| dwd_xmqsmzq_tbxxkb | project_manager_code | varchar(128) | text |
| dwd_xmqsmzq_tbxxkb | project_manager_guid | varchar(64) | character varying(200) |
| dwd_xmqsmzq_tbxxkb | project_manager_level | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | project_manager_type | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | project_name | text | character varying(150) |
| dwd_xmqsmzq_tbxxkb | project_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | projectguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_tbxxkb | sign_in_status | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | signup_type | varchar(255) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | toubiao_price | numeric(20,4) | numeric(22,6) |
| dwd_xmqsmzq_tbxxkb | toubiao_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | zhongbiao_price | numeric(20,4) | double precision |
| dwd_xmqsmzq_tbxxkb | zhongbiao_price_unit | numeric(20,4) | character varying(50) |
| dwd_xmqsmzq_tbxxkb | zishen_rank | varchar(255) | integer |
| dwd_xmqsmzq_kpbjgxxkb | audit_status_code | varchar(128) | integer |
| dwd_xmqsmzq_kpbjgxxkb | biaoduan_name | text | character varying(200) |
| dwd_xmqsmzq_kpbjgxxkb | biaoduan_no | varchar(128) | character varying(500) |
| dwd_xmqsmzq_kpbjgxxkb | biaoduanguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_kpbjgxxkb | current_step_name | text | integer |
| dwd_xmqsmzq_kpbjgxxkb | fabaoguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_kpbjgxxkb | fabaotype | varchar(255) | character varying(10) |
| dwd_xmqsmzq_kpbjgxxkb | first_rank_danwei_guid | varchar(64) | character varying(200) |
| dwd_xmqsmzq_kpbjgxxkb | first_rank_danwei_name | text | character varying(500) |
| dwd_xmqsmzq_kpbjgxxkb | kaipingbiao_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_kpbjgxxkb | pingbiao_address | text | character varying(500) |
| dwd_xmqsmzq_kpbjgxxkb | pingbiao_type | varchar(255) | character varying(50) |
| dwd_xmqsmzq_kpbjgxxkb | project_code | varchar(128) | character varying(200) |
| dwd_xmqsmzq_kpbjgxxkb | project_name | text | character varying(150) |
| dwd_xmqsmzq_kpbjgxxkb | project_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_kpbjgxxkb | projectguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_kpbjgxxkb | second_rank_danwei_guid | varchar(64) | character varying(200) |
| dwd_xmqsmzq_kpbjgxxkb | second_rank_danwei_name | text | character varying(500) |
| dwd_xmqsmzq_kpbjgxxkb | third_rank_danwei_guid | varchar(64) | character varying(200) |
| dwd_xmqsmzq_kpbjgxxkb | third_rank_danwei_name | text | character varying(500) |
| dwd_xmqsmzq_zbgsmxkb | biaoduan_name | text | character varying(200) |
| dwd_xmqsmzq_zbgsmxkb | biaoduan_no | varchar(128) | character varying(500) |
| dwd_xmqsmzq_zbgsmxkb | biaoduanguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | bid_starting_price | numeric(20,4) | double precision |
| dwd_xmqsmzq_zbgsmxkb | bid_starting_price_unit | numeric(20,4) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | complaint_count | bigint | integer |
| dwd_xmqsmzq_zbgsmxkb | contact_tel | varchar(255) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | danwei_org_code | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | danwei_qual_no | varchar(128) | text |
| dwd_xmqsmzq_zbgsmxkb | danweiguid | varchar(64) | character varying(100) |
| dwd_xmqsmzq_zbgsmxkb | fabaoguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_zbgsmxkb | fabaotype | varchar(255) | character varying(10) |
| dwd_xmqsmzq_zbgsmxkb | gonggao_status | varchar(255) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | gonggaoguid | varchar(64) | character varying(100) |
| dwd_xmqsmzq_zbgsmxkb | gongqi | varchar(255) | numeric(38,0) |
| dwd_xmqsmzq_zbgsmxkb | is_changed | varchar(255) | character varying(2) |
| dwd_xmqsmzq_zbgsmxkb | objection_count | bigint | integer |
| dwd_xmqsmzq_zbgsmxkb | project_code | varchar(128) | character varying(200) |
| dwd_xmqsmzq_zbgsmxkb | project_manager_cert_no | varchar(128) | character varying(200) |
| dwd_xmqsmzq_zbgsmxkb | project_manager_name | text | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | project_name | text | character varying(150) |
| dwd_xmqsmzq_zbgsmxkb | project_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | projectguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_zbgsmxkb | quality_requirement | text | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_detail_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_gonggao_title | text | character varying(500) |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_gonggao_title_ex | text | character varying(500) |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_money | numeric(20,4) | numeric(18,2) |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_price | numeric(20,4) | numeric(18,2) |
| dwd_xmqsmzq_zbgsmxkb | zhongbiao_price_unit | numeric(20,4) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | biaoduan_name | text | character varying(200) |
| dwd_xmqsmzq_zbtzsjgkb | biaoduan_no | varchar(128) | character varying(500) |
| dwd_xmqsmzq_zbtzsjgkb | biaoduanguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | contract_address | text | character varying(500) |
| dwd_xmqsmzq_zbtzsjgkb | contract_sign_days | bigint | timestamp without time zone |
| dwd_xmqsmzq_zbtzsjgkb | danwei_name | text | character varying(300) |
| dwd_xmqsmzq_zbtzsjgkb | danweiguid | varchar(64) | character varying(100) |
| dwd_xmqsmzq_zbtzsjgkb | deal_price | numeric(20,4) | numeric(18,4) |
| dwd_xmqsmzq_zbtzsjgkb | detail_danwei_org_code | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | detail_danwei_qual_name | text | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | detail_project_manager_cert_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | detail_project_manager_name | text | character varying(100) |
| dwd_xmqsmzq_zbtzsjgkb | detail_quality_requirement | text | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | detail_zhongbiao_money | numeric(20,4) | numeric(18,2) |
| dwd_xmqsmzq_zbtzsjgkb | fabaoguid | varchar(64) | character varying(36) |
| dwd_xmqsmzq_zbtzsjgkb | fabaotype | varchar(255) | character varying(10) |
| dwd_xmqsmzq_zbtzsjgkb | gongqi | varchar(255) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | jieguo_guid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | notice_no | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | notice_project_name | text | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | project_code | varchar(128) | character varying(200) |
| dwd_xmqsmzq_zbtzsjgkb | project_no | varchar(128) | text |
| dwd_xmqsmzq_zbtzsjgkb | projectguid | varchar(64) | text |
| dwd_xmqsmzq_zbtzsjgkb | quality_requirement | text | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | send_danwei_guid | varchar(64) | character varying(100) |
| dwd_xmqsmzq_zbtzsjgkb | send_danwei_name | text | character varying(200) |
| dwd_xmqsmzq_zbtzsjgkb | tzs_detail_rowguid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | zhaobiao_method_code | varchar(128) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_danwei_guid | varchar(64) | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_danwei_name | text | character varying(50) |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_money | numeric(20,4) | numeric(18,2) |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiao_price | numeric(20,4) | numeric(18,2) |
| dwd_xmqsmzq_zbtzsjgkb | zhongbiaotzs_rowguid | varchar(64) | character varying(50) |
