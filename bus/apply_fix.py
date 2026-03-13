import json, urllib.request

# Fetch current workflow
req = urllib.request.Request("http://localhost:5678/api/v1/workflows/RroISYhLxT3GTFOW",
    headers={"Accept": "application/json"})
with urllib.request.urlopen(req) as resp:
    wf = json.loads(resp.read())

# Find build-prompt node
for node in wf["nodes"]:
    if node["id"] == "build-prompt":
        old = node["parameters"]["jsCode"]
        old_frag = "notable.slice(0, 10).map(e => e.summary || '?')"
        new_frag = "notable.slice(0, 10).map(e => `[${(e.source || '?').toUpperCase()}] ${e.summary || '?'}`)"
        
        if old_frag in old:
            node["parameters"]["jsCode"] = old.replace(old_frag, new_frag)
            print("OK: Substitution applied")
        else:
            print("ERROR: Fragment not found in jsCode")
            import sys; sys.exit(1)
        break

# Write the fixed workflow for inspection
with open("E:/AI/majordomo/bus/fixed_wf.json", "w") as f:
    json.dump({"nodes": wf["nodes"], "connections": wf["connections"], "name": wf["name"]}, f)
print("Written to fixed_wf.json")
