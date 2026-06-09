/**
 * 将投贷联动 ER/血缘 HTML 导出为 PDF（需本机 Edge + 联网渲染 Mermaid CDN）
 */
import puppeteer from 'puppeteer-core';
import path from 'path';
import { fileURLToPath } from 'url';
import fs from 'fs';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const root = path.resolve(__dirname, '..');
const htmlFile = path.join(root, 'output', '投贷联动数据集-ER与血缘图谱.html');
const pdfFile = path.join(root, 'output', '投贷联动数据集-ER与血缘图谱.pdf');

const EDGE_PATHS = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe',
];

function resolveBrowser() {
  for (const p of EDGE_PATHS) {
    if (fs.existsSync(p)) return p;
  }
  throw new Error('未找到 Edge/Chrome，请安装 Microsoft Edge 后重试');
}

if (!fs.existsSync(htmlFile)) {
  console.error('HTML 不存在:', htmlFile);
  process.exit(1);
}

const browserPath = resolveBrowser();
const fileUrl = 'file:///' + htmlFile.replace(/\\/g, '/');

console.log('浏览器:', browserPath);
console.log('源文件:', htmlFile);
console.log('输出 PDF:', pdfFile);

const browser = await puppeteer.launch({
  executablePath: browserPath,
  headless: true,
  args: ['--disable-dev-shm-usage', '--no-sandbox'],
});

try {
  const page = await browser.newPage();
  await page.setViewport({ width: 1400, height: 900, deviceScaleFactor: 2 });

  await page.goto(fileUrl, { waitUntil: 'networkidle0', timeout: 120000 });

  await page.evaluate(() => {
    const details = document.querySelector('.overview-mermaid-block');
    if (details) details.open = true;
    document.querySelectorAll('details').forEach((d) => { d.open = true; });
  });

  await page.waitForFunction(
    () => {
      const blocks = document.querySelectorAll('pre.mermaid');
      if (blocks.length === 0) return false;
      return [...blocks].every((el) => el.querySelector('svg'));
    },
    { timeout: 90000 }
  );

  await new Promise((r) => setTimeout(r, 1500));

  await page.emulateMediaType('print');

  await page.pdf({
    path: pdfFile,
    format: 'A4',
    printBackground: true,
    preferCSSPageSize: false,
    margin: { top: '14mm', bottom: '16mm', left: '10mm', right: '10mm' },
    displayHeaderFooter: true,
    headerTemplate: '<div></div>',
    footerTemplate:
      '<div style="width:100%;font-size:8px;color:#64748b;text-align:center;padding:0 10mm;">投贷联动数据集 · ER与血缘图谱 · 第 <span class="pageNumber"></span> / <span class="totalPages"></span> 页</div>',
  });

  const stat = fs.statSync(pdfFile);
  console.log('PDF 已生成:', pdfFile, `(${(stat.size / 1024).toFixed(1)} KB)`);
} finally {
  await browser.close();
}
