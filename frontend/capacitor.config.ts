import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.maihelp.app',
  appName: 'mAIhelp',
  webDir: 'dist',
  server: {
    cleartext: true,
  },
  android: {
    // The app page is served from https://localhost but the PoC backend speaks plain http.
    allowMixedContent: true,
  },
};

export default config;
