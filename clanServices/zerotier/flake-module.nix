{
  lib,
  self,
  ...
}:
let
  module = lib.modules.importApply ./default.nix { };
in
{
  clan.modules = {
    zerotier = module;
  };
  perSystem =
    { ... }:
    let
      unit-test-module = (
        self.clanLib.test.flakeModules.makeEvalChecks {
          inherit module;
          inherit self;
          testName = "zerotier";
          tests = ./tests/eval-tests.nix;
          testArgs = { };
        }
      );
    in
      {
      imports = [
        unit-test-module
      ];
    };
}
