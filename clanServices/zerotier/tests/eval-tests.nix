{
  module,
  clanLib,
  ...
}:
let
  testFlake = clanLib.buildClan {
    directory = ./..;

    machines.jon = {
      nixpkgs.hostPlatform = "x86_64-linux";
    };
    machines.sara = {
      nixpkgs.hostPlatform = "x86_64-linux";
    };

    modules.zerotier = module;

    inventory.instances = {
      "zerotier" = {
        module.name = "zerotier";

        roles.peer.machines.jon = { };
      };
    };
  };
in
{
  test_simple = {
    inherit testFlake;

    expr = { };
    expected = { };
  };
}
