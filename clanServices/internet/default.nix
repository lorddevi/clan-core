{ ... }:
{
  _class = "clan.service";
  manifest.name = "clan-core/internet";
  manifest.description = "Part of the clan networking abstraction to define how to reach machines from outside the clan network over the internet, if defined has the highest priority";
  manifest.categories = [
    "System"
    "Network"
  ];
  manifest.readme = builtins.readFile ./README.md;
  roles.default = {
    description = "Placeholder role to apply the internet service";
    interface =
      { lib, ... }:
      {
        options = {
          host = lib.mkOption {
            type = lib.types.str;
            default = "";
            description = ''
              ip address or hostname (domain) of the machine
            '';
          };
          jumphosts = lib.mkOption {
            type = lib.types.listOf lib.types.str;
            default = [ ];
            description = ''
              optional list of jumphosts to use to connect to the machine
            '';
          };
        };
      };
    perInstance =
      {
        instanceName,
        settings,
        machine,
        ...
      }:
      {

        exports."internet/${instanceName}/default/${machine.name}".networking = {
          hosts = [ settings.host ];
        };
      };
  };
}
