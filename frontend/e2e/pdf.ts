// 现场生成一份最小可解析 PDF：不往仓库塞二进制，E2E 需要什么内容就写什么内容。
// 每行文本必须足够长（后端要求单页可见字符 >= 40）才会被判为 ready_text。

function escapeText(value: string): string {
  return value.replace(/\\/g, "\\\\").replace(/\(/g, "\\(").replace(/\)/g, "\\)");
}

export function buildPdf(lines: string[]): Buffer {
  const content = [
    "BT",
    "/F1 12 Tf",
    "72 760 Td",
    "16 TL",
    ...lines.map((line, index) =>
      index === 0 ? `(${escapeText(line)}) Tj` : `T* (${escapeText(line)}) Tj`,
    ),
    "ET",
  ].join("\n");

  const objects = [
    "<< /Type /Catalog /Pages 2 0 R >>",
    "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
    "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] " +
      "/Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>",
    `<< /Length ${Buffer.byteLength(content, "latin1")} >>\nstream\n${content}\nendstream`,
    "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
  ];

  const chunks: Buffer[] = [Buffer.from("%PDF-1.4\n", "latin1")];
  const offsets: number[] = [];
  let cursor = chunks[0].length;
  objects.forEach((body, index) => {
    const segment = Buffer.from(`${index + 1} 0 obj\n${body}\nendobj\n`, "latin1");
    offsets.push(cursor);
    chunks.push(segment);
    cursor += segment.length;
  });

  const xrefOffset = cursor;
  const xref = ["xref", `0 ${objects.length + 1}`, "0000000000 65535 f "];
  for (const offset of offsets) {
    xref.push(`${String(offset).padStart(10, "0")} 00000 n `);
  }
  const trailer = [
    ...xref,
    "trailer",
    `<< /Size ${objects.length + 1} /Root 1 0 R >>`,
    "startxref",
    String(xrefOffset),
    "%%EOF",
    "",
  ].join("\n");
  chunks.push(Buffer.from(trailer, "latin1"));
  return Buffer.concat(chunks);
}

export const READY_PDF_LINES = [
  "Chapter 5 Definite Integral: a limit of Riemann sums over a partition.",
  "The definite integral of a bounded function on [a, b] exists when the",
  "upper and lower sums converge to the same value as the partition gets finer.",
  "This page carries enough native text for the local parser to accept it.",
];

// 带编号标题行，让本地考点归纳能稳定识别出一个考点，供练习与抽背卡链路使用。
export const PRACTICE_PDF_LINES = [
  "1.1 Definite Integral",
  "The definite integral of a bounded function on [a, b] is the limit of Riemann sums.",
  "Its value equals the signed area between the curve and the horizontal axis.",
  "This page carries enough native text for the local parser to accept it.",
];
