const { app, BrowserWindow, ipcMain, Notification, session } = require("electron");
const path = require("path");
const { spawn } = require("child_process");

const API_BASE = "http://127.0.0.1:8000";
let mainWindow;
let pythonProcess;

// --- Start Python backend ---
function startPythonBackend() {
  const backendDir = path.join(__dirname, "..", "backend");
  
  // Ensure we use the virtual environment's Python
  const isWin = process.platform === "win32";
  const pythonExe = isWin 
    ? path.join(backendDir, ".venv", "Scripts", "python.exe")
    : path.join(backendDir, ".venv", "bin", "python");

  pythonProcess = spawn(pythonExe, ["main.py"], {
    cwd: backendDir,
    stdio: ["ignore", "pipe", "pipe"],
  });

  pythonProcess.stdout.on("data", (data) => {
    console.log("[Python]", data.toString().trim());
  });
  pythonProcess.stderr.on("data", (data) => {
    console.error("[Python ERR]", data.toString().trim());
  });
  pythonProcess.on("close", (code) => {
    console.log("[Python] exited with code", code);
  });

  console.log("Python backend started (PID:", pythonProcess.pid, ")");
}

// --- Wait for backend to be ready ---
async function waitForBackend(retries = 20, delayMs = 1000) {
  for (let i = 0; i < retries; i++) {
    try {
      const res = await fetch(`${API_BASE}/health`);
      if (res.ok) {
        console.log("Backend is ready.");
        return true;
      }
    } catch (_) {}
    await new Promise((r) => setTimeout(r, delayMs));
  }
  console.error("Backend did not become ready in time.");
  return false;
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

  startPythonBackend();
  await waitForBackend();
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (pythonProcess) {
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
