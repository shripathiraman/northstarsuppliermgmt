import { spawn } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const rootDir = path.dirname(fileURLToPath(import.meta.url));
const configPath = path.join(rootDir, "northstar.config.json");
const config = JSON.parse(readFileSync(configPath, "utf8"));

const colors = {
  backend: "\x1b[36m",
  frontend: "\x1b[35m",
  reset: "\x1b[0m",
};

// "{venv}uvicorn" -> ..\.venv\Scripts\uvicorn.exe on Windows, ../.venv/bin/uvicorn elsewhere.
function resolveCommand(command) {
  if (!command.startsWith("{venv}")) return command;
  const tool = command.slice("{venv}".length);
  return process.platform === "win32"
    ? path.join("..", ".venv", "Scripts", `${tool}.exe`)
    : path.join("..", ".venv", "bin", tool);
}

// Optional filter: `node start-dev.mjs backend` starts only the backend.
const only = process.argv.slice(2);
const services = Object.values(config.services).filter(
  (svc) => only.length === 0 || only.includes(svc.name),
);
if (services.length === 0) {
  console.error(`Unknown service: ${only.join(", ")}`);
  process.exit(1);
}

const children = [];
let shuttingDown = false;

function prefixLines(label, color, chunk, stream) {
  const text = chunk.toString();
  const lines = text.split(/\r?\n/);
  for (let i = 0; i < lines.length; i++) {
    const line = lines[i];
    if (line.length === 0 && i === lines.length - 1) continue;
    stream.write(`${color}[${label}]${colors.reset} ${line}\n`);
  }
}

function killProcessTree(child) {
  if (!child || child.pid == null || child.killed) return;
  if (process.platform === "win32") {
    spawn("taskkill", ["/PID", String(child.pid), "/T", "/F"], {
      stdio: "ignore",
      shell: false,
    });
  } else {
    child.kill("SIGTERM");
  }
}

function shutdown(exitCode = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  for (const child of children) {
    killProcessTree(child);
  }
  setTimeout(() => process.exit(exitCode), 250);
}

process.on("SIGINT", () => shutdown(0));
process.on("SIGTERM", () => shutdown(0));

for (const svc of services) {
  const cwd = path.resolve(rootDir, svc.cwd);
  const color = colors[svc.name] || "";
  console.log(`${color}[${svc.name}]${colors.reset} Starting (${svc.url})...`);

  const child = spawn(resolveCommand(svc.command), svc.args, {
    cwd,
    env: process.env,
    stdio: ["ignore", "pipe", "pipe"],
    shell: process.platform === "win32",
  });

  children.push(child);

  child.stdout.on("data", (chunk) => prefixLines(svc.name, color, chunk, process.stdout));
  child.stderr.on("data", (chunk) => prefixLines(svc.name, color, chunk, process.stderr));

  child.on("exit", (code) => {
    if (!shuttingDown) {
      console.error(`${color}[${svc.name}]${colors.reset} Exited with code ${code ?? 0}`);
      shutdown(code ?? 1);
    }
  });
}
