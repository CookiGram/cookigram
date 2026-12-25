"""Non-activable #438 discovery. Only explicitly verified native fixtures.

Requires existing sibling pilot.py + policy_pilot.py and local Gram 1.7.2.
Not a second Gram implementation, renderer, nutrition engine or publication hook.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from pilot import (  # noqa: E402
    ING, TIMER, TEMP, git_blob, sha, canonical, native_unit, parse_blocks, split_source
)
from policy_pilot import admit, constraint_fields, Rejected  # noqa: E402

SOURCE_REV = "35573b48e14bb79eecb74c3002720a0fcf7107b2"
SOURCE_PATH = "recipes/coeurs-de-canard-soja-gingembre-riz.gram"
SOURCE_SHA = "d883085e42d0a940f2fd573c93c175db56f6168226cfb91382b3844e77461a60"
SOURCE_BLOB = "e5b9729bc6795e93c524e5ec6fb4ef0bc278d439"
SAUCE_ID = "preparer-le-chimichurri"
MODULE = "chimichurri-coriandre-gingembre.gram"
HOST = "coeurs-de-canard-pilote.gram"
FLAGS = ["--skip-db","--no-mass-standardization","--no-yield-calculation","--no-nutrition-estimation"]
# Conservative pilot subset; other official forms need a separate qualification.
USE = re.compile(r'^@use "((?:\./|\.\./)[A-Za-z0-9_./-]+\.gram)" as &([a-z][a-z0-9-]*)$')

def projection(raw: bytes) -> tuple[dict, str, str, str]:
    if sha(raw) != SOURCE_SHA or git_blob(raw) != SOURCE_BLOB:
        raise ValueError("source changed; re-review extraction")
    metadata, _, body, first = split_source(raw)
    steps, skipped = parse_blocks(body, SOURCE_PATH, first)
    if skipped or metadata.get("variants") or metadata["portions"] != 2:
        raise ValueError("unexpected source structure")
    sauce = [step for step in steps if step["id"] == SAUCE_ID]
    if len(sauce) != 1 or len(sauce[0]["units"]) != 11:
        raise ValueError("unexpected source sauce")
    title = metadata["title"]
    header = ["---", f"title: {json.dumps(title, ensure_ascii=False)}", "language: fr", "portions: 2", "---", ""]
    module_header = ["---", "title: Chimichurri coriandre et gingembre", "language: fr", "---", ""]
    inline = list(header)
    host = header + [f'@use "./{MODULE}" as &chimichurri', ""]
    module = list(module_header)
    mapping = []
    changes = []
    for step in steps:
        section = ["## " + step["action"], ""]
        for ordinal, unit in enumerate(step["units"]):
            if unit["kind"] != "substep":
                raise ValueError("unexpected non-substep")
            t, transforms = native_unit(unit["raw"])
            changes.extend({"source_line":unit["line"], **x} for x in transforms)
            mapping.append({
                "step_id":step["id"], "ordinal":ordinal, "source_line":unit["line"],
                "source_sha256":sha(unit["raw"]), "native_sha256":sha(t),
                "ingredient_occurrences":len(list(ING.finditer(unit["raw"]))),
                "timers":[m["duration"] for m in TIMER.finditer(unit["raw"])],
                "temperatures":[m["value"] for m in TEMP.finditer(unit["raw"])],
            })
            section += [t, ""]
        inline += section
        if step["id"] == SAUCE_ID:
            module += section
        else:
            host += section
    old = "Ajouter le chimichurri cru au dernier moment."
    new = "Ajouter le &chimichurri{} cru au dernier moment."
    if host.count(old) != 1:
        raise ValueError("service reference changed")
    host[host.index(old)] = new
    output = lambda parts: "\n".join(parts).rstrip() + "\n"
    inline_text, module_text, host_text = map(output, (inline, module, host))
    receipt = {
        "schema":"cookigram.experimental-module-extraction","version":1,"activation_eligible":False,
        "source_revision":SOURCE_REV, "source_path":SOURCE_PATH,
        "source_blob":SOURCE_BLOB, "source_sha256":SOURCE_SHA,
        "source_as_recorded":metadata.get("source"),"source_author":metadata.get("author"),
        "source_scaling":metadata["scaling"], "host_constraints":constraint_fields(metadata["portions"],metadata["scaling"]),
        "source_appliances":metadata["appliances"], "source_required_equipment":metadata["required_equipment"],
        "declared_total_time":metadata["total_time"],"declared_prep_time":metadata["prep_time"],
        "module_policy":{"output":"single whole preparation as originally used in host",
                         "mass_yield":None,"volume_yield":None,"standalone_portions":None,
                         "quantified_references_admitted":False},
        "source_order":[s["id"] for s in steps],
        "module_step_id":SAUCE_ID,"source_units":mapping,"lexical_transforms":changes,
        "service_reference":{"before":old,"after":new,"quantity":None},
        "native_hashes":{MODULE:sha(module_text),HOST:sha(host_text),"inline-oracle":sha(inline_text)},
    }
    return receipt, module_text, host_text, inline_text

def whole_policy(text: str, alias: str) -> None:
    """Unknown yield: one whole reference, no implicit repeated or measured demand."""
    body = "\n".join(line for line in text.splitlines() if not line.startswith("@use"))
    tokens = re.findall(r"&"+re.escape(alias)+r"(?![A-Za-z0-9_-])(?:\{([^}]*)\})?", body)
    if tokens != [""] or body.count("&"+alias+"{}") != 1:
        raise ValueError("unknown yield: require one explicit unquantified whole reference")

def graph(root: Path, entry: str) -> dict:
    """Pre-CLI path/identity guard. Narrow subset, fail closed; no network aliases.
    This guards paths, not Gram syntax or nutrition. Never reads outside root.
    A trusted staging dir is required (no concurrent/symlink mutation).
    """
    root = root.resolve(strict=True)
    records: dict[str, dict] = {}
    visiting: list[str] = []
    order = []
    def visit(path: Path) -> None:
        # Resolve only after testing lexical containment; reject any symlink member.
        lexical = Path(os.path.abspath(path))
        if not lexical.is_relative_to(root):
            raise ValueError("path outside staging root")
        relative = lexical.relative_to(root)
        cursor = root
        # Reject symlinks even if their target lies inside (stable identity).
        for segment in relative.parts:
            cursor = cursor / segment
            if cursor.is_symlink():
                raise ValueError("symlink not permitted")
        if not lexical.is_file() or lexical.suffix != ".gram":
            raise ValueError("missing or non-recipe path")
        if lexical.resolve(strict=True) != lexical:
            raise ValueError("path alias not admitted")
        name = relative.as_posix()
        if name in visiting:
            raise ValueError("cycle: "+ " -> ".join(visiting+[name]))
        if name in records:
            return
        if len(visiting) >= 16:
            raise ValueError("pilot depth limit")
        raw = lexical.read_bytes()
        visiting.append(name)
        imports = []
        aliases = set()
        for line in raw.decode().splitlines():
            if not line.lstrip().startswith("@use"):
                if "@use" in line:
                    raise ValueError("unguarded import syntax")
                continue
            match = USE.fullmatch(line)
            if not match:
                raise ValueError("unqualified @use specifier or syntax")
            spec, alias = match.groups()
            if alias in aliases:
                raise ValueError("duplicate local binding")
            aliases.add(alias)
            child = lexical.parent / spec
            visit(child)
            imports.append({"target":Path(os.path.abspath(child)).relative_to(root).as_posix(),"binding":alias})
        records[name] = {"sha256":sha(raw),"imports":imports}
        visiting.pop()
        order.append(name)
    visit(root / entry)
    return {"read_once":len(records), "leaves_first":order, "nodes":records}

BASE = """---
title: TEMOIN base fictive
language: fr
---

## Base témoin ->&base
Peser le @temoin alpha{100 g}.

Maintenir ~{2 min}.
"""
SYNTH = {
    "base.gram": BASE,
    "one-twice.gram":'@use "./base.gram" as &base\n\n## Usage\nAjouter &base{25 g}.\n\nAjouter &base{75 g}.\n',
    "two-aliases.gram":'@use "./base.gram" as &premiere\n@use "./base.gram" as &seconde\n\n## Usage\nAjouter &premiere{}.\n\nAjouter &seconde{}.\n',
    "single-whole-twice.gram":'@use "./base.gram" as &base\n\n## Usage\nAjouter &base{}.\n\nAjouter &base{}.\n',
    "left.gram":'@use "./base.gram" as &base\n\n## Gauche ->&gauche\nAjouter &base{50 g}.\n',
    "right.gram":'@use "./base.gram" as &base\n\n## Droite ->&droite\nAjouter &base{150 g}.\n',
    "diamond.gram":'@use "./left.gram" as &gauche\n@use "./right.gram" as &droite\n\n## Usage\nAjouter &gauche{}.\n\nAjouter &droite{}.\n',
    "partial.gram":'@use "./base.gram" as &base\n\n## Usage\nAjouter &base{} au @temoin inconnu{50 g}.\n',
    "cycle-a.gram":'@use "./cycle-b.gram" as &base\n## A\nAjouter &base{}.\n',
    "cycle-b.gram":'@use "./cycle-a.gram" as &base\n## B\nAjouter &base{}.\n',
    "missing.gram":'@use "./absent.gram" as &base\n## Usage\nAjouter &base{}.\n',
    "unknown-ref.gram":'@use "./base.gram" as &base\n## Usage\nAjouter &inconnue{}.\n',
    "outside.gram":'@use "../outside-fixture.gram" as &base\n## Usage\nAjouter &base{}.\n',
    "outside-symlink.gram":'@use "./lien.gram" as &base\n## Usage\nAjouter &base{}.\n',
    "unsafe-url.gram":'@use "https://example.invalid/fixture.gram" as &base\n## Usage\nAjouter &base{}.\n',
}
DB = """# Artificial fixture, not real nutritional data.
temoin-alpha:
  name: temoin alpha
  nutrition:
    calories: 100
    protein: 1
    carbs: 10
    fat: 1
"""
def shopping_summary(v: dict) -> list:
    rows=[]
    for item in v["shopping_list"]:
        row={k:item[k] for k in ("id","qty","unit","variable_entries","multiUnit") if k in item}
        row["occurrence_count"]=len(set(item.get("usageIds",[])))
        if item.get("parts"):
            row["parts"]=sorted(item["parts"],key=lambda x:canonical(x))
        rows.append(row)
    return sorted(rows,key=canonical)

def timers(v: dict) -> list:
    return sorted((s["title"],t["minutes"]) for s in v["sections"] for step in s["steps"]
                  for t in step["content"] if isinstance(t,dict) and t.get("type")=="timer")

def nutrition(v: dict) -> Any:
    return v.get("nutrition") or v.get("metrics",{}).get("nutrition")

def pure_sections(v: dict) -> dict:
    """Compare exact section body after excluding reindexed usage identity/timings.
    Only the added service reference differs by construction.
    """
    def clean(x):
        if isinstance(x,list):return [clean(i) for i in x]
        if isinstance(x,dict):return {k:clean(y) for k,y in x.items() if k not in {"_usageId","usageId","timings"}}
        return x
    return {s["title"]:clean(s["steps"]) for s in v["sections"]}

def qualify(source: Path, gram: Path, work: Path) -> dict:
    if work.exists():raise ValueError("work directory must be new")
    work.mkdir(parents=True)
    home=work/"home";home.mkdir()
    raw=source.read_bytes()
    receipt, module_text, host_text, inline=projection(raw)
    for name,value in ((MODULE,module_text),(HOST,host_text)):
        if (HERE/name).read_text()!=value:raise ValueError(f"native projection drift: {name}")
    if json.loads((HERE/"module-constraints-v1.json").read_text())!=receipt:
        raise ValueError("receipt drift")
    real=work/"real";synthetic=work/"synthetic"
    for folder in (real,synthetic):
        (folder/".gram").mkdir(parents=True)
        (folder/".gram/config.yaml").write_text("{}\n")
    for name,value in ((MODULE,module_text),(HOST,host_text),("inline.gram",inline)):
        (real/name).write_text(value)
    for name,value in SYNTH.items():
        if not value.startswith("---"):
            value=f"---\ntitle: TEMOIN {name}\nlanguage: fr\n---\n\n"+value
        (synthetic/name).write_text(value)
    (synthetic/"db.yaml").write_text(DB)
    (work/"outside-fixture.gram").write_text("## Base\nAjouter le @hors-projet-temoin{99 g}.\n")
    (synthetic/"lien.gram").symlink_to("../outside-fixture.gram")
    # Call only the approved local commands, not AI or remote search. Scrub env.
    env={"PATH":os.environ["PATH"],"HOME":str(home),"CI":"1","GRAM_NO_UPDATE_CHECK":"1"}
    calls=[]
    def run(folder: Path, name: str, command: list):
        r=subprocess.run([str(gram),*command],cwd=folder,env=env,capture_output=True,text=True,timeout=60)
        (work/(name+".stdout")).write_text(r.stdout)
        (work/(name+".stderr")).write_text(r.stderr)
        calls.append({"name":name,"exit":r.returncode})
        return r.returncode, r.stdout
    status, version=run(real,"version",["--version"])
    assert (status,version.strip())==(0,"1.7.2")
    # Real source constraints and unquantified single batch checked before compiling.
    assert admit(receipt["host_constraints"],2)==1
    for target in (4,8,10):
        try:admit(receipt["host_constraints"],target)
        except Rejected:pass
        else:raise AssertionError("disabled scaling admitted")
    whole_policy(host_text,"chimichurri")
    real_graph=graph(real,HOST)
    assert real_graph["read_once"]==2
    checks={};builds={}
    for file in ("inline.gram",HOST,MODULE):
        code,out=run(real,file+".check",["check",file,"--strict","--skip-db","--format","json"])
        checks[file]={"exit":code,"diagnostics":[{"code":d["code"],"severity":d["severity"]} for d in json.loads(out)["diagnostics"]]}
        code,out=run(real,file+".build",["build",file,*FLAGS])
        assert code==0
        builds[file]=json.loads(out)
    i,b,m=(builds[k] for k in ("inline.gram",HOST,MODULE))
    assert checks[MODULE]=={"exit":0,"diagnostics":[]}
    assert checks[HOST]["diagnostics"]==checks["inline.gram"]["diagnostics"]
    assert checks[HOST]["exit"]!=0 # manufacturer water cannot be inferred
    assert shopping_summary(i)==shopping_summary(b)
    assert all(x["id"]!="chimichurri" for x in b["shopping_list"])
    assert sum(x["occurrence_count"] for x in shopping_summary(b))==25
    assert [s["title"] for s in i["sections"]]!=[s["title"] for s in b["sections"]]
    assert len(b["modules"])==1 and b["modules"][0]["scaleFactor"]==1
    assert timers(i)==timers(b) and ("Préparer le chimichurri",15) in timers(b)
    si,sb,sm=pure_sections(i),pure_sections(b),pure_sections(m)
    assert si["Préparer le chimichurri"]==sb["Préparer le chimichurri"]==sm["Préparer le chimichurri"]
    for title,steps in si.items():
        if title!="Aérer et servir":assert steps==sb[title],title
    assert len(si["Aérer et servir"])==len(sb["Aérer et servir"])
    assert nutrition(b) is None
    # Product admission refuses a larger real request and unknown-yield quantity.
    refused=[]
    for q in ["2","100 g","1 portion","0.5"]:
        bad=host_text.replace("&chimichurri{}","&chimichurri{"+q+"}")
        try:whole_policy(bad,"chimichurri")
        except ValueError:refused.append(q)
        else:raise AssertionError("unmeasured yield admitted")
    # Strictly fictional 2–8 bounds, base anchored, nothing asserted for a real sauce.
    policy=constraint_fields(4,{"enabled":True,"min":2,"max":8,"step":2})
    scales={}
    for target in [2,4,8,10,3]:
        try:scales[str(target)]=str(admit(policy,target))
        except Rejected as exc:scales[str(target)]="refused:"+exc.code
    assert scales=={"2":"0.5","4":"1","8":"2","10":"refused:outside-bounds","3":"refused:off-step"}
    synth_evidence={}
    for file in ("one-twice.gram","two-aliases.gram","single-whole-twice.gram","diamond.gram","partial.gram"):
        g=graph(synthetic,file)
        code,out=run(synthetic,file+".check",["check",file,"--strict","--skip-db","--format","json"])
        diagnostics=[{"code":d["code"],"severity":d["severity"]} for d in json.loads(out)["diagnostics"]]
        code2,out=run(synthetic,file+".build",["build",file,"--db","db.yaml","--no-yield-calculation"])
        assert code2==0
        enriched=json.loads(out);compiled=enriched.get("result",enriched)
        shopcode,shopdata=run(synthetic,file+".shop",["shop",file,*FLAGS,"--format","json"])
        assert shopcode==0
        synth_evidence[file]={"graph_unique_files":g["read_once"],"strict_exit":code,"diagnostics":diagnostics,
                              "modules":[{k:x[k] for k in ("binding","scaleFactor","mode")} for x in compiled.get("modules",[])],
                              "shopping":shopping_summary(compiled),"nutrition":nutrition(compiled),"missing_db_entries":enriched.get("missingIngredients",[]),
                              "timers":timers(compiled),"shop":json.loads(shopdata),
                              "section_instances":[{"title":sec["title"],"binding":sec.get("module",{}).get("binding"),
                                                     "raw_quantities":[{"id":x["id"],"qty":x.get("qty"),"unit":x.get("unit")}
                                                                       for x in sec.get("ingredients",[]) if x.get("type")!="reference"]}
                                                    for sec in compiled["sections"]]}
    # Strong assertions: quantities by actual occurrence, not URI deduplication
    # and not the incomplete modules[] summary (it can collapse aliases).
    expected = {"one-twice.gram":(100,1,1),"two-aliases.gram":(200,2,2),
                "single-whole-twice.gram":(100,1,1),"diamond.gram":(200,2,2),
                "partial.gram":(100,1,1)}
    for file,(mass,occ,count) in expected.items():
        e=synth_evidence[file]
        row=next(x for x in e["shopping"] if x["id"]=="temoin-alpha")
        assert (row["qty"],row["unit"],row["occurrence_count"])==(mass,"g",occ),file
        assert e["strict_exit"]==0 and not e["diagnostics"],file
        assert len(e["timers"])==count and all(x[1]==2 for x in e["timers"]),file
        assert e["nutrition"]["total"]["calories"]==mass,file
        assert e["nutrition"]["coverage"]==(0.5 if file=="partial.gram" else 1),file
        shoprow=next(x for x in e["shop"]["items"] if x["id"]=="temoin-alpha")
        assert (shoprow["amount"],shoprow["unit"])==(mass,"g"),file
    assert synth_evidence["diamond.gram"]["graph_unique_files"]==4
    assert len(synth_evidence["two-aliases.gram"]["modules"])==1 # actual collapse observed
    try:whole_policy(SYNTH["single-whole-twice.gram"],"base")
    except ValueError:pass
    else:raise AssertionError("ambiguous double whole reference admitted")

    # Two independent callers use the same measured fictional source. A single
    # edit propagates into both compiled outputs, not two copies of the source.
    for name in ("whole-a","whole-b"):
        (synthetic/(name+".gram")).write_text(
            f"---\ntitle: TEMOIN {name}\nlanguage: fr\nportions: 4\n---\n\n"
            '@use "./base.gram" as &base\n\n## Usage\nAjouter &base{}.\n')
        graph(synthetic,name+".gram")
    def whole_build(name,label,extra=()):
        code,out=run(synthetic,label,["build",name+".gram",*FLAGS,*extra])
        assert code==0
        v=json.loads(out)
        row=next(x for x in v["shopping_list"] if x["id"]=="temoin-alpha")
        return {"quantity_g":row["qty"],"occurrence_count":len(row["usageIds"]),
                "portions":int(v["meta"]["portions"]),"timers":timers(v)}
    before={n:whole_build(n,n+".before") for n in ("whole-a","whole-b")}
    scaled={str(n):whole_build("whole-a","bounded-"+str(n),("--scale",str(admit(policy,n)))) for n in (2,8)}
    assert [(scaled[str(n)]["quantity_g"],scaled[str(n)]["portions"]) for n in (2,8)]==[(50,2),(200,8)]
    assert all(v["timers"]==[("Base témoin",2)] for v in scaled.values())
    (synthetic/"base.gram").write_text(BASE.replace("100 g","110 g"))
    after={n:whole_build(n,n+".after") for n in ("whole-a","whole-b")}
    (synthetic/"base.gram").write_text(BASE)
    for n in before:
        assert before[n]["quantity_g"]==100 and after[n]["quantity_g"]==110
        assert before[n]["occurrence_count"]==after[n]["occurrence_count"]==1
    # Aggregate multiple actual entry recipes and their matching base file.
    # Default shop must exclude matched dependency to avoid a third preparation.
    batch_folder=work/"batch"
    (batch_folder/".gram").mkdir(parents=True)
    (batch_folder/".gram/config.yaml").write_text("{}\n")
    for n in ("whole-a.gram","whole-b.gram","base.gram"):
        (batch_folder/n).write_bytes((synthetic/n).read_bytes())
    code,out=run(batch_folder,"batch-default-shop",["shop","*.gram",*FLAGS,"--format","json"])
    assert code==0
    batch=json.loads(out)
    assert batch["recipeCount"]==2
    assert next(x for x in batch["items"] if x["id"]=="temoin-alpha")["amount"]==200
    # Observed upstream stock behavior, not an authorized product mode. No
    # quantity is invented: the unknown whole preparation remains unknown.
    code,out=run(real,"stock-real-shop",["shop",HOST,*FLAGS,"--format","json","--stock","./"+MODULE])
    assert code==0
    stock=json.loads(out)
    finished=next(x for x in stock["items"] if x["id"]=="chimichurri")
    assert finished["amount"] is None and not any(x["id"]=="coriandre-fraiche" for x in stock["items"])
    code,out=run(real,"stock-real-build",["build",HOST,*FLAGS,"--stock","./"+MODULE])
    assert code==0
    stock_build=json.loads(out)
    assert all(s["title"]!="Préparer le chimichurri" for s in stock_build["sections"])
    assert nutrition(stock_build) is None
    # Guard path/cycle errors without ever opening the outside file. Observe upstream
    # on the explicit harmless synthetic filesystem separately (not a product run).
    negative={}
    for file in ("cycle-a.gram","missing.gram","outside.gram","outside-symlink.gram","unsafe-url.gram","unknown-ref.gram"):
        try:graph(synthetic,file);guard="passed structural graph only"
        except ValueError as exc:guard="refused:"+str(exc)
        code,out=run(synthetic,file+".check",["check",file,"--strict","--skip-db","--format","json"])
        negative[file]={"guard":guard,"strict_exit":code,"diagnostics":[{"code":d["code"],"severity":d["severity"]} for d in json.loads(out)["diagnostics"]]}
        if file!="outside-symlink.gram":assert code!=0,(file,code)
        if file not in {"unknown-ref.gram"}:assert guard.startswith("refused:"),file
    real_evidence={
        "graph":real_graph,"checks":checks,"module_scale":b["modules"][0]["scaleFactor"],
        "raw_ingredient_occurrences":25,"shopping_equal":True,"shopping":shopping_summary(b),
        "section_order_inline":[s["title"] for s in i["sections"]],
        "section_order_modular":[s["title"] for s in b["sections"]],
        "timers":timers(b),"module_wait_native":next(s for s in b["sections"] if s["title"]=="Préparer le chimichurri")["steps"][-1]["timings"],
        "inline_schedule_minutes":i["schedule"]["totalTime"],"modular_schedule_minutes":b["schedule"]["totalTime"],
        "declared_core_time":receipt["declared_total_time"],"nutrition_calculated":False,
        "whole_unmeasured_quantity_requests_refused":refused,"fixed_target_rejections":[4,8,10],
    }
    return {"activation_eligible":False,"gram_version":"1.7.2","source_sha256":SOURCE_SHA,
            "real":real_evidence,"synthetic":synth_evidence,"negatives":negative,"bounded_policy":scales,
            "shared_module_edit":{"before":before,"after":after,"batch_shop":batch},
            "native_bounded_compile":scaled,"real_stock_observation":{"item":finished,"nutrition_calculated":False,
                                                                              "sections":[s["title"] for s in stock_build["sections"]]},
            "calls":calls}

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--project",action="store_true")
    parser.add_argument("--gram",type=Path)
    parser.add_argument("--work",type=Path)
    args=parser.parse_args()
    if args.project:
        receipt,module,caller,_=projection(args.source.read_bytes())
        (HERE/MODULE).write_text(module)
        (HERE/HOST).write_text(caller)
        (HERE/"module-constraints-v1.json").write_text(canonical(receipt))
    else:
        if not args.gram or not args.work:parser.error("--gram and --work required")
        gram=Path(os.path.abspath(args.gram));work=args.work.resolve()
        # Output evidence outside this repo unless copied explicitly by a reviewer.
        result=qualify(args.source.resolve(),gram,work)
        (work/"evidence.json").write_text(canonical(result))
        print("Module pilot completed; non-activable. See evidence.json.")

if __name__=="__main__":main()
