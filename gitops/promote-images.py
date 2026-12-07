#!/usr/bin/env python3

import json
import os
import re
import subprocess
from pathlib import Path

SOURCES = {
    "nginx": "nginx",
    "rsyslog": "rsyslog",
    "log-generator": "log-generator",
    "ftp": "ftp",
    "elk-setup": "elk/setup",
}

def source_tree(path):
    return subprocess.check_output(
        ["git", "rev-parse", f"HEAD:{path}"],
        text=True,
    ).strip()

state_path = Path("gitops/image-sources.json")
manifest_path = Path("kustomization.yaml")

state = json.loads(state_path.read_text())
digests = json.loads(os.environ["IMAGE_DIGESTS"])
manifest = manifest_path.read_text()

assert set(state) == set(SOURCES)
assert set(digests) == set(SOURCES)

for digest in digests.values():
    assert re.fullmatch(r"sha256:[0-9a-f]{64}", digest)

changed = []

for component, path in SOURCES.items():
    current = source_tree(path)

    if current == state[component]:
        print(f"Unchanged: {component}")
        continue

    if component == "elk-setup":
        print("ELK setup changed; manual promotion required.")
        continue

    pattern = (
        rf"(?m)(^- name: devops-net-{re.escape(component)}\n"
        rf"  newName: ghcr.io/sarahghazavi/"
        rf"devops-task-summer-1405-{re.escape(component)}\n"
        rf"  digest: )sha256:[0-9a-f]{{64}}$"
    )

    manifest, count = re.subn(
        pattern,
        lambda m: m.group(1) + digests[component],
        manifest,
    )

    assert count == 1, component

    state[component] = current
    changed.append(component)

if changed:
    manifest_path.write_text(manifest)
    state_path.write_text(
        json.dumps(state, indent=2) + "\n"
    )
    print("Promoted:", ", ".join(changed))
else:
    print("No deployment image changes required.")
