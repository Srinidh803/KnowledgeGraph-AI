// Run inline production UI script with a tiny DOM and synthetic HTTP replies.
const vm=require('vm'),fs=require('fs'),assert=require('assert');
const script=fs.readFileSync('static/index.html','utf8').split('<script>')[1].split('</script>')[0];
let elems=new Map(),requests=[],example={dataset:{question:'What does Unknown Portal use?'}};
function element(){return {value:'',disabled:false,textContent:'',children:[],
 replaceChildren(){this.children=[]},append(...a){this.children.push(...a)},setAttribute(){},focus(){}}}
function get(id){if(!elems.has(id))elems.set(id,element());return elems.get(id)}
const graph={nodes:['Atlas Portal','Billing Gateway'],edges:[{subject:'Atlas Portal',relation:'depends on',object:'Billing Gateway'}]};
const response=d=>({ok:true,json:async()=>d});
const context={document:{getElementById:get,createElement:element,createElementNS:element,querySelectorAll:()=>[example]},
 fetch:async(url,opts)=>{requests.push({url,opts});if(url==='/api/graph')return response(graph);
 const q=JSON.parse(opts.body);assert.deepStrictEqual(Object.keys(q).sort(),['k','method','question']);
 if(q.question.includes('Unknown'))return response({status:'abstained',answer:'No sufficient evidence.',sources:[],paths:[]});
 return response({status:'evidence',answer:'[S1] Atlas Portal depends on Billing Gateway.',sources:[{citation:'S1',name:'services.txt',location:'text',ordinal:1,score:1,text:'Atlas Portal depends on Billing Gateway.'}],paths:[{depth:2,subject:'Atlas Portal',relation:'depends on',object:'Billing Gateway',citation:'S1'}]});}};
get('question').value='Atlas Portal';get('method').value='hybrid';
vm.runInNewContext(script,context);
(async()=>{
 await new Promise(r=>setImmediate(r));assert(get('graph').children.length>0);
 await get('ask').onclick();assert(get('answer').textContent.includes('[S1]'));assert.strictEqual(get('sources').children.length,1);
 example.onclick();await get('ask').onclick();assert(get('answer').textContent.includes('No sufficient evidence'));assert.strictEqual(get('sources').children.length,0);
 assert.deepStrictEqual(requests.map(x=>x.url),['/api/graph','/api/query','/api/query']);console.log('Public UI script: fixed graph, cited query and abstention rendering pass.');
})().catch(e=>{console.error(e);process.exitCode=1});
