module.exports = {
  flowFile: 'flows.json',
  uiPort: 1880,
  contextStorage: { default: { module: 'memory' }, durable: { module: 'localfilesystem' } },
  // Private LAN demo only. Set adminAuth and TLS before exposing to shared networks.
  editorTheme: { projects: { enabled: false } },
  logging: { console: { level: 'info', metrics: false, audit: false } }
};
