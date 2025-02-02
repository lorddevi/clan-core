{ config, lib, ... }:
{
  _class = "clan";

  # The interface for configuring the service (role default)
  # Any options introduced here will be available in the Docs + UI.
  # Any options not declared here are purely internal. And not shown anywhere. (No docs, no UI)
  interface =
    { lib, ... }:
    {
      options = {
        port = lib.mkOption {
          type = lib.types.str;
        };
      };
    };

  # Global config
  perService =
    { instanceNames, instanceConfigs, ... }:
    {
      # Static nixosConfiguration per service
      nixosConfiguration =
        { lib, config, ... }:
        {

        };
    };
}
