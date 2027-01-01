import { defineConfig } from "@playwright/test";
import { existsSync, mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repoRoot = join(here, "..");
const PORT = Number(process.env.E2E_PORT ?? 5199);
const baseURL = `http://127.0.0.1:${PORT}`;

// 每次跑 E2E 都换一份临时存储 + SQLite，跑完即弃，不污染 backend/storage 里的真实数据。
const storageDir = mkdtempSync(join(tmpdir(), "study-buddy-e2e-"));
const posixStorageDir = storageDir.replace(/\\/g, "/");
// 复用本地已下载的嵌入模型，避免 E2E 触发一次 24 MB 的模型下载。
const modelsDir = join(repoRoot, "backend", "storage", "models");

function pythonCommand(): string {
  const venv = join(repoRoot, ".venv");
  const candidates = [join(venv, "Scripts", "python.exe"), join(venv, "bin", "python")];
  return candidates.find((item) => existsSync(item)) ?? "python";
}

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 15_000 },
  fullyParallel: false,
  workers: 1,
  reporter: [["list"]],
  outputDir: "test-results",
  use: {
    baseURL,
    trace: "retain-on-failure",
  },
  webServer: {
    // 直接跑 uvicorn（而不是 scripts/start_preview.py）：预览脚本起完子进程就退出，
    // Playwright 需要前台常驻的进程来判定服务已就绪并在结束时回收。
    command: `"${pythonCommand()}" -m uvicorn app.main:app --host 127.0.0.1 --port ${PORT}`,
    cwd: join(repoRoot, "backend"),
    url: `${baseURL}/api/health`,
    timeout: 120_000,
    reuseExistingServer: false,
    env: {
      APP_ENV: "dev",
      STORAGE_DIR: storageDir,
      DATABASE_URL: `sqlite:///${posixStorageDir}/app.db`,
      QDRANT_PATH: `${posixStorageDir}/qdrant`,
      MODELS_DIR: modelsDir,
      HF_ENDPOINT: "https://hf-mirror.com",
      AUTO_INGEST: "true",
      LOG_LEVEL: "WARNING",
      LLM_BASE_URL: "",
      LLM_API_KEY: "",
    },
  },
});
