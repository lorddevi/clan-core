{
  pkgs,
  config,
  lib,
  ...
}:
let
  cfg = config.clan.user-passwords;
in
{
  options.clan.user-passwords = {
    users = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      example = [ "alice" ];
      description = "The usernames a password secret should be set up for.";
    };
    prompt = lib.mkOption {
      type = lib.types.bool;
      default = true;
      example = false;
      description = "Whether the to prompt for the password (set `false` to generate automatically).";
    };
  };

  config = {
    users.mutableUsers = false;
    users.users = lib.genAttrs cfg.users (user: {
      hashedPasswordFile =
        config.clan.core.vars.generators."user-${user}-password".files.user-password-hash.path;
      isNormalUser = lib.mkDefault true;
    });

    clan.core.vars.generators = builtins.listToAttrs (
      map (user: {
        name = "user-${user}-password";
        value = {
          files.user-password-hash.neededFor = "users";

          prompts.user-password.type = "hidden";
          prompts.user-password.persist = true;
          prompts.user-password.description = "You can autogenerate a password, if you leave this prompt blank.";
          files.user-password.deploy = false;

          runtimeInputs = [
            pkgs.coreutils
            pkgs.xkcdpass
            pkgs.mkpasswd
          ];
          script = ''
            prompt_value=$(cat "$prompts"/user-password)
            if [[ -n "''${prompt_value-}" ]]; then
              echo "$prompt_value" | tr -d "\n" > "$out"/user-password
            else
              xkcdpass --numwords 3 --delimiter - --count 1 | tr -d "\n" > "$out"/user-password
            fi
            mkpasswd -s -m sha-512 < "$out"/user-password | tr -d "\n" > "$out"/user-password-hash
          '';
        };
      }) cfg.users
    );
  };
}
