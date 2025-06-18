{ ... }:
{
  perSystem =
    { ... }:
    {
      clan.nixosTests.clanModulesTest = {

        name = "clan-modules-test";

        clan = {
          directory = ./.;
          inventory = {
            machines.server = { };
          };
        };

        nodes.server = {

          # Test machine ID generation
          clan.core.settings.machineId.enable = true;
        };

        # This is not an actual vm test, this is a workaround to
        # generate the needed vars for the eval test.
        testScript = "";

      };
    };
}
