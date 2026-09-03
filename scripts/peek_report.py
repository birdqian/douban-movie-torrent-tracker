import json, re, sys
p = sys.argv[1] if len(sys.argv) > 1 else "movies/watch/index.html"
s = open(p, encoding="utf-8").read()
m = re.search(r"var DATA = (.*?);\n", s, re.S)
d = json.loads(m.group(1).replace("<\\/", "</"))
print("report movies:", len(d))
for x in d:
    print(" ", x["zh"], "|", (x.get("en") or "-")[:30], "|", x.get("year"), "|", x.get("quality"),
          "|", round((x.get("size_mb") or 0) / 1024, 1), "GB |", x.get("region") or "-")
