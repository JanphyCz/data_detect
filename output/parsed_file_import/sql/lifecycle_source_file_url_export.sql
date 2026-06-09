/*
   =============================================================================
   项目全生命周期 13 类模板 · 源文件 URL 获取（附件清单 · UNION ALL 汇总）
   数据源: REGION_APPROVE_DOC_ATT_INFO / REGION_APPROVE_DOC_INFO / REGION_APPROVE_ITEM_INFO
   FILE_PATH: 网盘 UUID(doc_id) 或电子证照 fileId，需按 FILE_TYPE 拼接下载地址
   FILE_TYPE = '0' 网盘: http://{host}/WebDiskServerDemo/doc?doc_id={FILE_PATH}
   FILE_TYPE = '1' 电子证照: http://{region_host}/aplanmis-rest/province/downDzzzFileByFileId?fileId={FILE_PATH}&fileName={ATTACHMENT_NAME}
   匹配规则: 仅按 ATTACHMENT_NAME 关键词（不用 DOC.APPROVAL_TITLE 过滤）
   可选: 取消注释各段 ITEM.ITEM_NAME 条件以收窄审批事项范围
   =============================================================================
 */

SELECT
    file_category,
    template_code,
    PROJECT_CODE,
    ITEM_CODE,
    ITEM_NAME,
    FILE_PATH,
    ATTACHMENT_NAME,
    FILE_TYPE,
    APPROVAL_ATTACHMENT_ID,
    APPROVAL_TITLE,
    APPROVAL_NUMBER,
    EXCHANGE_TIME
FROM (

    /*  01_项目备案通知书 · project_filing_notice */
    SELECT
        '01_项目备案通知书' AS file_category,
        'project_filing_notice' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%备案通知书%'
            OR ATT.ATTACHMENT_NAME LIKE '%项目备案%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%备案%' */

    UNION ALL

    /*  02_可行性研究报告 · feasibility_study_approval */
    SELECT
        '02_可行性研究报告' AS file_category,
        'feasibility_study_approval' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%可行性研究%'
            OR ATT.ATTACHMENT_NAME LIKE '%可研报告%'
            OR ATT.ATTACHMENT_NAME LIKE '%可研批复%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%可行性研究%' */

    UNION ALL

    /*  03_初步设计批复 · preliminary_design_approval */
    SELECT
        '03_初步设计批复' AS file_category,
        'preliminary_design_approval' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        ATT.ATTACHMENT_NAME LIKE '%初步设计%'
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%初步设计%' */

    UNION ALL

    /*  04_用地预审与选址意见书 · land_preapproval_location */
    SELECT
        '04_用地预审与选址意见书' AS file_category,
        'land_preapproval_location' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%用地预审%'
            OR ATT.ATTACHMENT_NAME LIKE '%选址意见书%'
            OR ATT.ATTACHMENT_NAME LIKE '%预审与选址%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%用地预审%' */

    UNION ALL

    /*  05_用地规划许可证 · land_use_planning_permit */
    SELECT
        '05_用地规划许可证' AS file_category,
        'land_use_planning_permit' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%用地规划许可证%'
            OR ATT.ATTACHMENT_NAME LIKE '%建设用地规划许可证%'
            OR ATT.ATTACHMENT_NAME LIKE '%地字第%'
        )
        AND ATT.ATTACHMENT_NAME NOT LIKE '%建设工程规划%'
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%建设用地规划许可证%' */

    UNION ALL

    /*  06_建设工程规划许可证 · construction_planning_permit */
    SELECT
        '06_建设工程规划许可证' AS file_category,
        'construction_planning_permit' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%建设工程规划许可证%'
            OR ATT.ATTACHMENT_NAME LIKE '%工程规划许可证%'
            OR ATT.ATTACHMENT_NAME LIKE '%建字第%'
        )
        AND ATT.ATTACHMENT_NAME NOT LIKE '%用地规划%'
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%建设工程规划许可证%' */

    UNION ALL

    /*  07_施工图设计审批 · construction_drawing_approval */
    SELECT
        '07_施工图设计审批' AS file_category,
        'construction_drawing_approval' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%施工图设计%'
            OR ATT.ATTACHMENT_NAME LIKE '%施工图%审批%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%施工图%' */

    UNION ALL

    /*  08_建设工程消防设计审查 · fire_design_review */
    SELECT
        '08_建设工程消防设计审查' AS file_category,
        'fire_design_review' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%消防设计审查%'
            OR ATT.ATTACHMENT_NAME LIKE '%消防设计%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%消防设计审查%' */

    UNION ALL

    /*  09_人防审核 · civil_defense_review */
    SELECT
        '09_人防审核' AS file_category,
        'civil_defense_review' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%人防%'
            OR ATT.ATTACHMENT_NAME LIKE '%防空地下室%'
            OR ATT.ATTACHMENT_NAME LIKE '%易地建设%'
            OR ATT.ATTACHMENT_NAME LIKE '%结建%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'

    UNION ALL

    /*  10_节能审查 · energy_saving_review */
    SELECT
        '10_节能审查' AS file_category,
        'energy_saving_review' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%节能审查%'
            OR ATT.ATTACHMENT_NAME LIKE '%节能报告%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%节能审查%' */

    UNION ALL

    /*  11_建筑工程施工许可证 · construction_permit */
    SELECT
        '11_建筑工程施工许可证' AS file_category,
        'construction_permit' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%建筑工程施工许可证%'
            OR ATT.ATTACHMENT_NAME LIKE '%施工许可证%'
        )
        AND ATT.ATTACHMENT_NAME NOT LIKE '%规划%'
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%施工许可证%' */

    UNION ALL

    /*  12_竣工验收备案表 · completion_acceptance_filing */
    SELECT
        '12_竣工验收备案表' AS file_category,
        'completion_acceptance_filing' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%竣工验收备案%'
            OR ATT.ATTACHMENT_NAME LIKE '%竣工备案%'
            OR ATT.ATTACHMENT_NAME LIKE '%结建义务%'
        )
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%竣工验收%' */

    UNION ALL

    /*  13_立项批复 · project_initiation_approval */
    SELECT
        '13_立项批复' AS file_category,
        'project_initiation_approval' AS template_code,
        ITEM.PROJECT_CODE,
        ITEM.ITEM_CODE,
        ITEM.ITEM_NAME,
        ATT.FILE_PATH,
        ATT.ATTACHMENT_NAME,
        ATT.FILE_TYPE,
        ATT.APPROVAL_ATTACHMENT_ID,
        DOC.APPROVAL_TITLE,
        DOC.APPROVAL_NUMBER,
        ATT.EXCHANGE_TIME
    FROM REGION_APPROVE_DOC_ATT_INFO ATT
    JOIN REGION_APPROVE_DOC_INFO DOC
        ON ATT.APPROVAL_DOC_ID = DOC.APPROVAL_DOC_ID
    JOIN REGION_APPROVE_ITEM_INFO ITEM
        ON DOC.APPROVAL_ITEMID = ITEM.APPROVAL_ITEMID
    WHERE
        (
            ATT.ATTACHMENT_NAME LIKE '%立项%批复%'
            OR ATT.ATTACHMENT_NAME LIKE '%立项的批复%'
        )
        AND ATT.ATTACHMENT_NAME NOT LIKE '%备案%'
        AND ATT.VALIDITY_FLAG = '1'
        AND DOC.VALIDITY_FLAG = '1'
        AND ITEM.VALIDITY_FLAG = '1'
        /*  AND ITEM.ITEM_NAME LIKE '%立项%' */

) AS lifecycle_source_files
ORDER BY
    file_category,
    EXCHANGE_TIME DESC;


/*
   =============================================================================
   附录: 网盘类型(FILE_TYPE='0') 拼接下载 URL 示例（按环境替换 host）
   =============================================================================
 */
/*
SELECT
    t.*,
    CASE
        WHEN t.FILE_TYPE = '0' THEN
            'http://10.8.42.34:8080/WebDiskServerDemo/doc?doc_id=' || t.FILE_PATH
        WHEN t.FILE_TYPE = '1' THEN
            'http://10.100.3.12:7071/aplanmis-rest/province/downDzzzFileByFileId'
            || '?fileId=' || t.FILE_PATH
            || '&fileName=' || t.ATTACHMENT_NAME
        ELSE t.FILE_PATH
    END AS download_url
FROM (
    /*  将上方 UNION ALL 主查询作为子查询 */
    SELECT ... FROM lifecycle_source_files ...
) t;
*/
