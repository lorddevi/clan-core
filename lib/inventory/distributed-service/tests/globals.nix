{ clanLib, ... }:
let
  service-A =
    { ... }:
    {
      manifest.name = "service-A";

      instances.foo = {
        roles.server.machines."jon" = { };
      };
      instances.bar = {
        roles.server.machines."jon" = { };
        roles.client.machines."jon" = { };
      };

      roles.server = {
        perInstance =
          { machine, instanceName, ... }:
          {
            _globals = {

              vars.generators."networking-server-${instanceName}" = {
                networkID = "A";
              };
            };
          };
      };
      roles.client = {
        perInstance =
          {
            machine,
            instanceName,
            _clan,
            ...
          }:
          {
            _clan = {
              vars.generators."client-${instanceName}" = {
                secret = _clan.vars.generators.server-foo.networkID;
              };
            };
          };
      };
    };

  service-B =
    { ... }:
    {
      manifest.name = "service-A";

      instances.foo = {
        roles.server.machines."jon" = { };
      };
      instances.bar = {
        roles.server.machines."jon" = { };
        roles.client.machines."jon" = { };
      };

      roles.server = {
        perInstance =
          { machine, instanceName, ... }:
          {
            _clan = {
              vars.generators."server-${instanceName}" = {
                networkID = "A";
              };
            };
          };
      };
      roles.client = {
        perInstance =
          {
            machine,
            instanceName,
            _clan,
            ...
          }:
          {
            _clan = {
              vars.generators."client-${instanceName}" = {
                secret = _clan.vars.generators.server-foo.networkID;
              };
            };
          };
      };
    };

  eval = clanLib.inventory.evalClanService {
    modules = [
      service-A
    ];
    prefix = [ ];
  };

in
{
  # Check that the nixos system has the settings from the nested module, as well as those from the "perMachine" and "perInstance"
  inherit eval;
  expr = eval.config;
  expected = {

  };
}
