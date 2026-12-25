/** Public consumer transport tests. Synthetic Core API stubs, real consolidation module. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
const inputs = {
  availability: readFileSync(new URL("../static/selection/ingredient-availability.js",import.meta.url),"utf8"),
  selectionApp: readFileSync(new URL("../static/selection/selection-app.js",import.meta.url),"utf8"),
};
const noop = () => {};
const CURRENT = "https://cookigram.example.invalid/cookigram/recipes/fixture/index.html?variant=robot#step";
const CANONICAL = "https://cookigram.example.invalid/cookigram/recipes/fixture/";
const CLEAN_CURRENT = "https://cookigram.example.invalid/cookigram/recipes/fixture/index.html";
const RECIPE = [
  {slug:"a",title:"A",shopping:{aisles:{"Fruits & Légumes":[{slug:"oignon",name:"Oignons",quantity:"2 pièces",aisle:"Fruits & Légumes"}]}}},
  {slug:"b",title:"B",shopping:{aisles:{"Fruits & Légumes":[{slug:"oignon",name:"Oignons",quantity:"150 g",aisle:"Fruits & Légumes"}]}}}
];
const EXPECTED_SHOPPING = "Oignons : 150 g";
let serial = 0;

function makeNode() {
  const handlers = new Map(), classes = new Set();
  return {
    textContent:"",innerHTML:"",hidden:true,value:"",style:{},handlers, classes,
    classList:{add(x){classes.add(x)},remove(x){classes.delete(x)},contains(x){return classes.has(x)}},
    addEventListener(name,fn){handlers.set(name,fn)},
    querySelector(){return null},querySelectorAll(){return []},
    setAttribute:noop, remove:noop, select:noop
  };
}
function configure(options = {}) {
  const sent=[], copied=[], temps=new Set(), legacyCopies=[], toasts=[], focusCalls=[];
  let fetches=0;
  const canonical = "canonical" in options ? options.canonical : CANONICAL + "?preview=1#v";
  const label=makeNode(), shareBtn=makeNode(); shareBtn.querySelector=()=>label;
  const toast=makeNode();
  Object.defineProperty(toast,"innerHTML",{get(){return toasts.at(-1)||""},set(v){toasts.push(v)}});
  const selectors=new Map([
    [".toast",toast],[".recipe-heading p",{textContent:"Description fictive"}],
    ["[data-selection-list]",makeNode()],["[data-selection-empty]",makeNode()],
    ["[data-selection-shopping]",makeNode()],["[data-shopping-list]",makeNode()],
    ["[data-shopping-loading]",makeNode()],[".selection-planner-link",makeNode()],
    ["[data-copy-shopping]",makeNode()],["[data-share-shopping]",makeNode()],
    ["[data-export-shopping]",makeNode()]
  ]);
  if(canonical!==null)selectors.set('link[rel="canonical"]',{href:canonical});
  const activeElement={focus(opts){focusCalls.push(opts)}};
  let activeTemp=null;
  const docHandlers=new Map();
  const storage=new Map([["cookigram:recipe-selection", JSON.stringify(RECIPE.map(({slug,title})=>({slug,title})))]]);
  const localStorage={getItem:k=>storage.get(k)??null,setItem:(k,v)=>storage.set(k,String(v)),removeItem:k=>storage.delete(k),clear:()=>storage.clear(),key:i=>Array.from(storage.keys())[i]??null,get length(){return storage.size}};
  // Availability uses real module and storage. Seed through its real setter below.
  const append = n=>{temps.add(n);activeTemp=n};
  const document={
    title:"Recette fictive",activeElement,
    querySelector:s=>selectors.get(s)||null,
    querySelectorAll:s=>s===".share-btn"?[shareBtn]:[],
    createElement(){const n=makeNode();n.remove=()=>{temps.delete(n);if(activeTemp===n)activeTemp=null};return n},
    body:{appendChild:append,append,removeChild:n=>n.remove()},
    addEventListener:(n,f)=>docHandlers.set(n,f),
    dispatchEvent:e=>docHandlers.get(e.type)?.(e)
  };
  if(options.exec!=="absent") document.execCommand=(method)=>{
    assert.equal(method,"copy");
    legacyCopies.push(activeTemp?.value);
    if(options.exec==="throws")throw new Error("legacy denied");
    return options.exec===true;
  };
  const nav={};
  if(options.clipboard!=="absent")nav.clipboard={writeText:async text=>{
    copied.push(text);
    if(options.clipboard==="reject")throw new Error("clipboard denied");
  }};
  if(options.share!=="absent")nav.share=async payload=>{
    sent.push(payload);
    if(options.mutate)options.mutate(localStorage);
    if(options.share==="abort")throw new DOMException("cancelled","AbortError");
    if(options.share==="reject")throw new DOMException("denied","NotAllowedError");
    if(options.share==="null")throw null;
  };
  Object.defineProperty(globalThis,"navigator",{configurable:true,value:nav});
  Object.assign(globalThis,{
    document,localStorage,window:{location:{href:options.current||CURRENT},addEventListener:noop},
    fetch:async url=>{assert.equal(url,"../recipes.json");fetches++;return {json:async()=>RECIPE}},
    requestAnimationFrame:fn=>{fn();return 1},setTimeout:()=>1,clearTimeout:noop,
  });
  return {sent,copied,legacyCopies,toasts,shareBtn,label,temps,focusCalls,selectors,localStorage,get fetches(){return fetches}};
}
const data = (source, id) => "data:text/javascript;base64,"+Buffer.from(source+"\n// synthetic module instance "+id).toString("base64");
async function setup(options) {
  const env = configure(options);
  const id = ++serial;
  const availabilityUrl=data(inputs.availability,id);
  const availabilityModule=await import(availabilityUrl);
  availabilityModule.setIngredientAvailable("a","oignon",true,"main",env.localStorage);
  const selectionURL=data('export const getRecipeSelection=()=>JSON.parse(localStorage.getItem("cookigram:recipe-selection")||"[]");export const toggleRecipeSelection=()=>{throw new Error("not part of fixture");};',id);
  const utilsURL=data('export const showToast=message=>{document.querySelector(".toast").innerHTML=message;};',id);
  const moduleSource=inputs.selectionApp
    .replace('"../assets/js/modules/recipe-selection.js"',JSON.stringify(selectionURL))
    .replace('"./ingredient-availability.js"',JSON.stringify(availabilityUrl))
    .replace('"../assets/js/modules/utils.js"',JSON.stringify(utilsURL));
  await import(data(moduleSource,id));
  await new Promise(setImmediate);
  assert.equal(env.fetches,1);
  env.click=()=>env.selectors.get("[data-share-shopping]").handlers.get("click")();
  env.copyClick=()=>env.selectors.get("[data-copy-shopping]").handlers.get("click")();
  return env;
}
test("Selection native sends actual remaining items, synchronous share",async()=>{
  const e=await setup({});const pending=e.click();assert.equal(e.sent.length,1);await pending;
  assert.deepEqual(e.sent,[{title:"Courses · Ma sélection",text:EXPECTED_SHOPPING}]);
  assert.deepEqual(e.copied,[]);
});
test("Selection AbortError is normal, no fallback/toast",async()=>{
  const e=await setup({share:"abort"});await e.click();
  assert.deepEqual(e.copied,[]);assert.deepEqual(e.legacyCopies,[]);assert.deepEqual(e.toasts,[]);
});
test("Selection native rejection -> fallback to clipboard with actual remaining items",async()=>{
  const e=await setup({share:"reject"});await e.click();
  assert.deepEqual(e.copied,[EXPECTED_SHOPPING]);assert.match(e.toasts.at(-1)||"",/copiée/);
});
test("Selection null native rejection -> fallback",async()=>{
  const e=await setup({share:"null"});await e.click();assert.deepEqual(e.copied,[EXPECTED_SHOPPING]);
});
test("Selection native absent -> fallback to clipboard",async()=>{
  const e=await setup({share:"absent"});await e.click();
  assert.deepEqual(e.copied,[EXPECTED_SHOPPING]);assert.match(e.toasts.at(-1)||"",/copiée/);
});
test("Selection rejection -> fallback preserves exact original snapshot",async()=>{
  const e=await setup({share:"reject",mutate:storage=>storage.setItem("cookigram:recipe-selection","[]")});
  await e.click();assert.equal(e.sent[0].text,EXPECTED_SHOPPING);assert.deepEqual(e.copied,[EXPECTED_SHOPPING]);
});
test("Selection direct copy remains usable if legacy true",async()=>{
  const e=await setup({clipboard:"reject",exec:true});await e.copyClick();
  assert.deepEqual(e.legacyCopies,[EXPECTED_SHOPPING]);assert.equal(e.temps.size,0);
  assert.match(e.toasts.at(-1)||"",/copiée/);
});
for(const exec of [false,"throws","absent"]){
  test("Selection native failure + both copy paths fail ("+exec+") -> explicit existing export fallback",async()=>{
    const e=await setup({share:"reject",clipboard:"reject",exec});await e.click();
    assert.equal(e.temps.size,0);assert.match(e.toasts.at(-1)||"",/Copie impossible.*Exporter/);
    assert.equal(e.toasts.some(t=>t.includes("copiée")),false);
    assert.equal(e.selectors.get("[data-export-shopping]").handlers.has("click"),true);
  });
}
test("Selection direct copy failure -> explicit export fallback",async()=>{
  const e=await setup({clipboard:"reject",exec:false});await e.copyClick();
  assert.equal(e.temps.size,0);assert.match(e.toasts.at(-1)||"",/Copie impossible.*Exporter/);
});
