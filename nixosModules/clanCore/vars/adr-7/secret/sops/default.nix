{
  config,
  lib,
  pkgs,
  ...
}:
let

  inherit (import ./funcs.nix { inherit lib; }) collectFiles;

  machineName = config.clan.core.settings.machine.name;

  cfg = config.clan.core.settings.adr-7.secretStore.settings;

  secretPath =
    secret:
    let
      sopsDir =
        if (cfg ? directory && cfg.directory != null) then
          cfg.directory
        else
          config.clan.core.settings.directory + "/sops";
      sharedOrMachineDir = if secret.share then "shared" else "per-machine/${machineName}";
    in
    sopsDir + "/vars/${sharedOrMachineDir}/${secret.generator}/${secret.name}/secret";

  vars = collectFiles config.clan.core.vars;

  enabled =
    with config.clan.core.vars.settings;
    secretStore == "adr-7" && adr-7.secretStore.backend == "sops";
in
{
  config.clan.core.vars.settings = lib.mkIf enabled {
    # Before we generate a secret we cannot know the path yet, so we need to set it to an empty string
    fileModule = file: {
      path = lib.mkIf file.config.secret (
        if file.config.neededFor == "partitioning" then
          "/run/partitioning-secrets/${file.config.generatorName}/${file.config.name}"
        else if file.config.neededFor == "activation" then
          "/var/lib/sops-nix/activation/${file.config.generatorName}/${file.config.name}"
        else
          config.sops.secrets.${"vars/${file.config.generatorName}/${file.config.name}"}.path
            or "/no-such-path"
      );
    };
    adr-7.secretStore.pythonModule = "vars_sops.plugin";
    secretModule = "clan_cli.vars.secret_modules.adr_7";
  };

  config.sops = lib.mkIf enabled {

    secrets = lib.listToAttrs (
      map (secret: {
        name = "vars/${secret.generator}/${secret.name}";
        value = {
          inherit (secret) owner group neededForUsers;
          sopsFile = secretPath secret;
          format = "binary";
        };
      }) (builtins.filter (x: builtins.pathExists (secretPath x)) vars)
    );

    # To get proper error messages about missing secrets we need a dummy secret file that is always present
    defaultSopsFile = lib.mkIf config.sops.validateSopsFiles (
      lib.mkDefault (builtins.toString (pkgs.writeText "dummy.yaml" ""))
    );
    age.keyFile = lib.mkIf (builtins.pathExists (
      config.clan.core.settings.directory + "/sops/secrets/${machineName}-age.key/secret"
    )) (lib.mkDefault "/var/lib/sops-nix/key.txt");
  };
}
