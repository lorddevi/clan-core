#!/run/current-system/sw/bin/bash
nix build .#legacyPackages.x86_64-linux.converter.schema -L
cat result > unit_1/in.json
python3 main.py unit_1/in.json unit_1/out.py