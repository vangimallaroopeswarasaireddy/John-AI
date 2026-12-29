const { contextBridge } = require('electron');

contextBridge.exposeInMainWorld('johnDesktop', {
  platform: process.platform,
  version: '0.1.0',
});
