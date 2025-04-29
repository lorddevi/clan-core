{
  ...
}:
{
  perSystem = 
    {
      pkgs,
      ...
    }:
    let
      pythonRuntime = pkgs.python3;
    in
    {
      devShells.vars-interface = pkgs.callPackage ./shell.nix {
        inherit pythonRuntime;
      };
      packages.vars-interface = pkgs.callPackage ./default.nix {
        inherit pythonRuntime;
      };
    };
}
