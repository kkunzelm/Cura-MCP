import assert from 'node:assert/strict';
import {createServer} from 'node:http';
import test from 'node:test';

test('named print-job actions bind to the job, protect the active job and wait without writing',async t=>{
  let printerState='printing',active={state:'printing',name:'bracket',uuid:'active-1'};
  let queue=[{uuid:'active-1',name:'bracket',status:'printing'},{uuid:'queued-2',name:'clip',status:'queued'}];
  const writes=[];
  const mock=createServer(async(req,res)=>{
    res.setHeader('Content-Type','application/json');
    let body='';for await(const chunk of req)body+=chunk;
    if(req.method!=='GET'){writes.push({method:req.method,url:req.url,body:body?JSON.parse(body):null});res.statusCode=204;return res.end();}
    if(req.url==='/api/v1/printer/status')return res.end(JSON.stringify(printerState));
    if(req.url==='/api/v1/print_job'){if(!active){res.statusCode=404;return res.end('{}');}return res.end(JSON.stringify(active));}
    if(req.url==='/cluster-api/v1/print_jobs/')return res.end(JSON.stringify(queue));
    res.statusCode=404;res.end('{}');
  });
  await new Promise(resolve=>mock.listen(0,'127.0.0.1',resolve));t.after(()=>mock.close());
  process.env.CURA_PRINTER_BASE_URL=`http://127.0.0.1:${mock.address().port}`;
  const {handlePrinterApi,printerApiTools}=await import('../src/printer-api.mjs');
  assert.equal(printerApiTools.find(tool=>tool.name==='print_job_action').annotations.destructiveHint,true);

  const pause=await handlePrinterApi('confirm_print_job_action',{action:'pause'});
  assert.deepEqual(pause.job,{name:'bracket',uuid:'active-1',state:'printing'});assert.equal(writes.length,0);
  const done=await handlePrinterApi('print_job_action',{action:'pause',confirmation_token:pause.confirmation_token});
  assert.equal(done.http_status,204);
  assert.deepEqual(writes[0],{method:'PUT',url:'/api/v1/print_job/state',body:{target:'pause'}});
  // One use, and a token for one action never authorizes another.
  await assert.rejects(()=>handlePrinterApi('print_job_action',{action:'pause',confirmation_token:pause.confirmation_token}),/Confirmation/);
  const resume=await handlePrinterApi('confirm_print_job_action',{action:'resume'});
  await assert.rejects(()=>handlePrinterApi('print_job_action',{action:'abort',confirmation_token:resume.confirmation_token}),/Confirmation/);
  assert.equal(writes.length,1);

  // Queue changes are allowed while another job prints, but never on the printing job.
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'delete_queued',job_uuid:'active-1'}),/not waiting/);
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'delete_queued',job_uuid:'missing'}),/not waiting/);
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'delete_queued'}),/job_uuid/);
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'abort',job_uuid:'queued-2'}),/omit job_uuid/);
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'delete_queued',job_uuid:'../x'}),/job_uuid/);
  const top=await handlePrinterApi('confirm_print_job_action',{action:'move_to_top',job_uuid:'queued-2'});
  await handlePrinterApi('print_job_action',{action:'move_to_top',job_uuid:'queued-2',confirmation_token:top.confirmation_token});
  assert.deepEqual(writes[1],{method:'POST',url:'/cluster-api/v1/print_jobs/queued-2/action/move',body:{to_position:0,list:'queued'}});
  const remove=await handlePrinterApi('confirm_print_job_action',{action:'delete_queued',job_uuid:'queued-2'});
  queue=[queue[0],{...queue[1],status:'printing'}];
  await assert.rejects(()=>handlePrinterApi('print_job_action',{action:'delete_queued',job_uuid:'queued-2',confirmation_token:remove.confirmation_token}),/not waiting/);
  assert.equal(writes.length,2);

  active=null;printerState='idle';
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'abort'}),/No active print job/);
  await assert.rejects(()=>handlePrinterApi('confirm_print_job_action',{action:'explode'}),/Unknown/);
});

test('printer wait returns on the requested condition and never treats an unreachable printer as finished',async()=>{
  const {waitForPrinter,printerMonitorTools}=await import('../src/printer-monitor.mjs');
  assert.equal(printerMonitorTools.find(tool=>tool.name==='printer_wait').annotations.readOnlyHint,true);
  const sequence=rows=>{let i=0;return async()=>rows[Math.min(i++,rows.length-1)];};
  const row=(job_state,printer_state='printing',complete=true)=>({complete,job_state,printer_state});
  let result=await waitForPrinter({until:'finished',timeout_seconds:5},{interval:5,read:sequence([row('printing'),row('post_print'),row('wait_cleanup')])});
  assert.deepEqual([result.finished,result.operator_action_needed,result.status.job_state],[true,true,'wait_cleanup']);
  result=await waitForPrinter({until:'state_change',timeout_seconds:5},{interval:5,read:sequence([row('printing'),row('printing'),row('paused')])});
  assert.deepEqual([result.finished,result.initial_job_state,result.status.job_state],[true,'printing','paused']);
  result=await waitForPrinter({until:'finished',timeout_seconds:5},{interval:5,read:sequence([row(null,'idle')])});
  assert.deepEqual([result.finished,result.operator_action_needed],[true,undefined]);
  result=await waitForPrinter({until:'finished',timeout_seconds:5},{interval:2000,read:sequence([row('printing'),row(null,null,false)])});
  assert.deepEqual([result.finished,result.unreachable_polls>0],[false,true]);
  for(const bad of [{until:'later'},{timeout_seconds:4},{timeout_seconds:601},{timeout_seconds:7.5}])
    await assert.rejects(()=>waitForPrinter(bad,{interval:5,read:sequence([row(null)])}));
});
