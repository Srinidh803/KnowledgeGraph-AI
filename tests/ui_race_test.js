// No browser dependency: execute actual inline UI script against deferred fetch and a minimal DOM.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const html=fs.readFileSync('static/index.html','utf8');
const script=html.split('<script>')[1].split('</script>')[0];
const elems=new Map(), requests=[];
function element(){return {value:'',checked:false,textContent:'',children:[],handlers:{},
 replaceChildren(){this.children=[]},append(...n){this.children.push(...n)},setAttribute(){},
 addEventListener(k,f){this.handlers[k]=f}}}
const get=id=>{if(!elems.has(id))elems.set(id,element());return elems.get(id)};
const context={document:{getElementById:get,createElement:element,createElementNS:element},
 fetch:(url,opts)=>new Promise(resolve=>requests.push({url,opts,resolve})),encodeURIComponent,Error,FormData:class{}};
get('project').value='A';get('question').value='Atlas Portal';get('method').value='hybrid';
vm.runInNewContext(script,context);
const response=data=>({ok:true,json:async()=>data});
(async()=>{
 get('graph').children.push('old graph');get('sources').children.push('old evidence');get('answer').textContent='A secret sample';get('generate').checked=true;
 const staleGraph=get('refresh').onclick();const staleQuery=get('ask').onclick();
 assert(requests[0].url.endsWith('/A'));assert(JSON.parse(requests[1].opts.body).project==='A');
 get('project').value='B';get('project').handlers.input();
 assert.strictEqual(get('graph').children.length,0);assert.strictEqual(get('sources').children.length,0);assert(!get('generate').checked);assert(!get('answer').textContent.includes('A secret'));
 requests[0].resolve(response({nodes:['A secret'],edges:[]}));requests[1].resolve(response({answer:'A secret',paths:[],sources:[]}));
 await Promise.all([staleGraph,staleQuery]);
 assert(!get('answer').textContent.includes('A secret'));assert.strictEqual(get('graph').children.length,0);
 const fresh=get('ask').onclick();assert(JSON.parse(requests[2].opts.body).project==='B');requests[2].resolve(response({answer:'B evidence',paths:[],sources:[]}));await fresh;
 assert.strictEqual(get('answer').textContent,'B evidence');console.log('UI race: stale A query and graph cannot repaint B; fresh B works.');
})().catch(e=>{console.error(e);process.exitCode=1});
