{
  ...
}:
{
  perSystem = 
    {
      self',
      pkgs,
      ...
    }:
    let
      pythonRuntime = pkgs.python3;
    in
    {
      devShells.vars-sops = pkgs.callPackage ./shell.nix {
        inherit (self'.packages) vars-interface;
        inherit pythonRuntime;
      };
      packages.vars-sops = pkgs.callPackage ./default.nix {
        inherit (self'.packages) vars-interface;
        inherit pythonRuntime;
      };
    };
}
