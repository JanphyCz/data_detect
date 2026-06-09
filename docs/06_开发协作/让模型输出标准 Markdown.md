1.  # 一、给 CodeX 的开发方法论（你直接复制）
    
    ## 核心需求
    
    开发一个 **AI 流式输出聊天页面**，实现：
    
    1.  前端通过 **SSE(Server-Sent Events)** 接收后端流式文本
    2.  实时渲染 **标准 Markdown**（标题、列表、表格、加粗、斜体）
    3.  代码块语法高亮
    4.  **Mermaid 流程图 / ER 图** 渲染
    5.  流式输出无卡顿、无闪烁、样式美观（仿豆包）
    6.  本地运行不白屏，无跨域问题
    
    ## 开发规范（必须遵守）
    
    1.  **技术栈**：原生 HTML + CSS + JS，无框架依赖
        
    2.  **依赖库**：marked (Markdown 解析)、highlight.js (代码高亮)、mermaid (图表)
        
    3.  渲染逻辑
        
        ：
        
        -   接收一段 chunk，累积一段
        -   全量解析 Markdown（简单稳定，适合个人开发）
        -   代码块、Mermaid 自动渲染
    4.  样式规范
        
        ：
        
        -   消息气泡、圆角、浅灰色背景
        -   表格自适应、代码块深色主题
        -   Mermaid 图表居中展示
    
    * * *
    
    # 二、给 CodeX 的完整参考代码（你直接复制）
    
    ````markdown
    # 参考代码：AI 流式聊天页面（仿豆包，支持Markdown+Mermaid+代码高亮）
    请按照这个代码实现，适配我的项目：
    
    ```html
    <!DOCTYPE html>
    <html lang="zh-CN">
    <head>
      <meta charset="UTF-8">
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>AI流式聊天</title>
      <!-- 稳定CDN，本地无白屏 -->
      <script src="https://cdn.bootcdn.net/ajax/libs/marked/4.3.0/marked.min.js"></script>
      <script src="https://cdn.bootcdn.net/ajax/libs/highlight.js/11.7.0/highlight.min.js"></script>
      <link rel="stylesheet" href="https://cdn.bootcdn.net/ajax/libs/highlight.js/11.7.0/styles/github-dark.min.css">
      <script src="https://cdn.bootcdn.net/ajax/libs/mermaid/10.6.1/mermaid.min.js"></script>
      <style>
        * {margin: 0;padding: 0;box-sizing: border-box;}
        body {padding: 20px;font-family: -apple-system, sans-serif;background: #fff;}
        .chat-container {max-width: 900px;margin: 0 auto;}
        /* AI消息样式 */
        .ai-message {
          background: #f7f8fa;border-radius: 12px;padding: 20px;margin: 10px 0;
          line-height: 1.7;white-space: pre-wrap;
        }
        /* 表格样式 */
        table {width:100%;border-collapse:collapse;margin:15px 0;background:#fff;}
        th,td {border:1px solid #eee;padding:8px;text-align:left;}
        th {background:#f3f4f6;}
        /* 代码块 */
        pre {background:#1e1e1e;padding:15px;border-radius:8px;overflow-x:auto;margin:15px 0;}
        code {color:#d4d4d4;font-family: monospace;}
        /* Mermaid图表 */
        .mermaid {text-align:center;margin:20px 0;background:#fff;padding:15px;border:1px solid #eee;border-radius:8px;}
      </style>
    </head>
    <body>
      <div class="chat-container" id="chat"></div>
    
      <script>
        // 初始化
        mermaid.initialize({startOnLoad:false,theme:'neutral'});
        const chat = document.getElementById('chat');
        let fullText = '';
        let msgEl = null;
    
        // 核心：流式渲染函数
        async function renderChunk(chunk) {
          // 1. 创建消息容器
          if(!msgEl){
            msgEl = document.createElement('div');
            msgEl.className = 'ai-message';
            chat.appendChild(msgEl);
          }
          // 2. 累积文本
          fullText += chunk;
          // 3. 渲染Markdown
          msgEl.innerHTML = marked.parse(fullText);
          // 4. 代码高亮
          document.querySelectorAll('pre code').forEach(el=>hljs.highlightElement(el));
          // 5. 渲染Mermaid
          try{await mermaid.run({nodes:document.querySelectorAll('.mermaid')});}catch(e){}
          // 6. 自动滚动
          chat.scrollTop = chat.scrollHeight;
        }
    
        // ======================
        // 测试：模拟流式输出
        // ======================
        window.onload = async ()=>{
          // 你的业务文本（数据库分析+ER图）
          const content = `根据您提供的元数据与字段样本，可将这12张表划分为「国家计划任务」「调度运行管理」「项目主数据与审计」三大业务域。
    
    ## 一、业务域分析
    |核心表|业务定位|
    |---|---|
    |COM_COUNTRY_PLAN_TASK|国家任务主表|
    |COM_COUNTRY_PROJECT_INFO|项目主数据|
    
    ## 二、ER图
    \`\`\`mermaid
    erDiagram
    COM_COUNTRY_PLAN_TASK ||--o{ COM_COUNTRY_PROJECT_INFO : 包含
    \`\`\`
    `;
          // 拆分chunk模拟流式
          const chunks = [];
          for(let i=0;i<content.length;i+=100) chunks.push(content.slice(i,i+100));
          // 逐段渲染
          for(const c of chunks){
            await renderChunk(c);
            await new Promise(r=>setTimeout(r,50));
          }
        }
      </script>
    </body>
    </html>
    ````
