import test from 'node:test';
import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import {mkdtemp,writeFile,mkdir,rm} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import path from 'node:path';

test('waiting, diagnostics, screenshots, UFP export and undo use the loopback bridge',async t=>{
  let states=[],loads=[],save={status:'running'};const posts=[];
  const mock=createServer(async(req,res)=>{
    assert.equal(req.headers['x-cura-bridge-token'],'mock-secret');
    res.setHeader('content-type','application/json');
    if(req.method==='GET'&&req.url==='/v1/status')
      return res.end(JSON.stringify({schema_version:1,slice:{backend_state:states.length>1?states.shift():states[0]},project_loads:loads}));
    let body='';for await(const chunk of req)body+=chunk;
    const payload=JSON.parse(body);posts.push({url:req.url,payload});
    if(req.url==='/v1/commands/inspect')return res.end(JSON.stringify({machine:{id:'test-s5'},scene_revision:'scene-1',
      post_processing_revision:'post-1',scene_nodes:[]}));
    if(req.url==='/v1/commands/inspect_diagnostics')return res.end(JSON.stringify({can_slice:false,setting_errors:[{key:'layer_height'}]}));
    if(req.url==='/v1/commands/project_save_status')return res.end(JSON.stringify(save));
    if(req.url==='/v1/commands/screenshot')return res.end(JSON.stringify({image_png:'AAAA',width:payload.max_width}));
    res.end(JSON.stringify({accepted:true}));
  });
  await new Promise(resolve=>mock.listen(0,'127.0.0.1',resolve));t.after(()=>mock.close());
  const folder=await mkdtemp(path.join(tmpdir(),'cura-wait-test-'));t.after(()=>rm(folder,{recursive:true,force:true}));
  const staging=path.join(folder,'staged');await mkdir(staging);
  const connection=path.join(folder,'connection.json');
  await writeFile(connection,JSON.stringify({host:'127.0.0.1',port:mock.address().port,token:'mock-secret'}));
  process.env.CURA_MCP_BRIDGE_CONNECTION_PATH=connection;process.env.CURA_MCP_PRINT_FILE_ROOT=staging;
  const {handleCuraApi,waitForCura,curaApiTools}=await import('../src/cura-api.mjs');
  const fast={interval:5,settle:5};

  // A Done that Cura resets right after a change must not count as the new slice.
  states=['Done','Processing','Processing','Done'];
  let result=await waitForCura({operation:'slice',timeout_seconds:5},fast);
  assert.deepEqual([result.finished,result.succeeded,result.slice.backend_state],[true,true,'Done']);
  states=['Disabled'];
  result=await waitForCura({operation:'slice'},fast);
  assert.deepEqual([result.finished,result.succeeded,result.diagnostics.setting_errors[0].key],[true,false,'layer_height']);
  states=['Processing'];
  result=await waitForCura({operation:'slice',timeout_seconds:1},{interval:300,settle:5});
  assert.equal(result.finished,false);assert.match(result.detail,/Still running/);

  await assert.rejects(()=>waitForCura({operation:'project_load'},fast),/No matching project load/);
  loads=[{operation_id:'old',status:'completed'},{operation_id:'new',status:'failed',detail:'fixture'}];
  assert.equal((await waitForCura({operation:'project_load'},fast)).load.operation_id,'new');
  assert.equal((await waitForCura({operation:'project_load',operation_id:'old'},fast)).load.status,'completed');
  await assert.rejects(()=>waitForCura({operation:'project_save'},fast),/operation_id/);
  setTimeout(()=>{save={status:'completed',sha256:'fixture'};},20);
  assert.equal((await waitForCura({operation:'project_save',operation_id:'save-1'},fast)).save.status,'completed');
  for(const bad of [{operation:'print'},{operation:'slice',timeout_seconds:0},{operation:'slice',timeout_seconds:121},{operation:'slice',operation_id:''}])
    await assert.rejects(()=>waitForCura(bad,fast));

  assert.equal((await handleCuraApi('cura_diagnostics',{})).can_slice,false);
  assert.equal((await handleCuraApi('cura_screenshot',{max_width:800})).width,800);
  for(const name of ['cura_wait','cura_diagnostics','cura_screenshot'])
    assert.equal(curaApiTools.find(tool=>tool.name===name).annotations.readOnlyHint,true);

  posts.length=0;
  const target=path.join(staging,'part.ufp');
  const exportAction={action:'export_ufp',file_path:target};
  const confirmation=await handleCuraApi('confirm_cura_operation',exportAction);
  assert.equal(posts.some(post=>post.url.endsWith('/export_ufp')),false);
  await handleCuraApi('cura_operation',{...exportAction,confirmation_token:confirmation.confirmation_token});
  assert.equal(posts.find(post=>post.url.endsWith('/export_ufp')).payload.file_path,target);
  await assert.rejects(()=>handleCuraApi('confirm_cura_operation',{action:'export_ufp',file_path:path.join(folder,'outside.ufp')}),/staging/);
  await assert.rejects(()=>handleCuraApi('confirm_cura_operation',{action:'export_ufp',file_path:path.join(staging,'part.gcode')}),/\.ufp/);
  await assert.rejects(()=>handleCuraApi('confirm_cura_operation',{action:'export_ufp',file_path:target,build_plate:1}),/only file_path/);

  const undo=await handleCuraApi('confirm_cura_operation',{action:'undo'});
  await handleCuraApi('cura_operation',{action:'undo',confirmation_token:undo.confirmation_token});
  assert.equal(posts.find(post=>post.url.endsWith('/undo')).payload.expected_scene,'scene-1');
  await assert.rejects(()=>handleCuraApi('confirm_cura_operation',{action:'redo',object_ids:['1']}),/Unexpected scene/);

  await handleCuraApi('cura_navigate',{view:'preview',layer:20,minimum_layer:2});
  assert.deepEqual(posts.at(-1).payload,{view:'preview',layer:20,minimum_layer:2});
  await handleCuraApi('cura_navigate',{view:'dismiss_messages'});
  assert.deepEqual(posts.at(-1).payload,{view:'dismiss_messages'});
  await assert.rejects(()=>handleCuraApi('cura_navigate',{view:'prepare',layer:3}),/preview view only/);
  await assert.rejects(()=>handleCuraApi('cura_navigate',{view:'preview',layer:1.5}),/whole numbers/);
});
