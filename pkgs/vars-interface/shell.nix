{
  mkShell,
  ruff,
  pyright,
  pythonRuntime,
}:
mkShell {
  name = "vars-interface";
  buildInputs = [
    pyright
    pythonRuntime
    ruff
  ];
  shellHook = ''
    export GIT_ROOT="$(git rev-parse --show-toplevel)"
    export PKG_ROOT="$GIT_ROOT/pkgs/vars-interface"
    export PYTHONWARNINGS=error
    # Add current package to PYTHONPATH
    export PYTHONPATH="$PKG_ROOT''${PYTHONPATH:+:$PYTHONPATH:}"

  '';
}
