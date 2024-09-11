{ pkgs, clan-core }:
let

  # Step 1: Convert NixOS module expression to JSON schema
  serialize = expr: builtins.toFile "in.json" (builtins.toJSON expr);
  schema = serialize ((clan-core.lib.jsonschema { }).parseModule ./unit_1/in.nix);

  # classgenerator
  inherit (clan-core.packages.x86_64-linux) classgen;
in
{
  inherit schema;

  # Step 2: Generate Python classes from JSON schema
  # build with 'nix build -f convert.nix python-classes'
  python-classes = pkgs.runCommand "py-cls" { } ''
    ${classgen}/bin/classgen ${schema} $out
  '';
}
