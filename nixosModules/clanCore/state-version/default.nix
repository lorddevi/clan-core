{
  lib,
  config,
  ...
}:
let
  var = config.clan.core.vars.generators.state-version.files.version or { };
in
{

  options.clan.core.settings.state-version = {
    enable = lib.mkEnableOption "state-version generation";
  };

  config = lib.mkIf (config.clan.core.settings.state-version.enable) {

    system.stateVersion = lib.mkDefault (lib.removeSuffix "\n" var.value);

    clan.core.vars.generators.state-version = {
      files.version = {
        secret = false;
        value = lib.mkDefault config.system.nixos.release;
      };
      runtimeInputs = [ ];
      script = ''
        echo -n ${config.system.stateVersion} > "$out"/version
      '';
    };
  };

}
