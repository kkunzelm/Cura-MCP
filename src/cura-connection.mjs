import os from 'node:os';
import path from 'node:path';

const version = process.env.CURA_MCP_CURA_VERSION || '5.14';
if (!/^\d+\.\d+$/.test(version)) throw new Error('CURA_MCP_CURA_VERSION must be major.minor');
// Mirrors Uranium's Resources.getConfigStoragePath(), where the plugin writes the
// connection file: Linux and other XDG desktops use XDG_CONFIG_HOME or ~/.config.
const xdgConfig = process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config');
const configRoot = process.platform === 'darwin'
  ? path.join(os.homedir(), 'Library', 'Application Support')
  : process.platform === 'win32'
    ? process.env.APPDATA || path.join(os.homedir(), 'AppData', 'Roaming')
    : xdgConfig;

export const connectionPath = process.env.CURA_MCP_BRIDGE_CONNECTION_PATH ||
  path.join(configRoot, 'cura', version, 'cura-mcp-bridge.json');
