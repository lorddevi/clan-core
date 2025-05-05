{
  python3Packages,
  opentofu,
  ...
}:

python3Packages.buildPythonApplication {
  name = "vm-spawner";
  src = ./.;
  format = "pyproject";

  pythonImportsCheck = [ "vm_spawner" ];

  build-system = with python3Packages; [ setuptools ];

  propagatedBuildInputs = [
    opentofu
  ];
}
