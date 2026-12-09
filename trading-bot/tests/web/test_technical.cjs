const test = require('node:test');
const assert = require('node:assert/strict');
const { technicalView } = require('../../src/tradebot/web/assets/technical.js');

function input() {
  const time = '2026-12-05T10:00:00Z', receipt = '2026-12-05T10:30:00Z';
  const market = { snapshot_id:'fixture-only', venue:'indodax', symbol:'BTC/IDR',
    available_at:'2026-12-05T10:30:00+00:00', candles:[{close:'150',close_time:time}] };
  const features = { status:'READY', version:'ema20-ema50-atr14-v1', latest:{close_time:time,ema20:'140.5',ema50:'125.5',atr14:'2'} };
  const report = { version:'technical-summary-v1', source:'python', trading_enabled:false, status:'DESCRIPTIVE',trend:'up',
    title:'Susunan teknikal naik',summary:'Close di atas EMA20 dan EMA50. Ini bukan sinyal atau prediksi harga.',
    snapshot_id:'fixture-only', market:{venue:'indodax',symbol:'BTC/IDR'},feature_version:features.version,
    available_at:receipt,candle_closed_at:time,reason_codes:[],
    evidence:[['price:close','150'],['feat:ema20','140.5'],['feat:ema50','125.5'],['feat:atr14','2'],['derived:atr_pct','1.33333333333333333333333333333333333333']]
      .map(([source_id,value])=>({source_id,value,unit:source_id==='derived:atr_pct'?'percent':'quote'})) };
  return {report,market,features};
}

function view(data) { return technicalView(data.report,data.market,data.features); }

test('valid Python report preserves text, time and precise source evidence',()=>{
  const data=input(), result=view(data);
  assert.equal(result.available,true);
  assert.equal(result.title,'Susunan teknikal naik');
  assert.equal(result.summary,data.report.summary);
  assert.equal(result.closedAt,'2026-12-05T10:00:00Z');
});

test('unavailable or invalid report always clears prior text',()=>{
  const data=input();
  for(const report of [null,{}, {...data.report,status:'WAIT',summary:null,evidence:[]}]) {
    const result=view({...data,report});
    assert.equal(result.available,false);
    assert.equal(result.summary,null);
    assert.equal(result.closedAt,null);
  }
});

for(const field of ['source','version','feature_version','snapshot_id','market','available_at','candle_closed_at','trading_enabled','evidence','summary','title','trend']) {
  test(`unbound or malformed ${field} cannot be displayed`,()=>{
    const data=input();
    const values={source:'claude',version:'unknown',feature_version:'other',snapshot_id:'other',market:{venue:'paper',symbol:'SIM/USDT'},
      available_at:'2026-12-05T10:31:00Z',candle_closed_at:'2026-12-05T09:00:00Z',trading_enabled:true,
      evidence:[],summary:'x'.repeat(513),title:null,trend:'buy'};
    data.report[field]=values[field];
    assert.equal(view(data).available,false);
  });
}

test('changed evidence value, identity, duplicate or unit is rejected',()=>{
  for(const change of ['value','id','duplicate','unit','number','nonfinite']) {
    const data=input();
    if(change==='value') data.report.evidence[1].value='1';
    if(change==='id') data.report.evidence[1].source_id='feat:ema99';
    if(change==='duplicate') data.report.evidence[1]=data.report.evidence[0];
    if(change==='unit') data.report.evidence[4].unit='quote';
    if(change==='number') data.report.evidence[1].value=140.5;
    if(change==='nonfinite') data.report.evidence[4].value='NaN';
    assert.equal(view(data).available,false);
  }
});

test('missing market, warmup or missing numeric features prevents stale summary',()=>{
  for(const change of ['market','warmup','close']) {
    const data=input();
    if(change==='market') data.market=null;
    if(change==='warmup') data.features.status='WAIT';
    if(change==='close') data.features.latest=null;
    assert.equal(view(data).available,false);
  }
});
