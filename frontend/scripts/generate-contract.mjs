// 从 contracts/openapi.json 生成前端类型。禁止手改生成结果。
// 用法：node scripts/generate-contract.mjs [--check]
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const contractPath = resolve(here, "../../contracts/openapi.json");
const outputPath = resolve(here, "../src/contract.generated.ts");

if (!existsSync(contractPath)) {
  console.error(`缺少契约快照：${contractPath}`);
  process.exit(1);
}

const contract = JSON.parse(readFileSync(contractPath, "utf8"));
const schemas = contract.components?.schemas ?? {};

const REF_PREFIX = "#/components/schemas/";

function refName(ref) {
  return ref.slice(REF_PREFIX.length);
}

function literal(value) {
  return JSON.stringify(value);
}

function typeOf(schema, indent = 0) {
  if (!schema) return "unknown";
  if (schema.$ref) return refName(schema.$ref);
  if (schema.anyOf) {
    return schema.anyOf.map((item) => typeOf(item, indent)).join(" | ");
  }
  if (schema.enum) {
    return schema.enum.map((item) => literal(item)).join(" | ");
  }
  if (schema.const !== undefined) return literal(schema.const);
  switch (schema.type) {
    case "string":
      return "string";
    case "integer":
    case "number":
      return "number";
    case "boolean":
      return "boolean";
    case "null":
      return "null";
    case "array":
      return `${typeOf(schema.items, indent)}[]`;
    case "object": {
      if (schema.additionalProperties && !schema.properties) {
        const value =
          schema.additionalProperties === true
            ? "unknown"
            : typeOf(schema.additionalProperties, indent);
        return `Record<string, ${value}>`;
      }
      const required = new Set(schema.required ?? []);
      const lines = Object.entries(schema.properties ?? {}).map(([key, value]) => {
        const optional = required.has(key) ? "" : "?";
        return `${" ".repeat(indent + 2)}${key}${optional}: ${typeOf(value, indent + 2)};`;
      });
      if (lines.length === 0) return "Record<string, unknown>";
      return `{\n${lines.join("\n")}\n${" ".repeat(indent)}}`;
    }
    default:
      return "unknown";
  }
}

const header = `// 由 scripts/generate-contract.mjs 依据 contracts/openapi.json 生成，请勿手改。
// 重新生成：npm run contract
`;

const blocks = Object.entries(schemas).map(([name, schema]) => {
  const description = schema.description
    ? `/** ${schema.description.replace(/\*\//g, "")} */\n`
    : "";
  return `${description}export type ${name} = ${typeOf(schema, 0)};`;
});

const paths = Object.keys(contract.paths ?? {}).sort();
const routes = `export const apiRoutes = ${JSON.stringify(paths, null, 2)} as const;\n`;

const content = `${header}\n${blocks.join("\n\n")}\n\n${routes}`;

if (process.argv.includes("--check")) {
  // 归一化换行：Windows 上 core.autocrlf 会把工作区文件转成 CRLF，逐字节比对会误报。
  const normalize = (text) => text.replace(/\r\n/g, "\n");
  const current = existsSync(outputPath) ? readFileSync(outputPath, "utf8") : "";
  if (normalize(current) !== normalize(content)) {
    console.error("contract.generated.ts 与契约不一致，请运行 npm run contract 后提交。");
    process.exit(1);
  }
  console.log("契约与生成类型一致。");
} else {
  writeFileSync(outputPath, content, "utf8");
  console.log(`写入 ${outputPath}（${blocks.length} 个类型，${paths.length} 条路径）`);
}
