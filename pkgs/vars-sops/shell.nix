{
  mkShell,
  ruff,
  pyright,
  pythonRuntime,
  vars-interface,
}:
let
  pythonEnv = pythonRuntime.withPackages (ps: [
    ps.click
    vars-interface
  ]);
in
mkShell {
  name = "vars-sops";
  buildInputs = [
    pyright
    pythonEnv
    ruff
  ];
  shellHook = ''
    export GIT_ROOT="$(git rev-parse --show-toplevel)"
    export PKG_ROOT="$GIT_ROOT/pkgs/vars-sops"
    export PYTHONWARNINGS=error
    # Add current package to PYTHONPATH
    export PYTHONPATH="$PKG_ROOT''${PYTHONPATH:+:$PYTHONPATH:}"

  '';
}
