const { app, BrowserWindow, ipcMain, Notification, session } = require("electron");
const path = require("path");
const fs = require("fs");
const { spawn } = require("child_process");

const API_BASE = "http://127.0.0.1:8000";
let mainWindow;
let pythonProcess;
let backendOwnedByElectron = false;

const cameraCompatibilityMode =
  process.argv.includes("--camera-safe") || process.env.FACEID_CAMERA_SAFE_MODE === "1";

if (cameraCompatibilityMode) {
  app.disableHardwareAcceleration();
  console.log("Electron camera compatibility mode enabled.");
}

// --- Start Python backend ---
async function isBackendReady() {
  try {
    const res = await fetch(`${API_BASE}/health`);
    return res.ok;
  } catch (_) {
    return false;
  }
}

function getBackendPythonPath() {
  const backendDir = path.join(__dirname, "..", "backend");
  const isWin = process.platform === "win32";
  const pythonExe = isWin 
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");

  return { backendDir, pythonExe };
}

// --- Start Python backend ---
async function startPythonBackend() {
  if (await isBackendReady()) {
    console.log("Using already-running Python backend.");
    backendOwnedByElectron = false;
    return { ok: true, reused: true };
  }

  const { backendDir, pythonExe } = getBackendPythonPath();
  if (!fs.existsSync(pythonExe)) {
    return {
      ok: false,
      message: `Backend Python was not found at ${pythonExe}. Create the backend .venv or start the backend manually.`,
    };
  }

  pythonProcess = spawn(pythonExe, ["main.py"], {
    cwd: backendDir,
    stdio: ["ignore", "pipe", "pipe"],
    windowsHide: true,
  });
  backendOwnedByElectron = true;

  pythonProcess.stdout.on("data", (data) => {
    console.log("[Python]", data.toString().trim());
  });
  pythonProcess.stderr.on("data", (data) => {
    console.error("[Python ERR]", data.toString().trim());
  });
  pythonProcess.on("close", (code) => {
    console.log("[Python] exited with code", code);
    pythonProcess = null;
    backendOwnedByElectron = false;
  });
  pythonProcess.on("error", (err) => {
    console.error("[Python] failed to start:", err.message);
  });

  console.log("Python backend started (PID:", pythonProcess.pid, ")");
  return { ok: true, reused: false };
}

// --- Wait for backend to be ready ---
async function waitForBackend(retries = 90, delayMs = 1000) {
  for (let i = 0; i < retries; i++) {
    if (await isBackendReady()) {
      console.log("Backend is ready.");
      return true;
    }
    await new Promise((r) => setTimeout(r, delayMs));
  }
  console.error("Backend did not become ready in time.");
  return false;
}

function createStartupErrorWindow(message) {
  mainWindow = new BrowserWindow({
    width: 820,
    height: 420,
    minWidth: 700,
    minHeight: 360,
    backgroundColor: "#0f0f13",
  });

  const html = `
    <!doctype html>
    <html>
      <head>
        <meta charset="utf-8">
        <title>FaceID Startup Error</title>
        <style>
          body { margin:0; font-family:Segoe UI,Arial,sans-serif; background:#0f0f13; color:#f1f1f5; }
          main { padding:34px; }
          h1 { font-size:22px; margin:0 0 12px; }
          p { color:#a1a1b5; line-height:1.5; }
          code { display:block; background:#18181f; border:1px solid rgba(255,255,255,.08); padding:14px; border-radius:6px; color:#fca5a5; white-space:pre-wrap; }
        </style>
      </head>
      <body>
        <main>
          <h1>Backend is not ready</h1>
          <p>FaceID could not start or connect to the FastAPI backend.</p>
          <code>${escapeHtml(message)}</code>
          <p>Start PostgreSQL and the backend manually, then reopen the app.</p>
        </main>
      </body>
    </html>`;

  mainWindow.loadURL(`data:text/html;charset=utf-8,${encodeURIComponent(html)}`);
}

// --- Create main window ---
function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1280,
    height: 800,
    minWidth: 1024,
    minHeight: 640,
    backgroundColor: "#0f0f13",
    titleBarStyle: "hidden",
    titleBarOverlay: {
      color: "#0f0f13",
      symbolColor: "#ffffff",
      height: 36,
    },
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.loadFile(path.join(__dirname, "renderer", "index.html"));

  if (process.argv.includes("--dev")) {
    mainWindow.webContents.openDevTools({ mode: "detach" });
  }
}

// --- App lifecycle ---
app.whenReady().then(async () => {
  session.defaultSession.setPermissionRequestHandler((webContents, permission, callback) => {
    callback(permission === "media");
  });

  const startResult = await startPythonBackend();
  if (!startResult.ok) {
    createStartupErrorWindow(startResult.message);
    return;
  }

  const ready = await waitForBackend();
  if (!ready) {
    createStartupErrorWindow("Timed out waiting for http://127.0.0.1:8000/health.");
    return;
  }

  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (pythonProcess && backendOwnedByElectron) {
    pythonProcess.kill();
  }
  if (process.platform !== "darwin") app.quit();
});

// --- IPC: Windows toast notifications ---
ipcMain.on("show-notification", (event, { title, body }) => {
  if (Notification.isSupported()) {
    new Notification({ title, body }).show();
  }
});

function escapeHtml(value) {
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}
