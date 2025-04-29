{
  pythonRuntime,
  vars-interface,
}:
pythonRuntime.pkgs.buildPythonPackage {
  pname = "vars-sops"; # prefix with `clan-`?
  version = "0.0.1";
  format = "pyproject";
  src = ./.;
  
  build-system = [
    pythonRuntime.pkgs.setuptools
  ];
  
  dependencies = [
    pythonRuntime.pkgs.click
    vars-interface
  ];
}
