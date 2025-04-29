{
  pythonRuntime,
}:
pythonRuntime.pkgs.buildPythonPackage {
  pname = "vars-interface"; # prefix with `clan-`?
  version = "0.0.1";
  format = "pyproject";
  src = ./.;
  
  build-system = [
    pythonRuntime.pkgs.setuptools
  ];
}
