// Starts the integrated M5 stack: a production Next build (127.0.0.1:3200) and the real `chitragupta serve`
// (127.0.0.1:8100) over a disposable SQLite database prepared by tests/integrated_server.py.
// - Both ports must be free: an occupied port stops the run instead of testing an unknown server (D-51).
// - The owner's normal build (`.next`) is rebuilt first so the bundle scan never reads stale output.
// - Server output goes to ignored .cache/integrated/*.log for the log-privacy scan; the launch-token line is
//   redacted before it is written. The one-time token reaches the tests only through this process's environment.
// - Teardown (and any setup failure) stops both servers and removes the disposable database directory.
import { spawn, spawnSync, type ChildProcess } from "node:child_process";
import { createWriteStream, existsSync, mkdirSync, rmSync } from "node:fs";
import { connect } from "node:net";
import { join, resolve } from "node:path";
import { API_PORT, NEXT_PORT, STATE } from "../../playwright.integrated.config";

const WEB = resolve(__dirname, "..", "..");
const REPO = resolve(WEB, "..");
const PYTHON = join(REPO, ".venv", "Scripts", "python.exe");
export const NEXT_BIN = join(WEB, "node_modules", "next", "dist", "bin", "next");
export const LOG_DIR = join(WEB, ".cache", "integrated");
export const TOKEN_LINE = "One-time local launch token: ";
const BASE_ENV: NodeJS.ProcessEnv = { ...process.env, NEXT_TELEMETRY_DISABLED: "1", CHITRAGUPTA_API_ORIGIN: `http://127.0.0.1:${API_PORT}` };
delete BASE_ENV.CHITRAGUPTA_E2E;
export const E2E_ENV = { ...BASE_ENV, CHITRAGUPTA_E2E: "1" };

export function listening(port: number): Promise<boolean> {
  return new Promise((done) => {
    const socket = connect({ host: "127.0.0.1", port });
    socket.once("connect", () => { socket.destroy(); done(true); });
    socket.once("error", () => done(false));
  });
}

function build(env: NodeJS.ProcessEnv, log: string) {
  const result = spawnSync(process.execPath, [NEXT_BIN, "build"], { cwd: WEB, env, encoding: "utf8" });
  createWriteStream(join(LOG_DIR, log)).end(`${result.stdout ?? ""}${result.stderr ?? ""}`);
  if (result.status !== 0) throw new Error(`next build failed; see ${join(LOG_DIR, log)}`);
}

export async function waitFor(url: string, child: ChildProcess, name: string, timeoutMs = 120_000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (child.exitCode !== null) throw new Error(`${name} exited early with code ${child.exitCode}; see ${LOG_DIR}`);
    try {
      const response = await fetch(url, { redirect: "manual" });
      if (response.ok) return;
    } catch {
      // not listening yet
    }
    await new Promise((done) => setTimeout(done, 300));
  }
  throw new Error(`${name} did not become ready at ${url}`);
}

function stop(child: ChildProcess): Promise<void> {
  return new Promise((done) => {
    if (child.exitCode !== null) return done();
    child.once("exit", () => done());
    child.kill();
  });
}

async function removeDirectory(directory: string) {
  for (let attempt = 0; attempt < 10 && directory && existsSync(directory); attempt++) {
    try {
      rmSync(directory, { recursive: true, force: true });
    } catch {
      await new Promise((done) => setTimeout(done, 500));   // Windows may hold the database briefly
    }
  }
  if (directory && existsSync(directory)) throw new Error("the disposable integrated database directory could not be removed");
}

export default async function globalSetup() {
  if (!existsSync(PYTHON)) throw new Error(`missing project interpreter ${PYTHON}`);
  for (const port of [NEXT_PORT, API_PORT]) {
    if (await listening(port)) throw new Error(`port ${port} is already in use; stop that server first (it is never reused)`);
  }
  rmSync(LOG_DIR, { recursive: true, force: true });
  mkdirSync(LOG_DIR, { recursive: true });
  build(BASE_ENV, "next-build-normal.log");
  build(E2E_ENV, "next-build-e2e.log");

  const nextLog = createWriteStream(join(LOG_DIR, "next.log"));
  const next = spawn(process.execPath, [NEXT_BIN, "start", "-H", "127.0.0.1", "-p", String(NEXT_PORT)], { cwd: WEB, env: E2E_ENV });
  next.stdout?.pipe(nextLog);
  next.stderr?.pipe(nextLog);

  const apiLog = createWriteStream(join(LOG_DIR, "api.log"));
  const api = spawn(PYTHON, ["-B", "-m", "tests.integrated_server", "--api-port", String(API_PORT), "--frontend-port", String(NEXT_PORT)], {
    cwd: REPO, env: { ...process.env, PYTHONPATH: `${join(REPO, "src")};${REPO}`, PYTHONDONTWRITEBYTECODE: "1", PYTHONUNBUFFERED: "1" },
  });
  let directory = "";
  let token = "";
  let pending = "";
  api.stdout?.on("data", (chunk: Buffer) => {
    pending += chunk.toString("utf8");
    const lines = pending.split(/\r?\n/);
    pending = lines.pop() ?? "";
    for (const line of lines) {
      if (line.startsWith("E2E directory: ")) directory = line.slice("E2E directory: ".length).trim();
      if (line.startsWith(TOKEN_LINE)) token = line.slice(TOKEN_LINE.length).trim();
      apiLog.write(`${line.startsWith(TOKEN_LINE) ? `${TOKEN_LINE}<redacted>` : line}\n`);
    }
  });
  api.stderr?.pipe(apiLog);

  try {
    await waitFor(`http://127.0.0.1:${API_PORT}/api/v1/health`, api, "chitragupta serve");
    await waitFor(`http://127.0.0.1:${NEXT_PORT}/learning`, next, "next start");
    if (!token || !directory) throw new Error("serve did not print the launch token and database directory");
    if (api.exitCode !== null || next.exitCode !== null) throw new Error("a server exited during startup");
  } catch (error) {
    await Promise.all([stop(api), stop(next)]);
    await removeDirectory(directory);
    throw error;
  }
  process.env.CHITRAGUPTA_E2E_LAUNCH_TOKEN = token;
  process.env.CHITRAGUPTA_E2E_DIRECTORY = directory;

  return async () => {
    await Promise.all([stop(api), stop(next)]);
    apiLog.end();
    nextLog.end();
    rmSync(join(WEB, STATE), { force: true });
    await removeDirectory(directory);
  };
}
