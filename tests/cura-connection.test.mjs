import test from 'node:test';
import assert from 'node:assert/strict';
import path from 'node:path';
import {spawnSync} from 'node:child_process';
import {fileURLToPath,pathToFileURL} from 'node:url';

const module=pathToFileURL(path.join(path.dirname(fileURLToPath(import.meta.url)),'../src/cura-connection.mjs')).href;
function resolved(env){
  const clean={...process.env,...env};
  for(const [key,value] of Object.entries(env))if(value===undefined)delete clean[key];
  const child=spawnSync(process.execPath,['--input-type=module','-e',`import {connectionPath} from ${JSON.stringify(module)};console.log(connectionPath)`],{env:clean,encoding:'utf8'});
  assert.equal(child.status,0,child.stderr);
  return child.stdout.trim();
}
const linuxOnly={skip:process.platform!=='linux'&&'XDG discovery applies to Linux'};

test('Linux connection file follows XDG_CONFIG_HOME, matching the Cura plugin',linuxOnly,()=>{
  assert.equal(resolved({XDG_CONFIG_HOME:'/fixture/xdg',CURA_MCP_BRIDGE_CONNECTION_PATH:undefined,CURA_MCP_CURA_VERSION:undefined}),
    '/fixture/xdg/cura/5.14/cura-mcp-bridge.json');
});
test('Linux connection file defaults to the home .config folder',linuxOnly,()=>{
  assert.equal(resolved({HOME:'/fixture/user',XDG_CONFIG_HOME:undefined,CURA_MCP_BRIDGE_CONNECTION_PATH:undefined,CURA_MCP_CURA_VERSION:'5.13'}),
    '/fixture/user/.config/cura/5.13/cura-mcp-bridge.json');
});
test('explicit connection path overrides platform discovery',()=>{
  const explicit=path.join(path.sep,'fixture','explicit.json');
  assert.equal(resolved({CURA_MCP_BRIDGE_CONNECTION_PATH:explicit}),explicit);
});
