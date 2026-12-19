const { contextBridge, ipcRenderer } = require("electron");
contextBridge.exposeInMainWorld("naiwa", {
  server: () => ipcRenderer.invoke("server"),
  setServer: (s) => ipcRenderer.invoke("setServer", s),
  save: (buf, ext, copy) => ipcRenderer.invoke("save", buf, ext, copy),
});
