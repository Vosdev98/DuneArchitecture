import type { HostApi } from '../../shared/api';

declare global {
  interface Window {
    readonly host: HostApi;
  }
}

/** The renderer's only way to reach the main process. */
export const host: HostApi = window.host;
