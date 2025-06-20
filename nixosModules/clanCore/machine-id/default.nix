{
  lib,
  config,
  pkgs,
  ...
}:
let
  var = config.clan.core.vars.generators.machine-id.files.machineId or { };
in
{

  options.clan.core.settings.machineId = {
    enable = lib.mkEnableOption "machine ID generation";
  };

  config = lib.mkIf config.clan.core.settings.machineId.enable (

    lib.mkMerge [
      (lib.mkIf ((var.value or null) != null) {
        assertions = [
          {
            assertion = lib.stringLength var.value == 32;
            message = "machineId must be exactly 32 characters long.";
          }
        ];
        boot.kernelParams = [
          ''systemd.machine_id=${var.value}''
        ];
        environment.etc."machine-id" = {
          text = var.value;
        };
      })
      {
        clan.core.vars.generators.machine-id = {
          files.machineId.secret = false;
          runtimeInputs = [
            pkgs.coreutils
            pkgs.bash
          ];
          script = ''
            uuid=$(bash ${./uuid4.sh})

            # Remove the hyphens from the UUID
            uuid_no_hyphens=$(echo -n "$uuid" | tr -d '-')

            echo -n "$uuid_no_hyphens" > "$out/machineId"
          '';
        };
      }
    ]
  );
}
