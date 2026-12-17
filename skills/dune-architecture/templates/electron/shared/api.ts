/** Everything the renderer may ask the main process to do. Preload implements it; both sides import this type. */
export interface HostApi {
  appVersion(): Promise<string>;
}

export const channels = { appVersion: 'app:version' } as const;
