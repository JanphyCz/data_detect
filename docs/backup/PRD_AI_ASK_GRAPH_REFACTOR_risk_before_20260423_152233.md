# AI问数专栏 - 关系图谱可视化改造 PRD（可开发版）

## 1\. 背景与目标

-   当前“关系图谱”页面以节点/边表格为主，信息密度高但不直观，难以快速理解关系网络。
-   本次目标：提供可视化图谱、分层级查看、下钻分析、过滤与路径分析能力，提升可读性与可解释性。

## 2\. 范围

-   仅改造 `AI问数专栏 -> 关系图谱` 页面与其后端查询接口。
-   不改动现有探查任务执行逻辑，不改动已有历史结果存储结构。

## 3\. 用户故事

-   作为数据治理人员，我希望看到关系图的“核心节点和关键连边”，而不是纯列表。
-   作为分析人员，我希望在“域级 -> 表级 -> 字段级”之间切换并下钻查看。
-   作为审阅人员，我希望知道每条关系的置信度与证据来源。

## 4\. 功能需求

1.  视图模式

-   域级视图（domain）
-   表级视图（table）
-   字段级视图（field）

2.  图谱交互

-   节点点击：右侧显示节点详情
-   边点击：右侧显示边详情和关系解释
-   双击节点下钻（domain -> table -> field）
-   面包屑回退

3.  多维过滤

-   最小置信度阈值（0~100）
-   边类型过滤（fk\_guess / name\_similarity）
-   搜索关键词（节点label）
-   会话选择、结果选择

4.  可解释性

-   边展示 `confidence`、`type`、`explain`
-   列表展示时同步显示评分与证据摘要

5.  路径分析（MVP）

-   输入起点和终点节点ID，返回一条可达路径（BFS最短路径）

## 5\. 非功能要求

-   图节点 <= 1500 时页面操作流畅；超过时提示使用过滤。
-   接口默认返回裁剪后数据，避免一次性传输过大。
-   保持现有权限控制（`require_login`）。

## 6\. 数据与接口设计

### 6.1 新增接口

1.  `GET /api/v1/ai-ask/graphs/overview`

-   入参：`session_id`（可选）
-   出参：当前用户可见会话与结果摘要列表（供下拉框）

2.  `GET /api/v1/ai-ask/graphs/view`

-   入参：
    -   `result_id`（必填）
    -   `level`：`domain|table|field`（默认 `table`）
    -   `min_conf`：0~100（默认 0）
    -   `edge_type`（可选）
    -   `q`（可选）
    -   `limit_nodes`（默认 800，上限 2000）
-   出参：
    -   `nodes[]`：`id,label,label_cn,type,group,size`
    -   `edges[]`：`source,target,label,type,score,confidence,explain`
    -   `stats`：`node_count,edge_count,level,filtered`

3.  `GET /api/v1/ai-ask/graphs/node-detail`

-   入参：`result_id,node_id,level`
-   出参：节点详情、邻接边、邻接节点

4.  `GET /api/v1/ai-ask/graphs/path`

-   入参：`result_id,source,target,level`
-   出参：`path_nodes[],path_edges[],reachable`

### 6.2 置信度规则（MVP）

-   `fk_guess`：基础分 75
-   `name_similarity`：基础分 60
-   同时满足命名规则+后缀匹配可加分 5~15
-   统一截断至 0~100

## 7\. 前端页面原型说明（对齐当前代码）

-   页面入口：`loadAiAskGraphsPage`（`static/js/app.js`）
-   新布局：
    -   顶部：会话/结果选择 + 视图级别 + 过滤条
    -   中部左：Canvas 图谱区（SVG）
    -   中部右：节点/边详情卡
    -   底部：关系列表 + 路径查询结果

## 8\. 验收标准

1.  可在图谱页面按会话+结果切换，正常显示图。
2.  三层级视图可切换，双击可下钻，面包屑可回退。
3.  过滤器改变后，图和列表同步刷新。
4.  点击节点/边有详情；路径查询可返回结果。
5.  页面不再只有纯表格，图形可视化清晰。

## 9\. 风险与回滚

-   风险：大图渲染性能压力。
-   对策：后端限流 + 节点上限 + 前端提示缩小范围。
-   回滚：保留旧版关系图谱页面分支，路由一键切回。
