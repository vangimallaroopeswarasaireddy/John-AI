const { contextBridge } = require('electron');
contextBridge.exposeInMainWorld('johnBrain', { version: '0.1.0', platform: process.platform });
