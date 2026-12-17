import { contextBridge, ipcRenderer } from 'electron';
import { channels, type HostApi } from '../shared/api';

const host: HostApi = {
  appVersion: () => ipcRenderer.invoke(channels.appVersion),
};

contextBridge.exposeInMainWorld('host', host);
