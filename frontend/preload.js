const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("electronAPI", {
  showNotification: (title, body) =>
    ipcRenderer.send("show-notification", { title, body }),
});

// Expose API base URL to renderer
contextBridge.exposeInMainWorld("APP_CONFIG", {
  apiBase: "http://127.0.0.1:8000",
  wsBase: "ws://127.0.0.1:8000",
});
