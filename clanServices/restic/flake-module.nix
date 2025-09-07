{
  self,
  inputs,
  lib,
  ...
}:
let
  module = lib.modules.importApply ./default.nix {
    inherit (self) packages;
  };
in
{
  clan.modules = {
    restic = module;
  };
  perSystem =
    { ... }:
    let
      # Module that contains the tests
      # This module adds:
      # - legacyPackages.<system>.eval-tests-restic
      # - checks.<system>.eval-tests-restic
      unit-test-module = (
        self.clanLib.test.flakeModules.makeEvalChecks {
          inherit module;
          inherit inputs;
          fileset = lib.fileset.unions [
            # The hello-world service being tested
            ../../clanServices/restic
            # Required modules
            ../../nixosModules/clanCore
          ];
          testName = "restic";
          tests = ./tests/eval-tests.nix;
          # Optional arguments passed to the test
          testArgs = { };
        }
      );
    in
    {
      imports = [ unit-test-module ];

      /**
                1. Prepare the test vars
        	bash -c 'for test in "$@"; do nix run .#generate-test-vars -- "clanServices/restic/tests/vm/$test" "restic-service-$test"; done' _ push pull

                2. To run the test
                nix build .#checks.x86_64-linux.restic
      */

      clan.nixosTests.restic-service-push = {
        imports = [ ./tests/vm/push/default.nix ];
        clan.modules.restic = module;
      };

      clan.nixosTests.restic-service-pull = {
        imports = [ ./tests/vm/pull/default.nix ];
        clan.modules.restic = module;
      };
    };
}
